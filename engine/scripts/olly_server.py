"""Starts, calls and stops one olly server process. Used by crash_test.py and soak.py."""
import http.client
import json
import os
import re
import signal
import subprocess
import threading
import time

QUERY_BUDGET = 1 << 30
SHUTDOWN_TIMEOUT = 5
LISTENING = re.compile(r"^olly listening on 127\.0\.0\.1:(\d+)$", re.M)


class NotReady(Exception):
    pass


class HttpStatus(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body[:300]!r}")
        self.status = status
        self.body = body


def disk_bytes(path):
    """Allocated bytes of all files below `path`. Files may vanish while the server runs."""
    total = 0
    for root, _, names in os.walk(path):
        for n in names:
            try:
                total += os.lstat(os.path.join(root, n)).st_blocks * 512
            except FileNotFoundError:
                continue
    return total


class Client:
    """One keep-alive connection. Not thread safe."""

    def __init__(self, port, timeout=90):
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)

    def connect(self):
        if self.conn.sock is None:
            self.conn.connect()

    def call(self, method, path, body=None):
        self.conn.request(method, path, body)
        answer = self.conn.getresponse()
        return answer.status, answer.read()

    def query(self, **q):
        q.setdefault("signal", "logs")
        q.setdefault("max_memory_bytes", QUERY_BUDGET)
        status, body = self.call("POST", "/query", json.dumps(q))
        if status != 200:
            raise HttpStatus(status, body)
        return json.loads(body)

    def stats(self):
        status, body = self.call("GET", "/stats")
        if status != 200:
            raise HttpStatus(status, body)
        return json.loads(body)

    def close(self):
        self.conn.close()


class Server:
    def __init__(self, binary, data_dir, log_path, flags):
        self.flags = [str(f) for f in flags]
        self.log_path = log_path
        self.port = None
        self.ready_after = None
        # Set before any signal is sent, so that a client error seen without it is the server's fault.
        self.stopping = threading.Event()
        self.started = time.monotonic()
        with open(log_path, "wb") as log:
            self.proc = subprocess.Popen(
                [binary, "--data-dir", data_dir, "--listen", "127.0.0.1:0",
                 "--shutdown-timeout", str(SHUTDOWN_TIMEOUT), *self.flags],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def log(self):
        with open(self.log_path, errors="replace") as f:
            return f.read()

    def error_lines(self):
        return [l for l in self.log().splitlines() if l and not LISTENING.match(l)]

    def wait_ready(self, limit):
        """Seconds from the start of the process until /readyz answers 200."""
        while time.monotonic() - self.started < limit:
            if self.proc.poll() is not None:
                raise NotReady(f"exit code {self.proc.returncode} at start: {self.log()[-500:]}")
            found = LISTENING.search(self.log())
            if found:
                self.port = int(found.group(1))
                c = Client(self.port, timeout=limit)
                status, body = c.call("GET", "/readyz")
                c.close()
                if status != 200:
                    raise NotReady(f"/readyz answered {status} {body!r} right after the start")
                self.ready_after = time.monotonic() - self.started
                return self.ready_after
            time.sleep(0.005)
        raise NotReady(f"not ready after {limit} s: {self.log()[-500:]}")

    def kill(self):
        self.stopping.set()
        self.proc.send_signal(signal.SIGKILL)
        self.proc.wait()

    def terminate(self, grace=3):
        """Sends SIGTERM. Returns the exit code, or None when the server had to be killed."""
        self.stopping.set()
        self.proc.send_signal(signal.SIGTERM)
        try:
            return self.proc.wait(SHUTDOWN_TIMEOUT + grace)
        except subprocess.TimeoutExpired:
            self.kill()
            return None
