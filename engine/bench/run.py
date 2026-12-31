#!/usr/bin/env python3
"""Runs one full benchmark of Olly Engine and writes <results>/<name>.json and <name>.md.

    bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench \
        --name m1-100m --log-rows 100000000 --span-rows 20000000 --days 3

Steps: load spans, load logs, settle and measure the disk, restart, every query once (cold), every
query many times (hot), and the same again while logs arrive at a fixed rate (under load). The cold step has
several rounds, each with its own restart. The rows that arrive under load are later than the time range of the
queries, so every query reads the same rows in every step.

Each step saves its results at once. A `--skip-*` flag leaves a step out and keeps what an earlier run
with the same --name saved for it. With --skip-load the data in --data-dir is used, together with the
seed, the sizes and the time range in the results file.

Try it without the server: --server bench/fake_server.py. Its canned answers have the wrong number of
spans and rows, so the trace queries and the row counts are reported as wrong.
"""

import argparse
import glob
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

DAY = 86_400
# How far the background load can run. It is stopped as soon as the queries are done.
BACKGROUND_SECONDS = 4 * 3600
# The time range of the data ends this long before the load starts, so that no row lies in the future.
MARGIN_SECONDS = 600
# Values of /stats that go up and down. The highest value of each is recorded per phase.
GAUGES = ["memtable_rows", "memtable_bytes", "frozen_generations", "segments", "segment_bytes", "wal_bytes", "active_queries"]


# The counters of a query that add up over the rounds of the cold step.
COUNTERS = ["runs", "errors", "timeouts", "wrong_results", "empty_results", "busy_retries", "skipped"]


class Failed(Exception):
    """A step could not be done. The message is for the user."""


def say(text):
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cpu_seconds(text):
    """Reads the `[[dd-]hh:]mm:ss[.cc]` of ps."""
    days, _, clock = text.rpartition("-")
    total = 0.0
    for part in clock.split(":"):
        total = total * 60 + float(part)
    return total + int(days or 0) * DAY


def measured(q):
    """Whether a query has a latency. A timeout has one: the time until it was stopped."""
    return q["runs"] > q["errors"] - q.get("timeouts", 0)


def merge_cold(rounds):
    """One result from the cold rounds. Each round holds the same queries in the same order, with one run of each."""
    queries = []
    for same in zip(*(r["client"]["queries"] for r in rounds), strict=True):
        one = {k: v for k, v in same[0].items() if not k.endswith("_ms") and k != "ms"}
        one.update({k: sum(q[k] for q in same) for k in COUNTERS if k in one})
        one["rounds_ms"] = [q["p50_ms"] if measured(q) else None for q in same]
        ms = sorted(v for v in one["rounds_ms"] if v is not None)
        if ms:
            one["p50_ms"] = ms[(len(ms) - 1) // 2]
        queries.append(one)
    # The usage is that of the round with the highest peak.
    return {"client": {"rounds": len(rounds), "queries": queries}, "server": max((r["server"] for r in rounds), key=lambda u: u.get("peak_rss_bytes", 0))}


def background_start(config):
    """Start of the background rows in unix seconds: now, but never inside the time range of the queries."""
    return max(int(time.time()), config["start_ts"] // 10**9 + config["span_seconds"] + 60)


def segment_bytes(data_dir, sig):
    """Bytes in the segment files of a signal. The names are those of the current storage format."""
    return sum(os.path.getsize(f) for f in glob.glob(os.path.join(data_dir, "seg", sig + "-*.seg")))


def disk_bytes(path):
    out = subprocess.run(["du", "-sk", path], capture_output=True, text=True, check=True).stdout
    return int(out.split()[0]) * 1024


def process_usage(pid):
    """RSS in bytes and CPU seconds of a process, or None when it is gone.

    Linux `ps` prints CPU time in whole seconds, so there the numbers come from /proc.
    """
    if sys.platform == "linux":
        try:
            with open(f"/proc/{pid}/stat") as f:
                fields = f.read().rsplit(")", 1)[1].split()
        except OSError:
            return None
        ticks = os.sysconf("SC_CLK_TCK")
        # After the command name: field 11 is utime, 12 is stime, 21 is the RSS in pages.
        return int(fields[21]) * os.sysconf("SC_PAGE_SIZE"), (int(fields[11]) + int(fields[12])) / ticks
    out = subprocess.run(["ps", "-o", "rss=,cputime=", "-p", str(pid)], capture_output=True, text=True).stdout.split()
    if len(out) != 2:
        return None
    return int(out[0]) * 1024, cpu_seconds(out[1])


class Sampler:
    """Reads the RSS and CPU time of the server, and its /stats, once per second, for one phase."""

    def __init__(self, server):
        self.server = server
        self.peaks = {}
        self.last_stats = {}
        self.rss = []
        self.cpu = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def sample(self):
        usage = process_usage(self.server.proc.pid)
        if usage:
            self.rss.append(usage[0])
            self.cpu.append(usage[1])
        try:
            self.last_stats = self.server.stats()
        except (OSError, ValueError):
            return
        for key in GAUGES:
            self.peaks[key] = max(self.peaks.get(key, 0), self.last_stats.get(key, 0))

    def run(self):
        while not self.done.wait(1.0):
            self.sample()

    def __enter__(self):
        self.started = time.monotonic()
        self.machine_load = [round(os.getloadavg()[0], 1)]
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()
        self.sample()
        self.seconds = time.monotonic() - self.started
        self.machine_load.append(round(os.getloadavg()[0], 1))

    def report(self):
        if not self.rss:
            return {"seconds": round(self.seconds, 3), "samples": 0}
        cpu = self.cpu[-1] - self.cpu[0]
        return {
            "seconds": round(self.seconds, 3),
            "samples": len(self.rss),
            "peak_rss_bytes": max(self.rss),
            "mean_rss_bytes": sum(self.rss) // len(self.rss),
            "server_cpu_seconds": round(cpu, 2),
            "server_mean_cores": round(cpu / self.seconds, 2),
            "rss_mb_each_second": [b // 1_000_000 for b in self.rss],
            "machine_load_start_end": self.machine_load,
            "peak_stats": self.peaks,
            "last_stats": self.last_stats,
        }


class Server:
    def __init__(self, opts, log_path):
        self.opts = opts
        self.log_path = log_path
        self.proc = None
        self.url = None
        # Start of the data. The server must accept rows this old.
        self.start_ts = None

    def start(self):
        """Starts the server and returns the seconds until it is ready."""
        port = free_port()
        self.url = f"http://127.0.0.1:{port}"
        lookback = int(time.time() - self.start_ts / 1e9) + 2 * DAY
        cmd = [self.opts.server, "--data-dir", self.opts.data_dir, "--listen", f"127.0.0.1:{port}", "--lookback", str(lookback)]
        cmd += ["--shutdown-timeout", str(self.opts.shutdown_timeout)] + self.opts.server_arg
        say("start " + " ".join(cmd))
        with open(self.log_path, "ab") as log:
            self.proc = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        started = time.monotonic()
        while time.monotonic() - started < self.opts.ready_timeout:
            if self.proc.poll() is not None:
                raise Failed(f"the server exited with {self.proc.returncode} before it was ready. See {self.log_path}")
            try:
                with urllib.request.urlopen(self.url + "/readyz", timeout=5) as reply:
                    if reply.status == 200:
                        return round(time.monotonic() - started, 3)
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.05)
        raise Failed(f"the server was not ready after {self.opts.ready_timeout} s")

    def stats(self):
        with urllib.request.urlopen(self.url + "/stats", timeout=30) as reply:
            return json.load(reply)

    def count(self, sig, start, end):
        body = json.dumps({"signal": sig, "start": start, "end": end, "aggs": [{"fn": "count"}]}).encode()
        req = urllib.request.Request(self.url + "/query", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as reply:
            return int(json.load(reply)["groups"][0]["values"][0])

    def settle(self):
        """Waits until nothing is waiting for a flush or a merge. Returns the last stats."""
        deadline = time.monotonic() + self.opts.settle_timeout
        quiet = 0
        while time.monotonic() < deadline:
            self.check_alive()
            stats = self.stats()
            if "frozen_generations" not in stats:
                raise Failed("/stats has no frozen_generations, so it is unknown when the server is settled")
            # Older engines do not merge segments and have no such number.
            quiet = quiet + 1 if stats["frozen_generations"] == 0 and stats.get("compaction_waiting", 0) == 0 else 0
            if quiet == 3:
                return stats
            time.sleep(0.5)
        raise Failed(f"the server did not settle within {self.opts.settle_timeout} s")

    def check_alive(self):
        if self.proc.poll() is not None:
            raise Failed(f"the server died with exit code {self.proc.returncode}. See {self.log_path}")

    def stop(self):
        """Sends SIGTERM and checks that the server exits with 0 in time."""
        self.check_alive()
        started = time.monotonic()
        self.proc.send_signal(signal.SIGTERM)
        try:
            # The flag bounds the drain of requests. The last flush comes on top.
            code = self.proc.wait(self.opts.shutdown_timeout + self.opts.shutdown_grace)
        except subprocess.TimeoutExpired:
            self.kill()
            return {"ok": False, "why": "no exit in time, killed", "seconds": round(time.monotonic() - started, 3)}
        return {"ok": code == 0, "exit_code": code, "seconds": round(time.monotonic() - started, 3)}

    def kill(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


class Benchmark:
    def __init__(self, opts):
        self.opts = opts
        os.makedirs(opts.results_dir, exist_ok=True)
        self.path = os.path.join(opts.results_dir, opts.name + ".json")
        self.log_path = os.path.join(opts.results_dir, opts.name + ".server.log")
        self.results = {}
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.results = json.load(f)
        self.server = Server(opts, self.log_path)
        self.problems = []

    # ---- bookkeeping ----

    def save(self, step, value):
        self.results[step] = value
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.results, f, indent=2)
            f.write("\n")
        os.replace(self.path + ".tmp", self.path)
        with open(os.path.join(self.opts.results_dir, self.opts.name + ".md"), "w") as f:
            f.write(summary(self.results))

    def problem(self, text):
        say("PROBLEM: " + text)
        self.problems.append(text)

    # ---- the load tool ----

    def tool(self, *args):
        return [self.opts.tool, *map(str, args)]

    def read_tool(self, what, code, out, err):
        if err.strip():
            say(f"{what}: {err.strip()}")
        try:
            report = json.loads(out)
        except ValueError:
            raise Failed(f"{what} failed with exit code {code} and no report") from None
        if code != 0:
            self.problem(f"{what} reported errors: {err.strip()}")
        return report

    def run_tool(self, what, args):
        """Runs the tool while watching the server. Returns its report and the usage of the server."""
        say(what)
        with Sampler(self.server) as sampler:
            proc = subprocess.Popen(self.tool(*args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            deadline = time.monotonic() + self.opts.step_timeout
            stopped = None
            while True:
                try:
                    out, err = proc.communicate(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    if stopped is None:
                        stopped = self.reason_to_stop(deadline)
                        if stopped:
                            proc.kill()
        if stopped:
            raise Failed(f"{what}: {stopped}")
        self.server.check_alive()
        return self.read_tool(what, proc.returncode, out, err), sampler.report()

    def reason_to_stop(self, deadline):
        if time.monotonic() > deadline:
            return f"not done after {self.opts.step_timeout} s"
        if self.server.proc.poll() is not None:
            return f"the server died with exit code {self.server.proc.returncode}. See {self.log_path}"
        free = shutil.disk_usage(self.opts.data_dir).free
        if free < self.opts.min_free_gb * 1e9:
            return f"only {free / 1e9:.1f} GB of disk is free"
        return None

    # ---- steps ----

    def configure(self):
        opts = self.opts
        if opts.skip_load:
            if "config" not in self.results:
                raise Failed(f"--skip-load needs the results of the load in {self.path}")
            say("using the seed, the sizes and the time range of the earlier load")
            self.config = self.results["config"]
            self.server.start_ts = self.config["start_ts"]
            opts.days = self.config["days"]
            return
        if os.path.isdir(opts.data_dir) and os.listdir(opts.data_dir):
            raise Failed(f"{opts.data_dir} is not empty. Give an empty directory, or --skip-load to use its data")
        if opts.log_rows < 1 or opts.span_rows < 1:
            raise Failed("--log-rows and --span-rows must be at least 1")
        span_seconds = int(opts.days * DAY)
        if span_seconds < 1:
            raise Failed("--days is too small")
        self.results = {}
        self.config = {
            "name": opts.name, "seed": opts.seed, "log_rows": opts.log_rows, "span_rows": opts.span_rows, "days": opts.days,
            "span_seconds": span_seconds, "start_ts": opts.start_ts or (int(time.time()) - MARGIN_SECONDS - span_seconds) * 10**9,
            "server_args": opts.server_arg, "batch": opts.batch, "conns": opts.conns, "format": opts.format, "encoding": opts.encoding,
            "machine": {"platform": platform.platform(), "cpus": os.cpu_count()}, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        self.server.start_ts = self.config["start_ts"]
        self.save("config", self.config)

    def stream_args(self):
        c = self.config
        return ["--seed", c["seed"], "--start-ts", c["start_ts"], "--span-seconds", c["span_seconds"], "--span-rows", c["span_rows"]]

    def load(self, sig, rows):
        o = self.opts
        args = ["load", "--url", self.server.url, "--signal", sig, "--rows", rows, "--batch", o.batch, "--conns", o.conns]
        args += ["--format", o.format, "--encoding", o.encoding] + self.stream_args()
        report, usage = self.run_tool(f"load {rows} {sig}", args)
        say(f"  {report['rows_per_sec']:,.0f} rows/s")
        if report["rows_acked"] != rows:
            self.problem(f"only {report['rows_acked']} of {rows} {sig} rows were acknowledged")
        with Sampler(self.server) as sampler:
            self.server.settle()
        acked = max(report["rows_acked"], 1)
        cpu = usage.get("server_cpu_seconds", 0) + sampler.report().get("server_cpu_seconds", 0)
        self.save("load_" + sig, {
            "client": report, "server": usage, "settle_seconds": round(sampler.seconds, 3),
            "settle": sampler.report(), "server_cpu_us_per_row": round(cpu * 1e6 / acked, 3),
        })

    def held(self):
        """The rows in the server, and those in the time range of the queries, which must not change."""
        c = self.config
        start, end = c["start_ts"], c["start_ts"] + c["span_seconds"] * 10**9
        found = {}
        for sig, loaded in (("logs", c["log_rows"]), ("traces", c["span_rows"])):
            in_range = self.server.count(sig, start, end)
            found[sig] = {"rows": self.server.count(sig, 0, end + 10**9 * 365 * DAY), "rows_in_range": in_range}
            if in_range != loaded:
                self.problem(f"the queried range holds {in_range:,} {sig} rows instead of {loaded:,}")
        return found

    def describe(self):
        out = subprocess.run(self.tool("describe", "--rows", 100_000, "--total-rows", self.config["log_rows"]), capture_output=True, text=True)
        self.save("corpus", self.read_tool("describe", out.returncode, out.stdout, out.stderr))

    def restart(self):
        """Stops and starts the server and drops the page cache when allowed. Returns what it saw."""
        stopped = self.server.stop()
        if not stopped["ok"]:
            self.problem(f"the server did not stop cleanly: {stopped}")
        bytes_stopped = disk_bytes(self.opts.data_dir)
        purged = self.purge()
        ready = self.server.start()
        stats = self.server.settle()
        return {"stop": stopped, "seconds_until_ready": ready, "page_cache_dropped": purged, "disk_bytes_while_stopped": bytes_stopped, "stats": stats}

    def measure_disk(self, restarted):
        """The disk size after a restart, when nothing waits for a flush."""
        size = disk_bytes(self.opts.data_dir)
        acked = {sig: self.results["load_" + sig]["client"]["rows_acked"] for sig in ("traces", "logs") if "load_" + sig in self.results}
        rows = sum(acked.values())
        signals = {sig: {"rows": n, "segment_bytes": segment_bytes(self.opts.data_dir, sig)} for sig, n in acked.items()}
        for one in signals.values():
            one["segment_bytes_per_row"] = round(one["segment_bytes"] / max(one["rows"], 1), 2)
        if restarted["stats"]["memtable_rows"] > 0:
            self.problem(f"{restarted['stats']['memtable_rows']} rows are still in memory after the restart, so the segment sizes leave them out")
        self.save("restart", {
            **restarted, "disk_bytes": size, "rows": rows, "disk_bytes_per_row": round(size / rows, 2) if rows else None, "signals": signals,
        })

    def purge(self):
        cmd = ["purge"] if sys.platform == "darwin" else ["sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches"]
        if os.geteuid() != 0:
            cmd = ["sudo", "-n"] + cmd
        try:
            ok = subprocess.run(cmd, capture_output=True, timeout=120).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        say("the page cache was dropped" if ok else "the page cache was NOT dropped (needs root), so cold means a cold process only")
        return ok

    def query(self, what, runs, first_run):
        c = self.config
        args = ["query", "--url", self.server.url, "--suite", self.opts.suite, "--runs", runs, "--first-run", first_run]
        args += ["--concurrency", self.opts.concurrency, "--rows", c["log_rows"]] + self.stream_args()
        report, usage = self.run_tool(what, args)
        return {"client": report, "server": usage}

    def cold(self):
        rounds = []
        for k in range(self.opts.cold_rounds):
            restarted = self.restart()
            if k == 0:
                self.measure_disk(restarted)
            # The same parameters in every round, so that the rounds can be compared.
            rounds.append(self.query(f"every query once, cold, round {k + 1}", 1, 0))
        self.save("cold", {**merge_cold(rounds), "rows_held": self.held()})

    def hot(self):
        # One round to warm up, with the parameters of the cold run.
        self.query("warm up", 1, 0)
        found = self.query(f"every query {self.opts.runs} times, hot", self.opts.runs, 1)
        self.save("hot", {**found, "rows_held": self.held()})

    def under_load(self):
        o = self.opts
        if not o.background_rate and "load_logs" not in self.results:
            raise Failed("without --background-rate, the queries under load need the ingest rate of an earlier load step")
        rate = o.background_rate or max(1, int(self.results["load_logs"]["client"]["rows_per_sec"] * o.background_fraction))
        # Rows with the current time, as a live system would send them, from another seed. They lie after the queried range.
        args = ["load", "--url", self.server.url, "--signal", "logs", "--rows", rate * BACKGROUND_SECONDS, "--rate", rate, "--batch", o.batch,
                "--conns", o.conns, "--format", o.format, "--encoding", o.encoding, "--seed", self.config["seed"] + 1,
                "--start-ts", background_start(self.config) * 10**9, "--span-seconds", BACKGROUND_SECONDS]
        say(f"background load at {rate:,} rows/s")
        background = subprocess.Popen(self.tool(*args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(o.background_warmup)
            if background.poll() is not None:
                raise Failed(f"the background load ended early: {background.stderr.read().strip()}")
            found = self.query(f"every query {o.load_runs} times, under load", o.load_runs, 1 + o.runs)
            if background.poll() is not None:
                self.problem("the background load ended before the queries did")
            else:
                background.send_signal(signal.SIGTERM)
            out, err = background.communicate(timeout=120)
        finally:
            if background.poll() is None:
                background.kill()
                background.wait()
        found["background"] = self.read_tool("background load", background.returncode, out, err)
        found["background_target_rows_per_sec"] = rate
        reached = found["background"]["rows_per_sec"]
        if reached < 0.9 * rate:
            self.problem(f"the background load reached only {reached:,.0f} of {rate:,} rows/s")
        self.server.settle()
        found["rows_held"] = self.held()
        self.save("under_load", found)

    def run(self):
        o = self.opts
        self.configure()
        os.makedirs(o.data_dir, exist_ok=True)
        if not o.skip_load:
            self.describe()
        try:
            self.server.start()
            if not o.skip_load:
                self.load("traces", self.config["span_rows"])
                self.load("logs", self.config["log_rows"])
            if not o.skip_cold:
                self.cold()
            if not o.skip_hot:
                self.hot()
            if not o.skip_under_load:
                self.under_load()
            stopped = self.server.stop()
            if not stopped["ok"]:
                self.problem(f"the server did not stop cleanly: {stopped}")
            self.save("final_stop", stopped)
        finally:
            self.server.kill()
            self.save("problems", self.problems)


# ---- the summary ----

def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def mb(n):
    return f"{n / 1e6:,.0f}" if n is not None else "-"


def queries_of(results, step):
    return {q["name"]: q for q in results.get(step, {}).get("client", {}).get("queries", [])}


def latency(q, *keys):
    """Latencies in ms. A dash when no run succeeded."""
    if q is None or not measured(q):
        return ["-"] * len(keys)
    return [f"{q[k]:,.1f}" for k in keys]


def summary(results):
    c = results.get("config", {})
    out = [f"# Benchmark {c.get('name', '')}\n"]
    out.append(f"{c.get('log_rows', 0):,} log lines and {c.get('span_rows', 0):,} spans over {c.get('days')} days, seed {c.get('seed')}. "
               f"Started {c.get('started')} on {c.get('machine', {}).get('platform')}.\n")
    if results.get("problems"):
        out.append("## Problems\n")
        out += [f"- {p}" for p in results["problems"]] + [""]
    corpus = results.get("corpus")
    if corpus:
        out.append("## Corpus\n")
        keys = ["otlp_proto_bytes_per_row", "otlp_json_bytes_per_row", "ndjson_bytes_per_row", "ndjson_zstd_ratio", "distinct_templates"]
        out.append(table(["signal"] + keys, [[s] + [corpus[s][k] for k in keys] for s in ("logs", "traces")]))
    loads = [(s, results["load_" + s]) for s in ("traces", "logs") if "load_" + s in results]
    if loads:
        out.append("## Ingest\n")
        head = ["signal", "rows/s", "payload MB/s", "ack p50 ms", "ack p99 ms", "retries", "server CPU s", "server CPU us/row", "server cores", "settle s"]
        rows = []
        for s, r in loads:
            k = r["client"]
            rows.append([s, f"{k['rows_per_sec']:,.0f}", f"{k['payload_mb_per_sec']:,.0f}", k["ack"]["p50_ms"], k["ack"]["p99_ms"],
                         k["retries_429"] + k["retries_503"], r["server"].get("server_cpu_seconds", "-"), r["server_cpu_us_per_row"], r["server"].get("server_mean_cores", "-"), r["settle_seconds"]])
        out.append(table(head, rows))
        out.append("CPU us/row includes the time to settle after the load. The other CPU columns do not.\n")
    restart = results.get("restart")
    if restart:
        out.append("## Disk and restart\n")
        out.append(f"- {mb(restart['disk_bytes'])} MB on disk, {restart['disk_bytes_per_row']} bytes per row, after the restart.")
        for sig, one in restart["signals"].items():
            out.append(f"- {sig}: {mb(one['segment_bytes'])} MB in segment files, {one['segment_bytes_per_row']} bytes per row.")
        out.append(f"- Ready {restart['seconds_until_ready']} s after the start. The stop took {restart['stop']['seconds']} s.")
        out.append("- The page cache was dropped before the cold run.\n" if restart["page_cache_dropped"]
                   else "- The page cache was not dropped (needs root). Cold means a cold process with a warm page cache.\n")
    phases = [(p, results[p]["server"]) for p in ("load_traces", "load_logs", "cold", "hot", "under_load") if p in results]
    if phases:
        out.append("## Server during each phase\n")
        out.append(table(["phase", "peak RSS MB", "mean RSS MB", "CPU seconds", "peak rows in memory MB", "peak WAL MB", "machine load, start and end"],
                         [[p, mb(u.get("peak_rss_bytes")), mb(u.get("mean_rss_bytes")), u.get("server_cpu_seconds", "-"),
                           mb(u.get("peak_stats", {}).get("memtable_bytes")), mb(u.get("peak_stats", {}).get("wal_bytes")),
                           " and ".join(map(str, u.get("machine_load_start_end", ["-"])))] for p, u in phases]))
        out.append("The machine load is the 1 minute load average. It includes this benchmark.\n")
    cold, hot, load = (queries_of(results, s) for s in ("cold", "hot", "under_load"))
    if cold or hot or load:
        out.append("## Query latency in ms\n")
        head = ["query", "cold, first round", "cold median", "hot p50", "hot p95", "hot p99", "load p50", "load p95", "load p99", "mean results", "errors", "timeouts", "wrong"]
        counts = [str(max((q["runs"] for q in d.values()), default=0)) for d in (cold, hot, load)]
        out.append(f"Runs per query: {counts[0]} cold, each after its own restart, {counts[1]} hot, {counts[2]} under load. With fewer than 100 runs, p99 is the slowest run. "
                   "A query that timed out counts with the time until it was stopped.\n")
        rows = []
        for name in dict.fromkeys([*cold, *hot, *load]):
            all_of = [d[name] for d in (cold, hot, load) if name in d]
            first = (cold.get(name) or {}).get("rounds_ms", [None])[0]
            rows.append([name, f"{first:,.1f}" if first is not None else "-"] + latency(cold.get(name), "p50_ms") + latency(hot.get(name), "p50_ms", "p95_ms", "p99_ms")
                        + latency(load.get(name), "p50_ms", "p95_ms", "p99_ms")
                        + [f"{(hot.get(name) or all_of[0])['mean_results']:,.0f}", sum(q["errors"] for q in all_of), sum(q.get("timeouts", 0) for q in all_of), sum(q["wrong_results"] for q in all_of)])
        out.append(table(head, rows))
    if "under_load" in results:
        u = results["under_load"]
        out.append(f"Background load: {u['background']['rows_per_sec']:,.0f} rows/s reached, {u['background_target_rows_per_sec']:,} wanted. "
                   f"It added {u['background']['rows_acked']:,} log lines by the end of the phase. They are later than the range of the queries.\n")
    held = [(p, results[p]["rows_held"]) for p in ("cold", "hot", "under_load") if "rows_held" in results.get(p, {})]
    if held:
        out.append("## Rows held at the end of each phase\n")
        out.append(table(["phase", "logs", "logs in the queried range", "spans", "spans in the queried range"],
                         [[p] + [f"{h[s][k]:,}" for s in ("logs", "traces") for k in ("rows", "rows_in_range")] for p, h in held]))
    return "\n".join(out)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server", required=True, help="path of the olly binary")
    p.add_argument("--tool", required=True, help="path of the ollybench binary")
    p.add_argument("--data-dir", required=True, help="data directory of the server. It must be empty, except with --skip-load")
    p.add_argument("--name", required=True, help="name of the results files")
    p.add_argument("--results-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    p.add_argument("--log-rows", type=int, default=10_000_000)
    p.add_argument("--span-rows", type=int, default=10_000_000)
    p.add_argument("--days", type=float, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--start-ts", type=int, default=0, help="start of the data in unix nanoseconds. 0 means that the data end shortly before now")
    p.add_argument("--batch", type=int, default=5000)
    p.add_argument("--conns", type=int, default=8)
    p.add_argument("--format", default="proto", choices=["proto", "json"])
    p.add_argument("--encoding", default="none", choices=["none", "gzip", "zstd"])
    p.add_argument("--suite", default="all", choices=["triage", "search", "trace", "agg", "all"])
    p.add_argument("--runs", type=int, default=30, help="runs of each query, hot")
    p.add_argument("--cold-rounds", type=int, default=3, help="cold rounds. Each one restarts the server and runs every query once")
    p.add_argument("--load-runs", type=int, default=10, help="runs of each query under load")
    p.add_argument("--background-rate", type=int, default=0, help="background load in rows per second. 0 means --background-fraction")
    p.add_argument("--concurrency", type=int, default=1, help="queries at the same time")
    p.add_argument("--background-fraction", type=float, default=0.5, help="background load, as a part of the measured log ingest rate")
    p.add_argument("--background-warmup", type=float, default=10, help="seconds of background load before the queries start")
    p.add_argument("--server-arg", action="append", default=[], help="extra argument for the server, repeatable: --server-arg=--workers --server-arg=8")
    p.add_argument("--skip-load", action="store_true", help="use the data that an earlier run loaded")
    p.add_argument("--skip-cold", action="store_true", help="leave out the restart, the disk size after it, and the cold run")
    p.add_argument("--skip-hot", action="store_true")
    p.add_argument("--skip-under-load", action="store_true")
    p.add_argument("--ready-timeout", type=float, default=300)
    p.add_argument("--settle-timeout", type=float, default=900)
    p.add_argument("--step-timeout", type=float, default=4 * 3600, help="limit for one load or one query step")
    p.add_argument("--shutdown-timeout", type=int, default=30, help="passed to the server")
    p.add_argument("--shutdown-grace", type=float, default=60, help="extra time for the last flush before the server is killed")
    p.add_argument("--min-free-gb", type=float, default=3, help="stop when less disk than this is free")
    opts = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", opts.name):
        p.error("--name may hold letters, digits, dots, dashes and underscores")
    if opts.cold_rounds < 1 or opts.background_rate < 0:
        p.error("--cold-rounds must be at least 1 and --background-rate at least 0")
    opts.server = os.path.abspath(opts.server)
    opts.tool = os.path.abspath(opts.tool)
    return opts


def main():
    bench = None
    try:
        bench = Benchmark(parse_args())
        bench.run()
    except (Failed, OSError, subprocess.SubprocessError) as e:
        print(f"run.py: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("run.py: interrupted", file=sys.stderr)
        return 130
    say(f"results in {bench.path}")
    return 1 if bench.problems else 0


if __name__ == "__main__":
    sys.exit(main())
