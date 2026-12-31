#!/usr/bin/env python3
"""Runs one full benchmark of Olly Engine and writes <results>/<name>.json and <name>.md.

    bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench \
        --name m1-100m --log-rows 100000000 --span-rows 20000000 --days 3

Steps: load spans, load logs, measure the disk, and then the queries in up to four states:

- cold: a restart with an empty page cache before every single query,
- hot: rounds of all queries,
- under load: rounds on a fixed schedule while logs arrive, once per rate in --background-rates. Each time the server starts
  with a copy of the data as they were after the load.

The logs that arrive under load are later than the time range of the queries, so every query reads the same rows in
every state. `benchmark/ch_run.py` measures ClickHouse by the same rules, which are in `measure.py`.

Try it without the server: --server bench/fake_server.py. Its canned answers have the wrong number of spans and rows,
so the trace queries and the row counts are reported as wrong.
"""

import argparse
import glob
import json
import os
import platform
import resource
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import measure
from measure import DAY, Failed, Sampler, disk_bytes, mb, process_usage, say, table

# How far the background load can run. It is stopped when the time of the phase is over.
BACKGROUND_SECONDS = 4 * 3600
# Values of /stats that go up and down. The highest value of each is recorded per phase.
GAUGES = ["memtable_rows", "memtable_bytes", "frozen_generations", "segments", "segment_bytes", "wal_bytes", "active_queries"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def segment_bytes(data_dir, sig):
    """Bytes in the segment files of a signal. The names are those of the current storage format."""
    return sum(os.path.getsize(f) for f in glob.glob(os.path.join(data_dir, "seg", sig + "-*.seg")))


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
        """Sends SIGTERM and checks that the server exits with 0 in time. The server flushes its memory before it exits."""
        self.check_alive()
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        used = process_usage(self.proc.pid)
        started = time.monotonic()
        self.proc.send_signal(signal.SIGTERM)
        try:
            # The flag bounds the drain of requests. The last flush comes on top.
            code = self.proc.wait(self.opts.shutdown_timeout + self.opts.shutdown_grace)
        except subprocess.TimeoutExpired:
            self.kill()
            return {"ok": False, "why": "no exit in time, killed", "seconds": round(time.monotonic() - started, 3)}
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        # The CPU time of the whole life of the process, which only its end tells, less what it had used before.
        cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime - (used[1] if used else 0)
        return {"ok": code == 0, "exit_code": code, "seconds": round(time.monotonic() - started, 3), "cpu_seconds": round(max(cpu, 0), 2)}

    def kill(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


class Benchmark:
    def __init__(self, opts):
        self.opts = opts
        os.makedirs(opts.results_dir, exist_ok=True)
        self.base = os.path.join(opts.results_dir, opts.name)
        self.results = {}
        self.server = Server(opts, self.base + ".server.log")
        self.problems = []
        self.copy = opts.data_dir.rstrip("/") + ".loaded"

    # ---- bookkeeping ----

    def save(self, step, value):
        self.results[step] = value
        measure.dump(self.results, self.base + ".json")
        with open(self.base + ".md", "w") as f:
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

    def watch(self):
        """A sampler that also keeps the peaks of /stats."""
        self.peaks = {}

        def read_stats():
            try:
                stats = self.server.stats()
            except (OSError, ValueError):
                return
            for key in GAUGES:
                self.peaks[key] = max(self.peaks.get(key, 0), stats.get(key, 0))

        return Sampler(self.server.proc.pid, read_stats)

    def run_tool(self, what, args):
        """Runs the tool while watching the server. Returns its report and the usage of the server."""
        with self.watch() as sampler:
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
        return self.read_tool(what, proc.returncode, out, err), {**sampler.report(), "peak_stats": self.peaks}

    def reason_to_stop(self, deadline):
        if time.monotonic() > deadline:
            return f"not done after {self.opts.step_timeout} s"
        if self.server.proc.poll() is not None:
            return f"the server died with exit code {self.server.proc.returncode}. See {self.server.log_path}"
        free = shutil.disk_usage(self.opts.data_dir).free
        if free < self.opts.min_free_gb * 1e9:
            return f"only {free / 1e9:.1f} GB of disk is free"
        return None

    # ---- steps ----

    def configure(self):
        opts = self.opts
        if os.path.isdir(opts.data_dir) and os.listdir(opts.data_dir):
            raise Failed(f"{opts.data_dir} is not empty")
        if os.path.exists(self.copy):
            raise Failed(f"{self.copy} exists. An earlier run left it")
        os.makedirs(opts.data_dir, exist_ok=True)
        self.config = {
            "engine": "olly", **measure.run_config(opts), "commit": opts.commit,
            "server_args": opts.server_arg, "batch": opts.batch, "conns": opts.conns, "format": opts.format, "encoding": opts.encoding,
            "machine": {"platform": platform.platform(), "cpus": os.cpu_count(), "description": opts.machine},
        }
        self.server.start_ts = self.config["start_ts"]
        self.save("config", self.config)

    def stream_args(self):
        c = self.config
        return ["--corpus", c["corpus_profile"], "--seed", c["seed"], "--start-ts", c["start_ts"], "--span-seconds", c["span_seconds"], "--span-rows", c["span_rows"]]

    def load(self, sig, rows):
        o = self.opts
        args = ["load", "--url", self.server.url, "--signal", sig, "--rows", rows, "--batch", o.batch, "--conns", o.conns]
        args += ["--format", o.format, "--encoding", o.encoding] + self.stream_args()
        say(f"load {rows:,} {sig}")
        report, usage = self.run_tool("load", args)
        say(f"  {report['rows_per_sec']:,.0f} rows/s")
        if report["rows_acked"] != rows:
            self.problem(f"only {report['rows_acked']} of {rows} {sig} rows were acknowledged")
        started = time.monotonic()
        with self.watch() as sampler:
            self.server.settle()
        settle = sampler.report()
        # Rows below the flush size stay in memory. The stop writes them out, so that this phase pays for all of its rows.
        flush = self.server.stop()
        if not flush["ok"]:
            self.problem(f"the server did not stop cleanly: {flush}")
        self.server.start()
        with self.watch() as merging:
            stats = self.server.settle()
        if stats["memtable_rows"] > 0:
            self.problem(f"{stats['memtable_rows']} rows are in memory after the flush")
        merge = merging.report()
        cpu = usage["server_cpu_seconds"] + settle["server_cpu_seconds"] + flush["cpu_seconds"] + merge["server_cpu_seconds"]
        self.save("load_" + sig, {
            "client": report, "server": usage, "settle_seconds": round(time.monotonic() - started, 3), "settle": settle, "flush": flush, "merge": merge,
            "server_cpu_us_per_row": round(cpu * 1e6 / max(report["rows_acked"], 1), 3),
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
        args = self.tool("describe", "--corpus", self.config["corpus_profile"], "--rows", 100_000, "--total-rows", self.config["log_rows"])
        out = subprocess.run(args, capture_output=True, text=True)
        self.save("corpus", self.read_tool("describe", out.returncode, out.stdout, out.stderr))

    def restart(self):
        """Stops the server, drops the page cache and starts the server. Returns what it saw."""
        stopped = self.server.stop()
        if not stopped["ok"]:
            self.problem(f"the server did not stop cleanly: {stopped}")
        measure.drop_page_cache()
        return {"stop": stopped, "page_cache_dropped": True, "seconds_until_ready": self.server.start()}

    def keep_copy(self):
        """Copies the loaded data, so that every phase under load can start from them."""
        self.server.stop()
        self.copy_data(self.opts.data_dir, self.copy)
        self.server.start()

    def restore_copy(self):
        self.server.stop()
        shutil.rmtree(self.opts.data_dir)
        self.copy_data(self.copy, self.opts.data_dir)
        self.server.start()
        self.server.settle()

    @staticmethod
    def copy_data(source, target):
        subprocess.run(["cp", "-Rp", source, target], check=True)

    def measure_disk(self):
        restarted = self.restart()
        stats = self.server.settle()
        size = disk_bytes(self.opts.data_dir)
        acked = {sig: self.results["load_" + sig]["client"]["rows_acked"] for sig in ("traces", "logs")}
        rows = sum(acked.values())
        signals = {sig: {"rows": n, "segment_bytes": segment_bytes(self.opts.data_dir, sig)} for sig, n in acked.items()}
        for one in signals.values():
            one["segment_bytes_per_row"] = round(one["segment_bytes"] / max(one["rows"], 1), 2)
        self.save("restart", {**restarted, "disk_bytes": size, "rows": rows, "disk_bytes_per_row": round(size / rows, 2), "signals": signals, "stats": stats})

    def query(self, first_run, *options):
        args = ["query", "--url", self.server.url, "--first-run", first_run, "--timeout-ms", measure.QUERY_SECONDS * 1000, "--rows", self.config["log_rows"], *options]
        report, usage = self.run_tool("queries", args + self.stream_args())
        return {"client": {**report, "queries": [measure.summarize(q) for q in report["queries"]]}, "server": usage}

    def cold(self):
        o = self.opts
        names = [q["name"] for q in json.loads(subprocess.run(self.tool("list"), capture_output=True, text=True, check=True).stdout)]
        say(f"every query {o.cold_samples} times, each after a restart with an empty page cache")
        found = []
        for k in range(o.cold_samples):
            for name in names:
                self.restart()
                found.append(self.query(measure.first_run("cold") + k, "--runs", 1, "--only", name))
        self.save("cold", {**measure.join_cold(found), "rows_held": self.held()})

    def hot(self):
        say(f"{self.opts.runs} rounds of all queries, hot")
        self.query(0, "--runs", self.opts.warmup_rounds)
        self.save("hot", {**self.query(measure.first_run("hot"), "--runs", self.opts.runs), "rows_held": self.held()})

    def under_load(self, state, rate):
        o = self.opts
        peak = self.results["load_logs"]["client"]["rows_per_sec"]
        wanted = measure.background_rate(rate, peak)
        self.restore_copy()
        before = self.held()
        measure.check_start(before, self.problem)
        self.query(0, "--runs", o.warmup_rounds)
        # Rows with the current time, as a live system would send them, from another seed. They lie after the queried range.
        args = ["load", "--url", self.server.url, "--signal", "logs", "--rows", wanted * BACKGROUND_SECONDS, "--rate", wanted, "--batch", o.batch,
                "--conns", o.conns, "--format", o.format, "--encoding", o.encoding, "--corpus", o.corpus_profile, "--seed", self.config["seed"] + 1,
                "--start-ts", measure.background_start(self.config) * 10**9, "--span-seconds", BACKGROUND_SECONDS]
        say(f"{o.load_rounds} rounds, one every {o.load_interval} s, with {wanted:,} logs/s in the background")
        background = subprocess.Popen(self.tool(*args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(o.background_warmup)
            if background.poll() is not None:
                raise Failed(f"the background load ended early: {background.stderr.read().strip()}")
            first, started = self.server.stats()["ingest_rows_logs"], time.monotonic()
            found = self.query(measure.first_run(state), "--runs", o.load_rounds, "--interval", o.load_interval)
            last, seconds = self.server.stats()["ingest_rows_logs"], time.monotonic() - started
            if background.poll() is not None:
                self.problem("the background load ended before the queries did")
            else:
                background.send_signal(signal.SIGTERM)
            out, err = background.communicate(timeout=120)
        finally:
            if background.poll() is None:
                background.kill()
                background.wait()
        report = self.read_tool("background load", background.returncode, out, err)
        found["background"] = {"rows_acked": report["rows_acked"], "seconds": round(seconds, 3), "rows_per_sec": round((last - first) / seconds, 1), "client": report}
        found["background_target_rows_per_sec"] = wanted
        measure.check_rate(found, rate, peak, self.problem)
        self.server.settle()
        found["rows_held_before"], found["rows_held"] = before, self.held()
        self.save(state, found)

    def run(self):
        self.configure()
        self.describe()
        try:
            self.server.start()
            self.load("traces", self.config["span_rows"])
            self.load("logs", self.config["log_rows"])
            self.measure_disk()
            if "load" in self.opts.states:
                self.keep_copy()
            if "cold" in self.opts.states:
                self.cold()
            if "hot" in self.opts.states:
                self.hot()
            if "load" in self.opts.states:
                for state, rate in self.opts.rates.items():
                    self.under_load(state, rate)
            stopped = self.server.stop()
            if not stopped["ok"]:
                self.problem(f"the server did not stop cleanly: {stopped}")
        except Exception as e:
            self.problems.append(f"the run stopped early: {e}")
            raise
        finally:
            self.server.kill()
            shutil.rmtree(self.copy, ignore_errors=True)
            self.save("problems", self.problems)


# ---- the summary ----

def summary(results):
    c = results["config"]
    out = [f"# Olly benchmark {c['name']}\n",
           f"{c['log_rows']:,} log lines and {c['span_rows']:,} spans over {c['days']} days, seed {c['seed']}, corpus `{c['corpus_profile']}`. Started {c['started']}.\n",
           f"- Machine: {c['machine']['description'] or c['machine']['platform']}, {c['machine']['cpus']} CPUs.", f"- Commit: {c['commit'] or 'unknown'}.",
           "- Durability: the server syncs its write-ahead log before it acknowledges a batch.\n"]
    out += measure.list_section("Problems", results.get("problems"))
    corpus = results.get("corpus")
    if corpus:
        keys = ["otlp_proto_bytes_per_row", "otlp_json_bytes_per_row", "ndjson_bytes_per_row", "ndjson_zstd_ratio", "distinct_templates"]
        out += ["## Corpus\n", table(["signal"] + keys, [[s] + [corpus[s][k] for k in keys] for s in ("logs", "traces")])]
    loads = [(s, results["load_" + s]) for s in ("traces", "logs") if "load_" + s in results]
    if loads:
        rows = []
        for s, r in loads:
            k = r["client"]
            rows.append([s, f"{k['rows_per_sec']:,.0f}", f"{k['payload_mb_per_sec']:,.0f}", k["ack"]["p50_ms"], k["ack"]["p99_ms"], k["retries_429"] + k["retries_503"],
                         r["server"]["server_cpu_seconds"], r["server_cpu_us_per_row"], r["server"]["server_mean_cores"], r["settle_seconds"]])
        out += ["## Ingest\n", table(["signal", "rows/s", "payload MB/s", "ack p50 ms", "ack p99 ms", "retries", "server CPU s", "server CPU us/row", "server cores", "settle s"], rows),
                "After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.\n"]
    restart = results.get("restart")
    if restart:
        out += ["## Disk\n", f"- {mb(restart['disk_bytes'])} MB on disk, {restart['disk_bytes_per_row']} bytes per row."]
        out += [f"- {sig}: {mb(one['segment_bytes'])} MB in segment files, {one['segment_bytes_per_row']} bytes per row." for sig, one in restart["signals"].items()]
        out += [f"- Ready {restart['seconds_until_ready']} s after the start.\n"]
    return "\n".join(out + measure.phase_section(results) + measure.query_sections(results))


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server", required=True, help="path of the olly binary")
    p.add_argument("--tool", required=True, help="path of the ollybench binary")
    p.add_argument("--data-dir", required=True, help="data directory of the server. It must be empty")
    p.add_argument("--name", required=True, help="name of the results files")
    p.add_argument("--results-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    p.add_argument("--machine", default="", help="description of the machine for the report")
    p.add_argument("--commit", default="", help="commit of the engine for the report")
    measure.add_options(p)
    p.add_argument("--batch", type=int, default=5000)
    p.add_argument("--conns", type=int, default=8)
    p.add_argument("--format", default="proto", choices=["proto", "json"])
    p.add_argument("--encoding", default="none", choices=["none", "gzip", "zstd"])
    p.add_argument("--server-arg", action="append", default=[], help="extra argument for the server, repeatable: --server-arg=--workers --server-arg=8")
    p.add_argument("--ready-timeout", type=float, default=300)
    p.add_argument("--settle-timeout", type=float, default=900)
    p.add_argument("--step-timeout", type=float, default=4 * 3600, help="limit for one load or one query step")
    p.add_argument("--shutdown-timeout", type=int, default=30, help="passed to the server")
    p.add_argument("--shutdown-grace", type=float, default=60, help="extra time for the last flush before the server is killed")
    p.add_argument("--min-free-gb", type=float, default=3, help="stop when less disk than this is free")
    opts = p.parse_args()
    measure.check_options(p, opts)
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
    say(f"results in {bench.base}.json and .md")
    return 1 if bench.problems else 0


if __name__ == "__main__":
    sys.exit(main())
