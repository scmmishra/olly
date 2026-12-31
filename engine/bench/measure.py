"""What `run.py` (Olly) and `benchmark/ch_run.py` (ClickHouse) share, so that both engines are measured by the same rules."""

import json
import math
import os
import re
import subprocess
import sys
import threading
import time

DAY = 86_400
QUERY_SECONDS = 60
# The states in which queries run. The spec asks for a background load of half the peak ingest rate. The common rate
# gives both engines the same work.
STATES = {"cold": "cold", "hot": "hot", "under_load": "under load, common rate", "under_load_half": "under load, half of own peak"}
# A query with fewer samples in a state is flagged.
FEW_SAMPLES = 5
# The background load must reach this part of the wanted rate while the queries run.
MIN_RATE = 0.95
# `half` aims a little above half of the peak, and must reach half.
HALF_TARGET, HALF_LEAST = 0.52, 0.50
# After this many timeouts in a state, the rest of the runs of a query are left out. `ollybench` has the same rule.
MAX_TIMEOUTS = 3


class Failed(Exception):
    """A step could not be done. The message is for the user."""


def say(text):
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


# ---- processes ----

def cpu_seconds(text):
    """Reads the `[[dd-]hh:]mm:ss[.cc]` of ps."""
    days, _, clock = text.rpartition("-")
    total = 0.0
    for part in clock.split(":"):
        total = total * 60 + float(part)
    return total + int(days or 0) * DAY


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
        # After the command name: field 11 is utime, 12 is stime, 21 is the RSS in pages.
        return int(fields[21]) * os.sysconf("SC_PAGE_SIZE"), (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    out = subprocess.run(["ps", "-o", "rss=,cputime=", "-p", str(pid)], capture_output=True, text=True).stdout.split()
    if len(out) != 2:
        return None
    return int(out[0]) * 1024, cpu_seconds(out[1])


def high_water(pid):
    """The highest RSS since the start of the process or the last `reset_high_water`. None without /proc."""
    try:
        with open(f"/proc/{pid}/status") as f:
            return next((int(line.split()[1]) * 1024 for line in f if line.startswith("VmHWM:")), None)
    except OSError:
        return None


def reset_high_water(pid):
    if sys.platform != "linux":
        return
    try:
        with open(f"/proc/{pid}/clear_refs", "w") as f:
            f.write("5")
    except OSError as e:
        raise Failed(f"the highest RSS of process {pid} cannot be set back, which needs root: {e}") from None


def drop_page_cache():
    """Raises when the cache could not be dropped."""
    cmd = ["purge"] if sys.platform == "darwin" else ["sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches"]
    if os.geteuid() != 0:
        cmd = ["sudo", "-n"] + cmd
    try:
        subprocess.run(cmd, capture_output=True, timeout=300, check=True)
    except (OSError, subprocess.SubprocessError) as e:
        raise Failed(f"the page cache was not dropped, which needs root: {e}") from None


class Sampler:
    """Watches a process for one phase: RSS and CPU time once per second, and the highest RSS that the kernel saw.

    `each_second` is called with every sample, for numbers that only one of the engines has.
    """

    def __init__(self, pid, each_second=lambda: None):
        self.pid = pid
        self.each_second = each_second
        self.samples = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def sample(self):
        now = process_usage(self.pid)
        if now:
            self.samples.append(now)
        self.each_second()

    def watch(self):
        while not self.done.wait(1.0):
            self.sample()

    def __enter__(self):
        self.started = time.monotonic()
        self.load = [round(os.getloadavg()[0], 1)]
        reset_high_water(self.pid)
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()
        self.sample()
        self.high_water = high_water(self.pid)
        self.seconds = time.monotonic() - self.started
        self.load.append(round(os.getloadavg()[0], 1))

    def report(self):
        if not self.samples or process_usage(self.pid) is None:
            raise Failed(f"process {self.pid} ended during a phase")
        rss = [s[0] for s in self.samples]
        cpu = self.samples[-1][1] - self.samples[0][1]
        return {"seconds": round(self.seconds, 3), "samples": len(rss), "peak_rss_bytes": max(rss), "mean_rss_bytes": sum(rss) // len(rss),
                "high_water_bytes": self.high_water, "server_cpu_seconds": round(cpu, 2), "server_mean_cores": round(cpu / self.seconds, 2),
                "rss_mb_each_second": [b // 1_000_000 for b in rss], "machine_load_start_end": self.load}


def disk_bytes(path, *options):
    out = subprocess.run(["du", "-sk", *options, path], capture_output=True, text=True, check=True).stdout
    return int(out.split()[0]) * 1024


# ---- the queries ----

def quantile(ordered, q):
    """The value at quantile `q` of a sorted list, by nearest rank."""
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def latencies(ms):
    if not ms:
        return {}
    ordered = sorted(ms)
    return {**{f"p{p}_ms": round(quantile(ordered, p / 100), 3) for p in (50, 95, 99)}, "max_ms": round(ordered[-1], 3)}


def summarize(query):
    """Adds counts and latencies to a query that has `samples`: lists of run number, ms, results and state.

    A timeout counts with the time until the query was stopped. Another error and a run that was left out have no latency.
    """
    samples = query["samples"]
    count = {state: sum(s[3] == state for s in samples) for state in ("ok", "timeout", "error", "wrong", "left out")}
    answered = [s[2] for s in samples if s[3] in ("ok", "wrong")]
    rest = {k: v for k, v in query.items() if k != "samples"}
    return {**rest, "runs": len(samples), "errors": count["error"], "timeouts": count["timeout"], "wrong_results": count["wrong"], "skipped": count["left out"],
            "mean_results": round(sum(answered) / len(answered), 3) if answered else 0,
            **latencies([s[1] for s in samples if s[3] not in ("error", "left out")]), "samples": samples}


def join_cold(observations):
    """One state from single queries, each run after a restart of its own. The server usage is the highest peak and the sum of the CPU time."""
    queries = {}
    for found in observations:
        for q in found["client"]["queries"]:
            queries.setdefault(q["name"], {**q, "samples": []})["samples"] += q["samples"]
    usage = [o["server"] for o in observations]
    peak = max(usage, key=lambda u: u["peak_rss_bytes"])
    water = [u["high_water_bytes"] for u in usage if u["high_water_bytes"]]
    return {"client": {"seconds": round(sum(u["seconds"] for u in usage), 3), "queries": [summarize({k: q[k] for k in ("suite", "name", "samples")}) for q in queries.values()]},
            "server": {"seconds": round(sum(u["seconds"] for u in usage), 3), "peak_rss_bytes": peak["peak_rss_bytes"], "mean_rss_bytes": sum(u["mean_rss_bytes"] for u in usage) // len(usage),
                       "high_water_bytes": max(water, default=None), "server_cpu_seconds": round(sum(u["server_cpu_seconds"] for u in usage), 2)}}


# ---- the background load ----

def background_start(config):
    """Start of the background rows in unix seconds: now, but never inside the time range of the queries."""
    return max(int(time.time()), config["start_ts"] // 10**9 + config["span_seconds"] + 60)


def parse_rates(text):
    """`115000,half` as {state: rows per second}, where None stands for half of the engine's own peak."""
    rates = {}
    for part in text.split(","):
        state, rate = ("under_load_half", None) if part.strip() == "half" else ("under_load", int(part))
        if state in rates or (rate is not None and rate < 1):
            raise ValueError(text)
        rates[state] = rate
    return rates


def check_start(held, problem):
    """A phase under load must start with the loaded rows and no others."""
    for signal, n in held.items():
        if n["rows"] != n["rows_in_range"]:
            problem(f"a phase under load started with {n['rows'] - n['rows_in_range']:,} {signal} rows of an earlier phase")


def background_rate(rate, peak):
    """The rate to aim for: the given one, or a little more than half of the engine's own peak."""
    return rate or int(peak * HALF_TARGET)


def check_rate(found, rate, peak, problem):
    """Compares the rate that was reached while the queries ran with the least that the state allows."""
    reached = found["background"]["rows_per_sec"]
    least = MIN_RATE * rate if rate else HALF_LEAST * peak
    if reached < least:
        problem(f"the background load reached only {reached:,.0f} rows/s while the queries ran, and {least:,.0f} are needed")


# ---- results ----

def dump(results, path):
    """Writes JSON with the lists of plain values and the samples on one line each."""
    text = json.dumps(results, indent=2)
    text = re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r",\s+", ", ", m[1]) + "]", text)
    text = re.sub(r"\],\s+\[", "], [", text)
    with open(path + ".tmp", "w") as f:
        f.write(text + "\n")
    os.replace(path + ".tmp", path)


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]) + "\n"


def mb(n):
    return f"{n / 1e6:,.0f}" if n is not None else "-"


def list_section(title, items):
    return [f"## {title}\n"] + [f"- {x}" for x in items] + [""] if items else []


def phase_section(results):
    phases = [(p, results[p]["server"]) for p in ("load_traces", "load_logs", *STATES) if p in results]
    if not phases:
        return []
    return ["## Server during each phase\n",
            table(["phase", "peak RSS MB, each second", "highest RSS MB, kernel", "mean RSS MB", "CPU seconds", "seconds"],
                  [[STATES.get(p, p), mb(u["peak_rss_bytes"]), mb(u["high_water_bytes"]), mb(u["mean_rss_bytes"]), u["server_cpu_seconds"], round(u["seconds"])] for p, u in phases]),
            "The cold row is over all the restarts: the highest peak, and the sum of the CPU time.\n"]


def query_sections(results):
    """The latency tables, the background load and the rows held, for the states that were measured."""
    states = [s for s in STATES if s in results]
    out = []
    for state in states:
        out += [f"## Queries, {STATES[state]}\n",
                table(["query", "samples", "p50 ms", "p95 ms", "p99 ms", "max ms", "mean results", "timeouts", "errors", "wrong", "left out"],
                      [[q["name"], f"{q['runs']}{' (few)' if q['runs'] < FEW_SAMPLES else ''}"] + [f"{q[k]:,.1f}" if k in q else "-" for k in ("p50_ms", "p95_ms", "p99_ms", "max_ms")]
                       + [f"{q['mean_results']:,.0f}", q["timeouts"], q["errors"], q["wrong_results"], q["skipped"]] for q in results[state]["client"]["queries"]])]
        if state == "cold":
            out.append("Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.\n")
        if "background" in results[state]:
            b = results[state]["background"]
            out.append(f"Background load: {b['rows_per_sec']:,.0f} rows/s reached, {results[state]['background_target_rows_per_sec']:,} wanted, over the {b['seconds']:,.0f} s of the queries. "
                       f"The state added {b['rows_acked']:,} logs, all later than the range of the queries.\n")
    held = [(s, results[s]["rows_held"]) for s in states if "rows_held" in results[s]]
    if held:
        out += ["## Rows held at the end of each state\n",
                table(["state", "logs", "logs in the queried range", "spans", "spans in the queried range"],
                      [[STATES[s]] + [f"{h[x][k]:,}" for x in ("logs", "traces") for k in ("rows", "rows_in_range")] for s, h in held])]
    return out


def add_options(p):
    """The options that mean the same for both engines."""
    p.add_argument("--log-rows", type=int, default=10_000_000)
    p.add_argument("--span-rows", type=int, default=10_000_000)
    p.add_argument("--days", type=float, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--corpus", dest="corpus_profile", default="standard", choices=["standard", "hard"], help="the kind of rows that ollybench generates")
    p.add_argument("--start-ts", type=int, default=0, help="start of the data in unix nanoseconds. 0 means that the data end at the last midnight UTC")
    p.add_argument("--states", default="cold,hot,load", help="the states to measure. A shorter list saves time, but compare.py wants all of them")
    p.add_argument("--cold-samples", type=int, default=10, help="samples of each query, cold. Each one has a restart of its own")
    p.add_argument("--runs", type=int, default=30, help="rounds of all queries, hot")
    p.add_argument("--warmup-rounds", type=int, default=5, help="rounds before the measured ones, hot and under load")
    p.add_argument("--load-rounds", type=int, default=30, help="rounds of all queries under load")
    p.add_argument("--load-interval", type=int, default=20, help="seconds from the start of one round under load to the next. An engine that is late starts at once")
    p.add_argument("--background-rates", default="half", help="rows per second of the background load, or `half` for half of the engine's own peak, "
                   "or both with a comma between them. Each one is a phase of its own")
    p.add_argument("--background-warmup", type=float, default=10, help="seconds of background load before the queries start")


def check_options(p, o):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", o.name):
        p.error("--name may hold letters, digits, dots, dashes and underscores")
    if min(o.log_rows, o.span_rows, o.cold_samples, o.runs) < 1 or min(o.load_rounds, o.warmup_rounds) < 1 or o.days * DAY < 1 or o.load_interval < 0:
        p.error("the numbers of rows, days, samples and rounds must be more than 0")
    if (o.start_ts + int(o.days * DAY) * 10**9) % (DAY * 10**9):
        p.error("the data must end at midnight UTC: --start-ts plus --days")
    o.states = o.states.split(",")
    if not set(o.states) <= {"cold", "hot", "load"}:
        p.error("--states may hold cold, hot and load")
    try:
        o.rates = parse_rates(o.background_rates)
    except ValueError:
        p.error("--background-rates must look like `115000`, `half` or `115000,half`")


def run_config(o):
    """The part of the configuration that must be equal in both engines.

    The data end at midnight UTC. So the background rows, which have the present time, are in another day than the
    queried rows, and never in the same ClickHouse partition.
    """
    span_seconds = int(o.days * DAY)
    return {"name": o.name, "seed": o.seed, "corpus_profile": o.corpus_profile, "log_rows": o.log_rows, "span_rows": o.span_rows, "days": o.days, "span_seconds": span_seconds,
            "start_ts": o.start_ts or (int(time.time()) // DAY * DAY - span_seconds) * 10**9,
            "cold_samples": o.cold_samples, "runs": o.runs, "warmup_rounds": o.warmup_rounds, "load_rounds": o.load_rounds, "load_interval": o.load_interval, "background_rates": o.background_rates,
            "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


def first_run(state):
    """The number of the first round of a state. No two states share parameters, so no state finds its answers in a cache.

    The rounds below 100 are the warm-up.
    """
    return {"hot": 100, "cold": 1_000_000, "under_load": 2_000_000, "under_load_half": 3_000_000}[state]
