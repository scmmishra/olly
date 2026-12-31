#!/usr/bin/env python3
"""Benchmarks ClickHouse on the corpus and the queries of bench/run.py. Writes results/<name>.json and <name>.md.

    benchmark/ch_run.py --tool build/ollybench --name ch-10m --log-rows 10000000 --span-rows 2000000

Steps: a sample through the OpenTelemetry Collector, direct insert of all spans and logs, wait for merges, measure
the disk, every query once after a restart with an empty page cache (cold, several rounds), every query many times
(hot), and the same while logs arrive at a fixed rate (under load). Those logs are later than the time range of the
queries, so every query reads the same rows in every step. It needs root, clickhouse-server under systemd, otelcol-contrib, and
clickhouse-config.xml in /etc/clickhouse-server/config.d. It drops the databases `otel`, `otel_collector` and `stage`.
"""

import argparse
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time

import chlib
from chlib import COLLECTOR_DB, DB, TABLES, Failed, say

DAY = 86_400
# As in bench/run.py: the data end this long before the load.
MARGIN_SECONDS = 600
# A form of a query that timed out this often in a phase is not run again in that phase.
MAX_TIMEOUTS = 3
# The background load repeats this many seconds of logs, moved in time, so that staging them stays short.
BACKGROUND_LOOP = 60


def quantile(ordered, q):
    """Nearest rank, as ollybench computes it."""
    return ordered[max(1, math.ceil(q * len(ordered))) - 1]


def latencies(ms):
    ordered = sorted(ms)
    return {f"p{p}_ms": round(quantile(ordered, p / 100), 3) for p in (50, 95, 99)} | {"max_ms": round(ordered[-1], 3)} if ordered else {}


class Background(threading.Thread):
    """Inserts staged log files at a fixed rate until it is stopped. Every pass moves the timestamps one loop on."""

    def __init__(self, files, file_rows, shift, rate, conns):
        super().__init__(daemon=True)
        self.files, self.file_rows, self.rate, self.conns = files, file_rows, rate, conns
        self.shift = shift
        self.statement = chlib.insert_statement(DB, "logs", shifted=True)
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.next = 0
        self.error = None

    def run(self):
        self.started = time.monotonic()
        threads = [threading.Thread(target=self.send, daemon=True) for _ in range(self.conns)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.seconds = time.monotonic() - self.started

    def send(self):
        try:
            while not self.stopped.is_set():
                with self.lock:
                    k = self.next
                    self.next += 1
                wait = self.started + k * self.file_rows / self.rate - time.monotonic()
                if wait > 0 and self.stopped.wait(wait):
                    return
                loop, i = divmod(k, len(self.files))
                client = chlib.Client(DB, {"param_shift": self.shift + loop * BACKGROUND_LOOP * 10**9})
                client.insert_file(self.statement, self.files[i])
                client.close()
        except Exception as e:  # noqa: BLE001 - reported by finish()
            self.error = e
            self.stopped.set()

    def finish(self):
        self.stopped.set()
        self.join(600)
        if self.error:
            raise Failed(f"the background load failed: {self.error}")
        return {"seconds": round(self.seconds, 3)}


class Benchmark:
    def __init__(self, opts):
        self.opts = opts
        os.makedirs(opts.results_dir, exist_ok=True)
        self.base = os.path.join(opts.results_dir, opts.name)
        self.results = {}
        self.problems = []
        # What the reader must know, but what is not a fault of the run.
        self.notes = []
        span_seconds = int(opts.days * DAY)
        start = opts.start_ts or (int(time.time()) - MARGIN_SECONDS - span_seconds) * 10**9
        self.corpus = chlib.Corpus(opts.tool, opts.seed, opts.log_rows, opts.span_rows, start, span_seconds)

    def save(self, step, value):
        self.results[step] = value
        with open(self.base + ".json.tmp", "w") as f:
            json.dump(self.results, f, indent=2)
            f.write("\n")
        os.replace(self.base + ".json.tmp", self.base + ".json")
        with open(self.base + ".md", "w") as f:
            f.write(summary(self.results))

    def problem(self, text):
        say("PROBLEM: " + text)
        self.problems.append(text)

    # ---- steps ----

    def configure(self):
        o, c = self.opts, self.corpus
        changed = chlib.rows("SELECT name, value FROM system.settings WHERE changed AND name != 'database'")
        server = chlib.rows("SELECT name, value FROM system.server_settings WHERE changed")
        collector = subprocess.run(["otelcol-contrib", "--version"], capture_output=True, text=True, check=True).stdout.strip()
        self.save("config", {
            "engine": "clickhouse", "name": o.name, "seed": o.seed, "log_rows": o.log_rows, "span_rows": o.span_rows, "days": o.days,
            "span_seconds": c.span_seconds, "start_ts": c.start_ts, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "machine": {"platform": platform.platform(), "cpus": os.cpu_count(), "description": o.machine},
            "clickhouse_version": chlib.value("SELECT version()"), "collector_version": collector,
            "changed_settings": dict(changed), "changed_server_settings": dict(server),
            "file_rows": o.file_rows, "insert_conns": o.conns,
        })

    def collector(self):
        """The ClickStack way: OTLP to the collector, then its exporter to ClickHouse."""
        found = {}
        chlib.create_tables(COLLECTOR_DB, self.base + ".collector.log")
        with chlib.Collector(COLLECTOR_DB, self.base + ".collector.log") as collector:
            for signal in ("traces", "logs"):
                n = max(1, int(self.corpus.size(signal) * self.opts.collector_fraction))
                say(f"{n:,} {signal} through the collector")
                table = f"{COLLECTOR_DB}.{TABLES[signal]}"
                with chlib.Sampler(chlib.server_pid()) as server, chlib.Sampler(collector.proc.pid) as own:
                    started = time.monotonic()
                    report = self.corpus.load("http://" + chlib.OTLP_ENDPOINT, signal, 0, n)
                    while (stored := chlib.value(f"SELECT count() FROM {table}")) < n:
                        if time.monotonic() - started > self.opts.step_timeout:
                            raise Failed(f"only {stored} of {n} {signal} rows came through the collector")
                        time.sleep(0.05)
                    seconds = time.monotonic() - started
                if stored != n:
                    self.problem(f"the collector stored {stored} rows for {n} {signal}")
                with chlib.Sampler(chlib.server_pid()) as settling:
                    settled = chlib.wait_for_merges(COLLECTOR_DB)
                server, own, settling = server.report(), own.report(), settling.report()
                cpu = server["server_cpu_seconds"] + own["server_cpu_seconds"] + settling["server_cpu_seconds"]
                found[signal] = {"rows": n, "seconds": round(seconds, 3), "rows_per_sec": round(n / seconds, 1), "client": report,
                                 "clickhouse": server, "collector": own, "settle_seconds": settled, "settle": settling,
                                 "cpu_us_per_row": round(cpu * 1e6 / n, 3)}
                say(f"  {n / seconds:,.0f} rows/s")
        chlib.sql(f"DROP DATABASE {COLLECTOR_DB} SYNC")
        self.save("collector", found)

    def load(self, signal):
        n = self.corpus.size(signal)
        say(f"staging {n:,} {signal} (not measured)")
        files = chlib.stage(self.corpus, signal, signal, self.opts.file_rows)
        size = sum(map(os.path.getsize, files))
        say(f"direct insert of {n:,} {signal} from {len(files)} files, {size / 1e6:,.0f} MB")
        with chlib.Sampler(chlib.server_pid()) as sampler:
            started = time.monotonic()
            ms = chlib.insert_files(DB, signal, files, self.opts.conns)
            seconds = time.monotonic() - started
        say(f"  {n / seconds:,.0f} rows/s. Waiting for merges")
        with chlib.Sampler(chlib.server_pid()) as settling:
            settled = chlib.wait_for_merges(DB)
        shutil.rmtree(os.path.dirname(files[0]))
        stored = chlib.value(f"SELECT count() FROM {DB}.{TABLES[signal]}")
        if stored != n:
            self.problem(f"{stored} of {n} {signal} rows are stored")
        usage, after = sampler.report(), settling.report()
        self.save("load_" + signal, {
            "client": {"signal": signal, "format": "native+lz4", "rows_acked": stored, "seconds": round(seconds, 3),
                       "rows_per_sec": round(n / seconds, 1), "wire_mb_per_sec": round(size / 1e6 / seconds, 1), "inserts": len(files), "ack": latencies(ms)},
            "server": usage, "settle_seconds": settled, "settle": after,
            "server_cpu_us_per_row": round((usage["server_cpu_seconds"] + after["server_cpu_seconds"]) * 1e6 / n, 3),
        })

    def stage_background(self):
        """Logs of another seed for the load under the queries. Staged before the restart, so that it does not disturb a measurement."""
        o = self.opts
        self.rate = o.background_rate or int(self.results["load_logs"]["client"]["rows_per_sec"] * o.background_fraction)
        n = max(1, round(self.rate * BACKGROUND_LOOP / o.background_file_rows)) * o.background_file_rows
        say(f"staging {n:,} logs for the background load at {self.rate:,} rows/s")
        c = self.corpus
        self.background = chlib.Corpus(c.tool, c.seed + 1, n, n, c.start_ts, BACKGROUND_LOOP)
        self.background_files = chlib.stage(self.background, "logs", "background", o.background_file_rows)

    def disk(self):
        """Bytes of the active parts, per table and per kind of column."""
        found = {}
        for table, rows, parts, size, compressed, marks, index in chlib.rows(
                "SELECT table, sum(rows), count(), sum(bytes_on_disk), sum(data_compressed_bytes), sum(marks_bytes), sum(secondary_indices_compressed_bytes)"
                f" FROM system.parts WHERE active AND database = '{DB}' GROUP BY table ORDER BY table"):
            found[table] = {"rows": int(rows), "parts": int(parts), "bytes": int(size), "column_bytes": int(compressed), "mark_bytes": int(marks),
                            "secondary_index_bytes": int(index)}
        return found

    def held(self):
        """The rows in the tables, and those in the time range of the queries, which must not change."""
        c = self.corpus
        where = f"Timestamp >= {chlib.time_bound(c.start_ts)} AND Timestamp < {chlib.time_bound(c.start_ts + c.span_seconds * 10**9)}"
        found = {}
        for signal, name in TABLES.items():
            in_range = chlib.value(f"SELECT count() FROM {DB}.{name} WHERE {where}")
            found[signal] = {"rows": chlib.value(f"SELECT count() FROM {DB}.{name}"), "rows_in_range": in_range}
            if in_range != c.size(signal):
                self.problem(f"the queried range holds {in_range:,} {signal} rows instead of {c.size(signal):,}")
        return found

    def restart(self):
        """Restarts the server with an empty page cache. Returns the times."""
        started = time.monotonic()
        chlib.systemctl("stop", "clickhouse-server")
        stop = round(time.monotonic() - started, 3)
        subprocess.run(["sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches"], check=True)
        started = time.monotonic()
        chlib.systemctl("start", "clickhouse-server")
        chlib.wait_ready()
        return {"stop": {"ok": True, "seconds": stop}, "seconds_until_ready": round(time.monotonic() - started, 3), "page_cache_dropped": True}

    def cold(self):
        """Several rounds. Each one restarts for every form, so that no form finds the pages another one has read."""
        tables = self.disk()
        rounds = []
        for k in range(self.opts.cold_rounds):
            say(f"every query once, cold, round {k + 1}")
            restarted = self.restart()
            if k == 0:
                self.save_disk(tables, restarted)
            found = self.queries(1, 0, lambda name: chlib.forms(name)[:1])
            self.restart()
            others = self.queries(1, 0, lambda name: chlib.forms(name)[-1:])
            found["client"]["queries"] += [q for q in others["client"]["queries"] if len(chlib.forms(q["name"])) > 1]
            rounds.append(found)
        self.save("cold", {**chlib.merge_cold(rounds), "rows_held": self.held()})

    def save_disk(self, tables, restarted):
        sizes = {"logs": (self.opts.log_rows, tables["otel_logs"]["bytes"]),
                 "traces": (self.opts.span_rows, tables["otel_traces"]["bytes"] + tables["otel_traces_trace_id_ts"]["bytes"])}
        total, count = sum(b for _, b in sizes.values()), sum(n for n, _ in sizes.values())
        self.save("restart", {
            **restarted, "disk_bytes": total, "rows": count,
            "disk_bytes_per_row": round(total / count, 2), "tables": tables,
            "signals": {s: {"rows": n, "segment_bytes": b, "segment_bytes_per_row": round(b / n, 2)} for s, (n, b) in sizes.items()},
        })

    def queries(self, runs, first_run, chosen_forms):
        """Runs every query `runs` times in each of its chosen forms."""
        by_name = {}
        for a in chlib.ask(self.corpus, runs, first_run):
            by_name.setdefault(a.name, []).append(a)
        found = []
        client = chlib.QueryClient()
        client.value("SELECT 1")
        started = time.monotonic()
        with chlib.Sampler(chlib.server_pid()) as sampler:
            for name, asked in by_name.items():
                found += [self.measure(client, asked, form) for form in chosen_forms(name)]
        client.close()
        return {"client": {"concurrency": 1, "seconds": round(time.monotonic() - started, 3), "queries": found}, "server": sampler.report()}

    def measure(self, client, asked, form):
        """All runs of one query in one form. A timeout is an error, and its latency is the time until the query was stopped."""
        one = {"suite": asked[0].suite, "name": asked[0].name, "form": form, "runs": 0, "errors": 0, "timeouts": 0, "skipped": 0}
        what = one["name"] + (f" ({form})" if form else "")
        ms, results = [], []
        for a in asked:
            if one["timeouts"] == MAX_TIMEOUTS:
                one["skipped"] = len(asked) - one["runs"]
                self.notes.append(f"{what}: {one['skipped']} runs left out after {MAX_TIMEOUTS} timeouts")
                break
            body = chlib.to_sql(a, form).encode()
            one["runs"] += 1
            sent = time.perf_counter()
            try:
                reply = client.ask(body)
            except chlib.TimedOut:
                # Without the time that the cancellation took.
                ms.append(chlib.QUERY_SECONDS * 1e3)
                one["errors"] += 1
                one["timeouts"] += 1
                say(f"{what}, run {a.run}: stopped at the limit of {chlib.QUERY_SECONDS} s")
            except Failed as e:
                one["errors"] += 1
                self.problem(f"{what}, run {a.run}: {e}")
            else:
                ms.append((time.perf_counter() - sent) * 1e3)
                results.append(reply.count(b"\n"))
        one["mean_results"] = round(sum(results) / len(results), 3) if results else 0
        # Every one of these queries has an answer in this corpus, except the rare text in a small one.
        one["empty_results"] = results.count(0)
        return {**one, "ms": [round(x, 3) for x in ms], **latencies(ms)}

    def hot(self):
        o = self.opts
        say(f"every query {o.runs} times, hot")
        # One round to warm up, with the parameters of the cold run.
        self.queries(1, 0, chlib.forms)
        self.save("hot", {**self.queries(o.runs, 1, chlib.forms), "rows_held": self.held()})

    def under_load(self):
        o = self.opts
        say(f"background load at {self.rate:,} rows/s")
        # The staged rows move to the present, which is after the queried range.
        shift = chlib.background_start(self.results["config"]) * 10**9 - self.background.start_ts
        background = Background(self.background_files, o.background_file_rows, shift, self.rate, o.conns)
        background.start()
        try:
            time.sleep(o.background_warmup)
            say(f"every query {o.load_runs} times, under load")
            found = self.queries(o.load_runs, 1 + o.runs, chlib.forms)
        finally:
            report = background.finish()
        found["background"], found["background_target_rows_per_sec"] = report, self.rate
        chlib.wait_for_merges(DB)
        found["rows_held"] = self.held()
        # A staged file holds one time slice, so only about `background_file_rows` rows.
        report["rows_acked"] = found["rows_held"]["logs"]["rows"] - o.log_rows
        report["rows_per_sec"] = round(report["rows_acked"] / report["seconds"], 1)
        if report["rows_per_sec"] < 0.9 * self.rate:
            self.problem(f"the background load reached only {report['rows_per_sec']:,.0f} of {self.rate:,} rows/s")
        self.save("under_load", found)

    def clean(self):
        for database in (DB, COLLECTOR_DB, "stage"):
            chlib.sql(f"DROP DATABASE IF EXISTS {database} SYNC")
        shutil.rmtree(os.path.join(chlib.USER_FILES, chlib.STAGE_DIR), ignore_errors=True)

    def run(self):
        o = self.opts
        self.clean()
        self.configure()
        try:
            if o.collector_fraction > 0:
                self.collector()
            chlib.create_tables(DB, self.base + ".collector.log")
            with open(self.base + ".schema.sql", "w") as f:
                f.write(chlib.schema_of(DB))
            self.load("traces")
            self.load("logs")
            if not o.skip_under_load:
                self.stage_background()
            self.cold()
            self.hot()
            if not o.skip_under_load:
                self.under_load()
            if not o.keep_data:
                self.clean()
        except Exception as e:
            self.problems.append(f"the run stopped early: {e}")
            raise
        finally:
            self.save("notes", self.notes)
            self.save("problems", self.problems)


# ---- the summary ----

def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]) + "\n"


def mb(n):
    return f"{n / 1e6:,.0f}"


def shown_settings(settings):
    """The server settings that can change speed or memory. The JSON holds all of them."""
    hidden = re.compile(r"path|openSSL|port|default_database|config-file|logger\.(log|errorlog|size|count)|distributed_ddl")
    return ", ".join(f"{k}={v}" for k, v in settings.items() if not hidden.search(k)) or "none"


def summary(r):
    c = r["config"]
    out = [f"# ClickHouse benchmark {c['name']}\n",
           f"{c['log_rows']:,} log lines and {c['span_rows']:,} spans over {c['days']} days, seed {c['seed']}. Started {c['started']}.\n",
           f"- Machine: {c['machine']['description'] or c['machine']['platform']}, {c['machine']['cpus']} CPUs.",
           f"- ClickHouse {c['clickhouse_version']}, {c['collector_version']}.",
           "- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.",
           f"- Query settings that differ from the default: {c['changed_settings'] or 'none'}.",
           f"- Server settings that the package's config.xml or this benchmark set: {shown_settings(c['changed_server_settings'])}.",
           "- `clickhouse-config.xml` lowers the log level and turns off trace_log, text_log and processors_profile_log. The query cache is off, which is the default.\n"]
    if r.get("problems"):
        out += ["## Problems\n"] + [f"- {p}" for p in r["problems"]] + [""]
    if r.get("notes"):
        out += ["## Notes\n"] + [f"- {n}" for n in r["notes"]] + [""]
    loads = [(s, r["load_" + s]) for s in ("traces", "logs") if "load_" + s in r]
    if loads:
        out += ["## Ingest, direct insert\n",
                table(["signal", "rows/s", "wire MB/s", "insert p50 ms", "insert p99 ms", "server CPU s", "server CPU us/row", "server cores", "settle s"],
                      [[s, f"{x['client']['rows_per_sec']:,.0f}", f"{x['client']['wire_mb_per_sec']:,.0f}", x["client"]["ack"]["p50_ms"], x["client"]["ack"]["p99_ms"],
                        x["server"]["server_cpu_seconds"], x["server_cpu_us_per_row"], x["server"]["server_mean_cores"], x["settle_seconds"]] for s, x in loads]),
                f"Native format with LZ4 over HTTP, {c['file_rows']:,} rows per insert, {c['insert_conns']} connections. The files were made before. "
                "CPU us/row includes the merges after the load. The other CPU columns do not.\n"]
    if "collector" in r:
        out += ["## Ingest, OTLP through the collector\n",
                table(["signal", "rows", "rows/s", "CPU us/row", "collector CPU s", "ClickHouse CPU s", "CPU s of merges after", "collector peak RSS MB", "ClickHouse peak RSS MB"],
                      [[s, f"{x['rows']:,}", f"{x['rows_per_sec']:,.0f}", x["cpu_us_per_row"], x["collector"]["server_cpu_seconds"], x["clickhouse"]["server_cpu_seconds"],
                        x["settle"]["server_cpu_seconds"], mb(x["collector"]["peak_rss_bytes"]), mb(x["clickhouse"]["peak_rss_bytes"])] for s, x in r["collector"].items()]),
                "From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.\n"]
    if "restart" in r:
        d = r["restart"]
        out += ["## Disk and restart\n", f"- {mb(d['disk_bytes'])} MB in active parts, {d['disk_bytes_per_row']} bytes per row."]
        out += [f"- {s}: {mb(x['segment_bytes'])} MB, {x['segment_bytes_per_row']} bytes per row." for s, x in d["signals"].items()]
        out += [f"- Ready {d['seconds_until_ready']} s after the start. The stop took {d['stop']['seconds']} s.", "- The page cache was dropped before the cold run.\n",
                table(["table", "rows", "parts", "MB", "bytes per row", "columns MB", "secondary indexes MB"],
                      [[t, f"{x['rows']:,}", x["parts"], mb(x["bytes"]), round(x["bytes"] / max(x["rows"], 1), 2), mb(x["column_bytes"]), mb(x["secondary_index_bytes"])]
                       for t, x in d["tables"].items()])]
    phases = [(p, r[p]["server"]) for p in ("load_traces", "load_logs", "cold", "hot", "under_load") if p in r]
    if phases:
        out += ["## Server during each phase\n",
                table(["phase", "peak RSS MB", "mean RSS MB", "CPU seconds", "machine load, start and end"],
                      [[p, mb(u["peak_rss_bytes"]), mb(u["mean_rss_bytes"]), u["server_cpu_seconds"], " and ".join(map(str, u["machine_load_start_end"]))] for p, u in phases])]
    steps = [{(q["name"], q["form"]): q for q in r.get(p, {}).get("client", {}).get("queries", [])} for p in ("cold", "hot", "under_load")]
    if any(steps):
        counts = [max((q["runs"] for q in d.values()), default=0) for d in steps]
        body = []
        for name, form in sorted(dict.fromkeys(k for d in steps for k in d), key=lambda k: list(dict.fromkeys(n for d in steps for n, _ in d)).index(k[0])):
            ones = [d.get((name, form), {}) for d in steps]
            first = (ones[0].get("rounds_ms") or [None])[0]
            ms = [f"{first:,.1f}" if first is not None else "-"]
            ms += [f"{q[k]:,.1f}" if k in q else "-" for q, keys in zip(ones, (["p50_ms"], ["p50_ms", "p95_ms", "p99_ms"], ["p50_ms", "p95_ms", "p99_ms"])) for k in keys]
            shown = next(q for q in (ones[1], ones[0], ones[2]) if q)
            body.append([name + (f", {form}" if form else "")] + ms + [f"{shown['mean_results']:,.0f}"]
                        + [sum(q.get(k, 0) for q in ones) for k in ("errors", "timeouts", "empty_results")])
        out += ["## Query latency in ms\n", f"Runs per query: {counts[0]} cold, each after its own restart, {counts[1]} hot, {counts[2]} under load. "
                f"With fewer than 100 runs, p99 is the slowest run. A query is stopped after {chlib.QUERY_SECONDS} s and counts with that time.\n",
                table(["query", "cold, first round", "cold median", "hot p50", "hot p95", "hot p99", "load p50", "load p95", "load p99", "mean results", "errors", "timeouts", "empty"], body)]
    if "under_load" in r:
        u = r["under_load"]
        out.append(f"Background load: {u['background']['rows_per_sec']:,.0f} rows/s reached, {u['background_target_rows_per_sec']:,} wanted. "
                   f"It added {u['background']['rows_acked']:,} log lines by the end of the phase. They are later than the range of the queries.\n")
    held = [(p, r[p]["rows_held"]) for p in ("cold", "hot", "under_load") if p in r]
    if held:
        out += ["## Rows held at the end of each phase\n",
                table(["phase", "logs", "logs in the queried range", "spans", "spans in the queried range"],
                      [[p] + [f"{h[x][k]:,}" for x in ("logs", "traces") for k in ("rows", "rows_in_range")] for p, h in held])]
    return "\n".join(out)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tool", required=True, help="path of the ollybench binary")
    p.add_argument("--name", required=True, help="name of the results files")
    p.add_argument("--results-dir", default=os.path.join(chlib.HERE, "results"))
    p.add_argument("--machine", default="", help="description of the machine for the report")
    p.add_argument("--log-rows", type=int, default=10_000_000)
    p.add_argument("--span-rows", type=int, default=2_000_000)
    p.add_argument("--days", type=float, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--start-ts", type=int, default=0, help="start of the data in unix nanoseconds. Take config.start_ts of an Olly run to get the same rows. 0 means it ends now")
    p.add_argument("--file-rows", type=int, default=500_000, help="rows per direct insert")
    p.add_argument("--conns", type=int, default=4, help="inserts at the same time")
    p.add_argument("--collector-fraction", type=float, default=0.05, help="part of the rows to send through the collector. 0 leaves it out")
    p.add_argument("--runs", type=int, default=30, help="runs of each query, hot")
    p.add_argument("--cold-rounds", type=int, default=3, help="cold rounds. Each one runs every query once in each form, after a restart")
    p.add_argument("--load-runs", type=int, default=10, help="runs of each query under load")
    p.add_argument("--background-fraction", type=float, default=0.5, help="background load, as a part of the measured log insert rate")
    p.add_argument("--background-rate", type=int, default=0, help="background load in rows per second. 0 means --background-fraction")
    p.add_argument("--background-file-rows", type=int, default=100_000, help="rows per insert of the background load")
    p.add_argument("--background-warmup", type=float, default=10)
    p.add_argument("--skip-under-load", action="store_true")
    p.add_argument("--keep-data", action="store_true", help="do not drop the tables at the end")
    p.add_argument("--step-timeout", type=float, default=4 * 3600)
    o = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", o.name):
        p.error("--name may hold letters, digits, dots, dashes and underscores")
    if min(o.log_rows, o.span_rows, o.file_rows, o.background_file_rows, o.cold_rounds) < 1 or o.days <= 0 or o.background_rate < 0:
        p.error("the numbers of rows, days and cold rounds must be more than 0")
    o.tool = os.path.abspath(o.tool)
    return o


def main():
    bench = Benchmark(parse_args())
    try:
        bench.run()
    except (Failed, OSError, subprocess.SubprocessError) as e:
        print(f"ch_run.py: {e}", file=sys.stderr)
        return 1
    say(f"results in {bench.base}.json and .md")
    return 1 if bench.problems else 0


if __name__ == "__main__":
    sys.exit(main())
