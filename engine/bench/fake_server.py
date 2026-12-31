#!/usr/bin/env python3
"""A stand-in for the `olly` binary, to try `run.py` without the real server.

It takes the flags of `olly`, answers the endpoints with canned replies, and stores nothing.
Every 50th ingest request gets a 429. SIGTERM makes it exit 0.
"""

import json
import os
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATS = {"ingest_batches": 0, "ingest_bytes": 0, "frozen_generations": 0, "memtable_rows": 0, "segments": 1, "segment_bytes": 0, "read_only": False}
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # Without this, small replies wait for the delayed ACK of the client.
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def answer(self, status, body=b"", content_type="application/json", headers=()):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/healthz", "/readyz"):
            self.answer(200, b"ok\n", "text/plain")
        elif self.path == "/stats":
            with LOCK:
                self.answer(200, json.dumps(STATS).encode())
        elif re.match(r"/trace/[0-9a-f]{32}(\?|$)", self.path):
            self.answer(200, b'{"spans":[{},{},{},{}],"logs":[{}]}')
        else:
            self.answer(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path in ("/v1/logs", "/v1/traces", "/v1/ndjson"):
            with LOCK:
                STATS["ingest_batches"] += 1
                STATS["ingest_bytes"] += len(body)
                refuse = STATS["ingest_batches"] % 50 == 0
            if refuse:
                self.answer(429, headers=[("Retry-After", "0")])
            else:
                self.answer(200, b"", "application/x-protobuf")
        elif self.path == "/query":
            query = json.loads(body)
            if query.get("aggs"):
                self.answer(200, b'{"groups":[{"key":["cart"],"values":[12]}]}')
            else:
                self.answer(200, b'{"rows":[{"ts":1,"seq":1,"body":"x"}]}')
        else:
            self.answer(404)


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    host, port = args["--listen"].rsplit(":", 1)
    os.makedirs(args["--data-dir"], exist_ok=True)
    with open(os.path.join(args["--data-dir"], "fake.seg"), "wb") as f:
        f.write(b"x" * 100_000)
    server = ThreadingHTTPServer((host, int(port)), Handler)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    server.serve_forever()


if __name__ == "__main__":
    main()
