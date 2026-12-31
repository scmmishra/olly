"""A short Gate 4: ingest, queries, tails and retention together for some minutes. SPEC.md asks for 24 hours.

  blood build -o build/olly && blood build olly.bench.main -o build/ollybench
  python3 scripts/soak.py --server build/olly --tool build/ollybench --data-dir build/scratch/soak --minutes 20

`ollybench load` sends OTLP logs and traces at a fixed rate. Its time range starts now and has the
length of the run, so its rows carry current timestamps. The tool reports latency only at its end, so
a small NDJSON probe measures ingest latency per window. The probe rows also measure tail latency and
check that recent rows are complete.

Writes scripts/results/soak-<minutes>m.json, prints a table, and exits with 1 on a crash or an error.
"""
import argparse
import http.client
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import threading
import time

from olly_server import Client, HttpStatus, Server, disk_bytes

SECOND = 10**9
MB = 1 << 20
RETENTION = 180
MEMORY = 256 * MB
LOG_RATE = 10_000
SPAN_RATE = 4_000
LOAD_BATCH = 500
LOAD_CONNS = 4
PROBE_ROWS = 20
PROBE_EVERY = 0.1
QUERY_EVERY = 0.25
SAMPLE_EVERY = 10
WARM_UP = 300
MAX_DIR_BYTES = 2000 * MB
PROBE = {"eq": ["service", "soak-probe"]}
RECENT = 60 * SECOND

QUERIES = {
    "recent errors": lambda now: {"filter": {"gte": ["severity_number", 17]}, "start": now - RECENT, "limit": 100},
    "body search": lambda now: {"filter": {"contains": ["body", "timeout"]}, "limit": 50},
    "logs by service": lambda now: {"group_by": ["service", {"bucket": 10 * SECOND}], "aggs": [{"fn": "count"}]},
    "span latency": lambda now: {"signal": "traces", "group_by": ["service"], "aggs": [
        {"fn": "count"}, {"fn": "quantile", "field": "duration", "q": 0.99}]},
    "newest spans": lambda now: {"signal": "traces", "limit": 100},
}


def p99(values):
    s = sorted(values)
    return s[min(len(s) - 1, int(len(s) * 0.99))] if s else None


def slope_per_hour(samples, key):
    if len(samples) < 2:
        return None
    return statistics.linear_regression([s["t"] / 3600 for s in samples], [s[key] for s in samples]).slope


class Soak:
    def __init__(self, server):
        self.server = server
        self.began = time.monotonic()
        self.lock = threading.Lock()
        self.latency = {"ack": [], "query": [], "tail": []}  # (seconds since the start, ms)
        self.errors = []
        self.probe_acked = []  # ts of every acknowledged probe batch
        self.refused = 0
        self.tail = {n: {"events": 0, "dropped": 0, "disconnects": 0} for n in ("fast", "slow")}
        self.stop = threading.Event()

    def now(self):
        return time.monotonic() - self.began

    def error(self, text):
        with self.lock:
            self.errors.append({"t": round(self.now(), 1), "error": text})
        print(f"error at {self.now():.0f} s: {text}", file=sys.stderr, flush=True)

    def note(self, what, seconds):
        with self.lock:
            self.latency[what].append((self.now(), seconds * 1000))

    def probe(self):
        c = Client(self.server.port)
        while not self.stop.is_set():
            ts = time.time_ns()
            body = "\n".join(json.dumps({"ts": ts, "service": "soak-probe", "level": "info", "idx": i,
                                         "message": f"probe {ts} {i}"}) for i in range(PROBE_ROWS))
            began = time.perf_counter()
            try:
                status, answer = c.call("POST", "/v1/ndjson", body)
            except (OSError, http.client.HTTPException) as e:
                self.error(f"probe: {e!r}")
                c.close()
                self.stop.wait(1)
                continue
            if status == 200 and json.loads(answer)["accepted"] == PROBE_ROWS:
                self.note("ack", time.perf_counter() - began)
                self.probe_acked.append(ts)
            elif status in (429, 503):
                self.refused += 1
            else:
                self.error(f"probe: {status} {answer[:200]!r}")
            self.stop.wait(PROBE_EVERY)

    def queries(self):
        c = Client(self.server.port)
        rng = random.Random(1)
        while not self.stop.is_set():
            name = rng.choice(list(QUERIES))
            began = time.perf_counter()
            try:
                c.query(**QUERIES[name](time.time_ns()))
                self.note("query", time.perf_counter() - began)
            except HttpStatus as e:
                self.error(f"query {name}: {e}")
            except (OSError, http.client.HTTPException) as e:
                self.error(f"query {name}: {e!r}")
                c.close()
                self.stop.wait(1)
            self.stop.wait(QUERY_EVERY)

    def tailer(self, name, flt, pause):
        """Reads one tail stream. A stream that the server closes is opened again and counted."""
        counts = self.tail[name]
        while not self.stop.is_set():
            c = Client(self.server.port, timeout=30)
            try:
                c.conn.request("POST", "/tail", json.dumps({"signal": "logs", "filter": flt}))
                answer = c.conn.getresponse()
                if answer.status != 200:
                    self.error(f"tail {name}: {answer.status}")
                    self.stop.wait(1)
                    continue
                event = None
                while not self.stop.is_set():
                    line = answer.readline()
                    if not line:
                        break
                    if line.startswith(b"event:"):
                        event = line[6:].strip()
                    elif line.startswith(b"data:"):
                        d = json.loads(line[5:])
                        if event == b"dropped":
                            counts["dropped"] += d["dropped"]
                        else:
                            counts["events"] += 1
                            if d.get("service") == "soak-probe" and d["attributes"]["idx"] == 0 and not pause:
                                self.note("tail", (time.time_ns() - d["ts"]) / SECOND)
                        event = None
                        if pause:
                            time.sleep(pause)
            except (OSError, http.client.HTTPException) as e:
                if not self.server.stopping.is_set() and not pause:
                    self.error(f"tail {name}: {e!r}")
            finally:
                c.close()
            if not self.stop.is_set():
                counts["disconnects"] += 1

    def check_data(self, c):
        """No expired row comes back, and the probe rows of the last minute are complete."""
        asked = time.time_ns()
        oldest = c.query(order="asc", limit=1)["rows"]
        if oldest and oldest[0]["ts"] < asked - RETENTION * SECOND:
            self.error(f"expired row: ts {oldest[0]['ts']} at {asked}")
        end = asked - 5 * SECOND
        start = end - RECENT
        want = PROBE_ROWS * sum(start <= t < end for t in self.probe_acked[-2000:])
        got = c.query(filter=PROBE, start=start, end=end, aggs=[{"fn": "count"}])["groups"][0]["values"][0]
        if got != want:
            self.error(f"probe rows of the last minute: {got}, acknowledged {want}")

    def window(self, what, since, until):
        with self.lock:
            return [ms for t, ms in self.latency[what] if since <= t < until]


def process_usage(pid):
    out = subprocess.run(["ps", "-o", "rss=,time=", "-p", str(pid)], capture_output=True, text=True, check=True).stdout
    rss, cpu = out.split()
    seconds = 0.0
    for part in cpu.split(":"):
        seconds = seconds * 60 + float(part)
    return int(rss) / 1024, seconds


def start_load(tool, port, signal, rate, seconds, out):
    rows = rate * seconds
    return subprocess.Popen(
        [tool, "load", "--url", f"http://127.0.0.1:{port}", "--signal", signal, "--rows", str(rows),
         "--span-rows", str(SPAN_RATE * seconds), "--batch", str(LOAD_BATCH), "--conns", str(LOAD_CONNS),
         "--rate", str(rate), "--start-ts", str(time.time_ns()), "--span-seconds", str(seconds),
         "--max-seconds", str(seconds)], stdout=out, stderr=subprocess.PIPE, text=True)


def sample(soak, pid, data_dir, c, last):
    t = soak.now()
    rss, cpu = process_usage(pid)
    s = c.stats()
    now = time.time_ns()
    row = {"t": round(t, 1), "rss_mb": round(rss, 1), "cpu_seconds": cpu,
           "cpu_percent": round(100 * (cpu - last["cpu_seconds"]) / (t - last["t"]), 1) if last else None,
           "disk_mb": round(disk_bytes(data_dir) / MB, 2),
           "rows": s["segment_rows"] + s["memtable_rows"],
           "retained_seconds": round((now - s["min_ts"]) / SECOND, 1),
           "newest_age_seconds": round((now - s["max_ts"]) / SECOND, 2)}
    for k in ("segments", "frozen_generations", "memtable_bytes", "deleted_segments", "flush_errors",
              "integrity_errors", "ingest_io_errors", "tail_dropped", "rejected_busy"):
        row[k] = s[k]
    since = last["t"] if last else 0
    for what in ("ack", "query", "tail"):
        row[f"{what}_p99_ms"] = p99(soak.window(what, since, t))
    row["tail"] = {n: dict(v) for n, v in soak.tail.items()}
    return row


def summarize(soak, samples, minutes, loads, crashes, exit_code):
    warm = [s for s in samples if s["t"] >= WARM_UP] or samples
    begin, end = warm[0]["t"], warm[-1]["t"]
    third = (end - begin) / 3
    drift = {}
    for what in ("ack", "query", "tail"):
        drift[what] = {"first_third_p99_ms": p99(soak.window(what, begin, begin + third)),
                       "last_third_p99_ms": p99(soak.window(what, end - third, end)),
                       "all_p50_ms": statistics.median(soak.window(what, begin, end) or [0])}
    return {
        "minutes": minutes, "note": "shortened from 24 hours; the machine was shared, so latencies are indicative",
        "settings": {"retention_seconds": RETENTION, "max_memory_mb": MEMORY // MB, "log_rate": LOG_RATE, "span_rate": SPAN_RATE},
        "measured_from_seconds": begin,
        "rss_slope_mb_per_hour": slope_per_hour(warm, "rss_mb"),
        "rss_mb": {"first": warm[0]["rss_mb"], "last": warm[-1]["rss_mb"], "min": min(s["rss_mb"] for s in warm),
                   "max": max(s["rss_mb"] for s in warm)},
        "disk_slope_mb_per_hour": slope_per_hour(warm, "disk_mb"),
        "disk_mb": {"min": min(s["disk_mb"] for s in warm), "max": max(s["disk_mb"] for s in warm)},
        "retained_seconds": {"min": min(s["retained_seconds"] for s in warm), "max": max(s["retained_seconds"] for s in warm)},
        "cpu_percent_mean": statistics.mean(s["cpu_percent"] for s in warm if s["cpu_percent"] is not None),
        "latency": drift, "tail": soak.tail, "probe_refused": soak.refused, "loads": loads,
        "deleted_segments": samples[-1]["deleted_segments"], "crashes": crashes, "exit_code_after_sigterm": exit_code,
        "error_count": len(soak.errors), "errors": soak.errors[:50],
    }


def print_table(r):
    def f(x):
        return "-" if x is None else f"{x:.1f}" if isinstance(x, float) else str(x)
    rows = [("minutes", r["minutes"]), ("RSS slope, MB/h", r["rss_slope_mb_per_hour"]),
            ("RSS min..max, MB", f"{r['rss_mb']['min']}..{r['rss_mb']['max']}"),
            ("disk slope, MB/h", r["disk_slope_mb_per_hour"]),
            ("disk min..max, MB", f"{r['disk_mb']['min']}..{r['disk_mb']['max']}"),
            (f"retained span, s (TTL {RETENTION})", f"{r['retained_seconds']['min']}..{r['retained_seconds']['max']}"),
            ("CPU, % of one core", r["cpu_percent_mean"])]
    for what, d in r["latency"].items():
        rows.append((f"{what} p99 first..last third, ms", f"{f(d['first_third_p99_ms'])}..{f(d['last_third_p99_ms'])}"))
    for name, t in r["tail"].items():
        rows.append((f"tail {name}: events / dropped / disconnects", f"{t['events']} / {t['dropped']} / {t['disconnects']}"))
    rows += [("segments deleted", r["deleted_segments"]), ("crashes", r["crashes"]), ("errors", r["error_count"])]
    for k, v in rows:
        print(f"{k:<44}{f(v)}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server", required=True)
    p.add_argument("--tool", required=True)
    p.add_argument("--data-dir", required=True, help="must not exist yet")
    p.add_argument("--minutes", type=int, required=True)
    p.add_argument("--keep", action="store_true")
    args = p.parse_args()
    if os.path.exists(args.data_dir):
        raise SystemExit(f"{args.data_dir} exists")
    os.makedirs(args.data_dir)
    data = os.path.join(args.data_dir, "data")
    server = Server(args.server, data, os.path.join(args.data_dir, "server.log"),
                    ["--retention", RETENTION, "--max-memory-bytes", MEMORY])
    loads, outs, samples = {}, {}, []
    seconds = args.minutes * 60
    try:
        server.wait_ready(30)
        soak = Soak(server)
        threads = [threading.Thread(target=soak.probe), threading.Thread(target=soak.queries),
                   threading.Thread(target=soak.tailer, args=("fast", {"or": [PROBE, {"gte": ["severity_number", 17]}]}, 0)),
                   threading.Thread(target=soak.tailer, args=("slow", {"and": []}, 0.01), daemon=True)]
        for t in threads:
            t.start()
        for signal, rate in (("logs", LOG_RATE), ("traces", SPAN_RATE)):
            outs[signal] = os.path.join(args.data_dir, f"load-{signal}.json")
            with open(outs[signal], "w") as f:
                loads[signal] = start_load(args.tool, server.port, signal, rate, seconds, f)
        control = Client(server.port)
        crashes = 0
        while soak.now() < seconds:
            time.sleep(max(0.0, min(seconds, (len(samples) + 1) * SAMPLE_EVERY) - soak.now()))
            if server.proc.poll() is not None:
                crashes = 1
                soak.error(f"the server died with {server.proc.returncode}: {server.log()[-500:]}")
                break
            samples.append(sample(soak, server.proc.pid, data, control, samples[-1] if samples else None))
            soak.check_data(control)
            if len(samples) % 6 == 0:
                s = samples[-1]
                print(f"{s['t']:.0f} s: rss {s['rss_mb']} MB, disk {s['disk_mb']} MB, {s['rows']} rows, "
                      f"{s['segments']} segments, ack p99 {s['ack_p99_ms']}, query p99 {s['query_p99_ms']}",
                      file=sys.stderr, flush=True)
            if samples[-1]["disk_mb"] * MB > MAX_DIR_BYTES:
                soak.error("the data directory passed the cap of the test")
                break
        results = {}
        for signal, proc in loads.items():
            try:
                _, err = proc.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                proc.terminate()
                _, err = proc.communicate(timeout=60)
                soak.error(f"load {signal} did not end in time")
            with open(outs[signal]) as f:
                text = f.read()
            results[signal] = json.loads(text) if text.strip() else None
            if proc.returncode != 0:
                soak.error(f"load {signal}: exit code {proc.returncode}: {err[-300:]}")
        soak.stop.set()
        for t in threads:
            t.join(40)
        code = server.terminate() if not crashes else server.proc.returncode
        if code != 0:
            soak.error(f"exit code {code} after SIGTERM")
        for line in server.error_lines():
            soak.error(f"server message: {line}")
        for k in ("flush_errors", "integrity_errors", "ingest_io_errors"):
            if samples and samples[-1][k]:
                soak.error(f"{k} = {samples[-1][k]}")
    finally:
        for proc in loads.values():
            if proc.poll() is None:
                proc.kill()
        if server.proc.poll() is None:
            server.kill()
    report = summarize(soak, samples, args.minutes, results, crashes, code)
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"soak-{args.minutes}m.json")
    with open(path, "w") as f:
        json.dump({**report, "samples": samples}, f, indent=1)
    print_table(report)
    print(f"written to {path}")
    if not args.keep:
        shutil.rmtree(args.data_dir)
    sys.exit(1 if soak.errors or crashes else 0)


if __name__ == "__main__":
    main()
