#!/usr/bin/env python3
"""Benchmarks ClickHouse on the corpus and the queries of bench/run.py. Writes results/<name>.json, .md and .schema.sql.

    benchmark/ch_run.py --profile stock --tool build/ollybench --name ch-10m --log-rows 10000000 --span-rows 10000000

Profiles: `stock` is the schema that the OpenTelemetry Collector's exporter creates. `tuned` is tuned-schema.sql.

Steps: OTLP through the collector (stock only), direct insert of all spans and logs, wait for merges, measure the disk,
and then the queries in the states of bench/run.py, by the rules in bench/measure.py.

It needs root, clickhouse-server under systemd, otelcol-contrib, and clickhouse-config.xml in
/etc/clickhouse-server/config.d. It drops the databases `otel`, `otel_collector` and `stage`.
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import threading
import time

import ch_queries
import chlib
import measure
from chlib import COLLECTOR_DB, DB, TABLES
from measure import Failed, Sampler, mb, say, table

DATA_DIR = "/var/lib/clickhouse"
# A query that timed out this often in a state is not run again in that state.
MAX_TIMEOUTS = 3
# The background load repeats this many seconds of logs, moved in time, so that staging them stays short.
BACKGROUND_LOOP = 60
# The rounds of a phase under load are prepared before it starts. This is more than the fastest profile reaches on a small corpus.
ROUNDS_PER_SECOND = 5
# The collector gets a stream that is long enough for this rate.
COLLECTOR_MAX_ROWS_PER_SECOND = 1_000_000


class Background(threading.Thread):
    """Inserts staged log files at a fixed rate until it is stopped. Every pass moves the timestamps one loop on."""

    def __init__(self, statement, files, file_rows, shift, rate, conns):
        super().__init__(daemon=True)
        self.statement, self.files, self.file_rows, self.shift, self.rate, self.conns = statement, files, file_rows, shift, rate, conns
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
        return round(self.seconds, 3)


class Benchmark:
    def __init__(self, opts):
        self.opts = opts
        os.makedirs(opts.results_dir, exist_ok=True)
        self.base = os.path.join(opts.results_dir, opts.name)
        self.results = {}
        self.problems = []
        # What the reader must know, but what is not a fault of the run.
        self.notes = []
        self.config = measure.run_config(opts)
        c = self.config
        self.corpus = chlib.Corpus(opts.tool, c["seed"], c["log_rows"], c["span_rows"], c["start_ts"], c["span_seconds"], c["corpus_profile"])
        self.sql = ch_queries.Writer(opts.profile)

    def save(self, step, value):
        self.results[step] = value
        measure.dump(self.results, self.base + ".json")
        with open(self.base + ".md", "w") as f:
            f.write(summary(self.results))

    def problem(self, text):
        say("PROBLEM: " + text)
        self.problems.append(text)

    # ---- steps ----

    def configure(self):
        o = self.opts
        collector = subprocess.run(["otelcol-contrib", "--version"], capture_output=True, text=True, check=True).stdout.strip()
        self.save("config", {
            "engine": "clickhouse", "profile": o.profile, **self.config,
            "machine": {"platform": platform.platform(), "cpus": os.cpu_count(), "description": o.machine},
            "clickhouse_version": chlib.value("SELECT version()"), "collector_version": collector, "commit": o.commit,
            "changed_settings": dict(chlib.rows("SELECT name, value FROM system.settings WHERE changed AND name != 'database'")),
            "changed_server_settings": dict(chlib.rows("SELECT name, value FROM system.server_settings WHERE changed")),
            "file_rows": o.file_rows, "insert_conns": o.conns, "fsync": o.fsync,
        })

    def collector(self):
        """The ClickStack way: OTLP to the collector, then its exporter to ClickHouse."""
        o, c, found = self.opts, self.corpus, {}
        log = self.base + ".collector.log"
        chlib.create_tables(COLLECTOR_DB, "stock", log)
        with chlib.Collector(COLLECTOR_DB, log) as collector:
            for signal in ("traces", "logs"):
                # A stream of the same kind of rows, long enough for the time.
                least = int(c.size(signal) * o.collector_fraction)
                longest = max(least, int(o.collector_seconds * COLLECTOR_MAX_ROWS_PER_SECOND))
                stream = chlib.Corpus(c.tool, c.seed, longest, longest, c.start_ts, c.span_seconds, c.kind)
                say(f"{signal} through the collector for {o.collector_seconds:.0f} s")
                with Sampler(chlib.server_pid()) as server, Sampler(collector.proc.pid) as own:
                    started = time.monotonic()
                    report = stream.load("http://" + chlib.OTLP_ENDPOINT, signal, 0, longest, "--max-seconds", int(o.collector_seconds))
                    n = report["rows_acked"]
                    if n < least:
                        n += stream.load("http://" + chlib.OTLP_ENDPOINT, signal, n, least - n)["rows_acked"]
                    while (stored := chlib.value(f"SELECT count() FROM {COLLECTOR_DB}.{TABLES[signal]}")) < n:
                        if time.monotonic() - started > o.step_timeout:
                            raise Failed(f"only {stored} of {n} {signal} rows came through the collector")
                        time.sleep(0.05)
                    seconds = time.monotonic() - started
                if stored != n:
                    self.problem(f"the collector stored {stored} rows for {n} {signal}")
                server, own = server.report(), own.report()
                with Sampler(chlib.server_pid()) as settling:
                    settled = chlib.wait_for_merges(COLLECTOR_DB)
                settling = settling.report()
                cpu = server["server_cpu_seconds"] + own["server_cpu_seconds"] + settling["server_cpu_seconds"]
                found[signal] = {"rows": n, "seconds": round(seconds, 3), "rows_per_sec": round(n / seconds, 1), "client": report,
                                 "clickhouse": server, "collector": own, "settle_seconds": settled, "settle": settling, "cpu_us_per_row": round(cpu * 1e6 / n, 3)}
                say(f"  {n:,} rows, {n / seconds:,.0f} rows/s")
        chlib.sql(f"DROP DATABASE {COLLECTOR_DB} SYNC")
        self.save("collector", found)

    def create(self):
        chlib.create_tables(DB, self.opts.profile, self.base + ".collector.log")
        if self.opts.fsync:
            for name in chlib.rows(f"SELECT name FROM system.tables WHERE database = '{DB}' AND engine LIKE '%MergeTree'"):
                chlib.sql(f"ALTER TABLE {DB}.{name[0]} MODIFY SETTING fsync_after_insert = 1, fsync_part_directory = 1")
        with open(self.base + ".schema.sql", "w") as f:
            f.write(chlib.schema_of(DB))

    def load(self, signal):
        o = self.opts
        n = self.corpus.size(signal)
        say(f"staging {n:,} {signal} (not measured)")
        files = chlib.stage(self.corpus, signal, signal, o.file_rows, o.profile)
        size = sum(map(os.path.getsize, files))
        say(f"direct insert of {n:,} {signal} from {len(files)} files, {mb(size)} MB")
        with Sampler(chlib.server_pid()) as sampler:
            started = time.monotonic()
            ms = chlib.insert_files(DB, signal, o.profile, files, o.conns)
            seconds = time.monotonic() - started
        say(f"  {n / seconds:,.0f} rows/s. Waiting for merges")
        with Sampler(chlib.server_pid()) as settling:
            settled = chlib.wait_for_merges(DB)
        shutil.rmtree(os.path.dirname(files[0]))
        stored = chlib.value(f"SELECT count() FROM {DB}.{TABLES[signal]}")
        if stored != n:
            self.problem(f"{stored} of {n} {signal} rows are stored")
        usage, after = sampler.report(), settling.report()
        self.save("load_" + signal, {
            "client": {"signal": signal, "format": "native+lz4", "rows_acked": stored, "seconds": round(seconds, 3),
                       "rows_per_sec": round(n / seconds, 1), "wire_mb_per_sec": round(size / 1e6 / seconds, 1), "inserts": len(files), "ack": measure.latencies(ms)},
            "server": usage, "settle_seconds": settled, "settle": after,
            "server_cpu_us_per_row": round((usage["server_cpu_seconds"] + after["server_cpu_seconds"]) * 1e6 / n, 3),
        })

    def stage_background(self):
        """Logs of another seed for each phase under load. Staged before the restarts, so that it does not disturb a measurement."""
        o, c = self.opts, self.corpus
        self.background = {}
        for state, rate in o.rates.items():
            rate = rate or int(self.results["load_logs"]["client"]["rows_per_sec"] / 2)
            n = max(1, round(rate * BACKGROUND_LOOP / o.background_file_rows)) * o.background_file_rows
            say(f"staging {n:,} logs for the background load at {rate:,} rows/s")
            stream = chlib.Corpus(c.tool, c.seed + 1, n, n, c.start_ts, BACKGROUND_LOOP, c.kind)
            self.background[state] = rate, chlib.stage(stream, "logs", state, o.background_file_rows, o.profile)

    def tables(self):
        """Bytes of the active parts, per table, and of each secondary index and projection."""
        found = {}
        for name, rows, parts, size, compressed, marks, index in chlib.rows(
                "SELECT table, sum(rows), count(), sum(bytes_on_disk), sum(data_compressed_bytes), sum(marks_bytes), sum(secondary_indices_compressed_bytes)"
                f" FROM system.parts WHERE active AND database = '{DB}' GROUP BY table ORDER BY table"):
            found[name] = {"rows": int(rows), "parts": int(parts), "bytes": int(size), "column_bytes": int(compressed), "mark_bytes": int(marks),
                           "secondary_index_bytes": int(index), "indexes": {}, "projections": {}}
        for name, index, size in chlib.rows(f"SELECT table, name, data_compressed_bytes FROM system.data_skipping_indices WHERE database = '{DB}'"):
            if name in found:
                found[name]["indexes"][index] = int(size)
        for name, projection, size in chlib.rows(
                f"SELECT table, name, sum(bytes_on_disk) FROM system.projection_parts WHERE active AND database = '{DB}' GROUP BY table, name"):
            found[name]["projections"][projection] = int(size)
        return found

    def restart(self):
        """Restarts the server with an empty page cache. Returns the seconds until it is ready."""
        chlib.systemctl("stop", "clickhouse-server")
        subprocess.run(["sh", "-c", "sync; echo 3 > /proc/sys/vm/drop_caches"], check=True)
        # systemd refuses a service that starts too often, and here that is on purpose.
        chlib.systemctl("reset-failed", "clickhouse-server")
        started = time.monotonic()
        chlib.systemctl("start", "clickhouse-server")
        chlib.wait_ready()
        # The server answers before it has loaded its tables. Olly is ready only after it has read its own segments.
        chlib.value(f"SELECT sum(total_rows) FROM system.tables WHERE database = '{DB}'")
        return round(time.monotonic() - started, 3)

    def measure_disk(self):
        o, tables = self.opts, self.tables()
        ready = self.restart()
        folder = measure.disk_bytes(DATA_DIR, "--exclude=user_files")
        sizes = {"logs": (o.log_rows, ["otel_logs"]), "traces": (o.span_rows, ["otel_traces", "otel_traces_trace_id_ts"])}
        signals = {}
        for signal, (n, names) in sizes.items():
            size = sum(tables[t]["bytes"] for t in names if t in tables)
            signals[signal] = {"rows": n, "segment_bytes": size, "segment_bytes_per_row": round(size / n, 2)}
        total, count = sum(s["segment_bytes"] for s in signals.values()), o.log_rows + o.span_rows
        self.save("restart", {"seconds_until_ready": ready, "page_cache_dropped": True, "disk_bytes": total, "rows": count, "disk_bytes_per_row": round(total / count, 2),
                              "data_folder_bytes": folder, "tables": tables, "signals": signals})

    def held(self):
        """The rows in the tables, and those in the time range of the queries, which must not change."""
        c = self.corpus
        where = f"Timestamp >= {ch_queries.time_bound(c.start_ts)} AND Timestamp < {ch_queries.time_bound(c.start_ts + c.span_seconds * 10**9)}"
        found = {}
        for signal, name in TABLES.items():
            in_range = chlib.value(f"SELECT count() FROM {DB}.{name} WHERE {where}")
            found[signal] = {"rows": chlib.value(f"SELECT count() FROM {DB}.{name}"), "rows_in_range": in_range}
            if in_range != c.size(signal):
                self.problem(f"the queried range holds {in_range:,} {signal} rows instead of {c.size(signal):,}")
        return found

    def queries(self, rounds, seconds=None):
        """Runs rounds of queries, until the time is up when there is a limit."""
        found, skipped = {}, {}
        client = chlib.QueryClient()
        client.value("SELECT 1")
        with Sampler(chlib.server_pid()) as sampler:
            started = time.monotonic()
            for asked in (a for one_round in rounds for a in one_round):
                if seconds and time.monotonic() - started >= seconds:
                    break
                q = found.setdefault(asked.name, {"suite": asked.suite, "name": asked.name, "samples": []})
                if sum(s[3] == "timeout" for s in q["samples"]) >= MAX_TIMEOUTS:
                    skipped[asked.name] = skipped.get(asked.name, 0) + 1
                    continue
                q["samples"].append(self.measure(client, asked))
            else:
                if seconds:
                    self.problem(f"the prepared rounds ran out after {time.monotonic() - started:.0f} of {seconds:.0f} s")
        client.close()
        for name, n in skipped.items():
            self.notes.append(f"{name}: {n} runs left out after {MAX_TIMEOUTS} timeouts")
        return {"client": {"concurrency": 1, "seconds": round(time.monotonic() - started, 3), "queries": [measure.summarize(q, skipped.get(q["name"], 0)) for q in found.values()]},
                "server": sampler.report()}

    def measure(self, client, asked):
        """One sample: run number, ms, results, state."""
        body = self.sql.write(asked).encode()
        sent = time.perf_counter()
        try:
            reply = client.ask(body)
        except chlib.TimedOut:
            say(f"{asked.name}, run {asked.run}: stopped at the limit of {measure.QUERY_SECONDS} s")
            # Without the time that the cancellation took.
            return [asked.run, measure.QUERY_SECONDS * 1e3, 0, "timeout"]
        except Failed as e:
            self.problem(f"{asked.name}, run {asked.run}: {e}")
            return [asked.run, 0, 0, "error"]
        return [asked.run, round((time.perf_counter() - sent) * 1e3, 3), reply.count(b"\n"), "ok"]

    def cold(self):
        o = self.opts
        say(f"every query {o.cold_samples} times, each after a restart with an empty page cache")
        found = []
        for one_round in ch_queries.ask(self.corpus, o.cold_samples, measure.first_run(o, "cold")):
            for asked in one_round:
                self.restart()
                found.append(self.queries([[asked]]))
        self.save("cold", {**measure.join_cold(found), "rows_held": self.held()})

    def hot(self):
        o = self.opts
        say(f"{o.runs} rounds of all queries, hot")
        self.queries(ch_queries.ask(self.corpus, 1, 0))
        self.save("hot", {**self.queries(ch_queries.ask(self.corpus, o.runs, measure.first_run(o, "hot"))), "rows_held": self.held()})

    def under_load(self, state):
        o = self.opts
        rate, files = self.background[state]
        rounds = ch_queries.ask(self.corpus, int(o.load_seconds * ROUNDS_PER_SECOND), measure.first_run(o, state))
        before = chlib.value(f"SELECT count() FROM {DB}.otel_logs")
        say(f"queries for {o.load_seconds:.0f} s with {rate:,} logs/s in the background")
        # The staged rows move to the present, which is after the queried range.
        shift = measure.background_start(self.config) * 10**9 - self.corpus.start_ts
        background = Background(chlib.insert_statement(DB, "logs", o.profile, shifted=True), files, o.background_file_rows, shift, rate, o.conns)
        background.start()
        try:
            time.sleep(o.background_warmup)
            found = self.queries(rounds, o.load_seconds)
        finally:
            seconds = background.finish()
        chlib.wait_for_merges(DB)
        found["rows_held"] = self.held()
        added = found["rows_held"]["logs"]["rows"] - before
        found["background"] = {"rows_acked": added, "seconds": seconds, "rows_per_sec": round(added / seconds, 1)}
        found["background_target_rows_per_sec"] = rate
        measure.check_rate(found, rate, self.problem)
        self.save(state, found)

    def clean(self):
        for database in (DB, COLLECTOR_DB, "stage"):
            chlib.sql(f"DROP DATABASE IF EXISTS {database} SYNC")
        shutil.rmtree(os.path.join(chlib.USER_FILES, chlib.STAGE_DIR), ignore_errors=True)

    def run(self):
        o = self.opts
        self.clean()
        self.configure()
        try:
            if o.profile == "stock" and o.collector_seconds > 0:
                self.collector()
            self.create()
            self.load("traces")
            self.load("logs")
            if "load" in o.states:
                self.stage_background()
            self.measure_disk()
            if "cold" in o.states:
                self.cold()
            if "hot" in o.states:
                self.hot()
            if "load" in o.states:
                for state in o.rates:
                    self.under_load(state)
            if not o.keep_data:
                self.clean()
        except Exception as e:
            self.problems.append(f"the run stopped early: {e}")
            raise
        finally:
            self.save("notes", self.notes)
            self.save("problems", self.problems)


# ---- the summary ----

def shown_settings(settings):
    """The server settings that can change speed or memory. The JSON holds all of them."""
    hidden = ("path", "openSSL", "port", "default_database", "config-file", "logger.log", "logger.errorlog", "logger.size", "logger.count", "distributed_ddl")
    return ", ".join(f"{k}={v}" for k, v in settings.items() if not any(h in k for h in hidden)) or "none"


def summary(r):
    c = r["config"]
    out = [f"# ClickHouse benchmark {c['name']}, profile {c['profile']}\n",
           f"{c['log_rows']:,} log lines and {c['span_rows']:,} spans over {c['days']} days, seed {c['seed']}, corpus `{c['corpus_profile']}`. Started {c['started']}.\n",
           f"- Machine: {c['machine']['description'] or c['machine']['platform']}, {c['machine']['cpus']} CPUs.",
           f"- ClickHouse {c['clickhouse_version']}, {c['collector_version']}.",
           "- Schema: " + ("created by the ClickHouse exporter of the collector, with its indexes." if c["profile"] == "stock" else "`tuned-schema.sql`.") + " See the `.schema.sql` file.",
           f"- Query settings that differ from the default: {c['changed_settings'] or 'none'}, and a time limit of {measure.QUERY_SECONDS} s.",
           f"- Server settings that the package or this benchmark set: {shown_settings(c['changed_server_settings'])}.",
           "- Durability: " + ("inserts are synced to disk (`fsync_after_insert`, `fsync_part_directory`).\n" if c["fsync"] else
                               "ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.\n")]
    out += measure.list_section("Problems", r.get("problems")) + measure.list_section("Notes", r.get("notes"))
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
                table(["signal", "rows", "seconds", "rows/s", "CPU us/row", "collector CPU s", "ClickHouse CPU s", "CPU s of merges after", "collector highest RSS MB", "ClickHouse highest RSS MB"],
                      [[s, f"{x['rows']:,}", round(x["seconds"]), f"{x['rows_per_sec']:,.0f}", x["cpu_us_per_row"], x["collector"]["server_cpu_seconds"], x["clickhouse"]["server_cpu_seconds"],
                        x["settle"]["server_cpu_seconds"], mb(x["collector"]["high_water_bytes"]), mb(x["clickhouse"]["high_water_bytes"])] for s, x in r["collector"].items()]),
                "From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.\n"]
    if "restart" in r:
        d = r["restart"]
        out += ["## Disk\n", f"- {mb(d['disk_bytes'])} MB in active parts, {d['disk_bytes_per_row']} bytes per row."]
        out += [f"- {s}: {mb(x['segment_bytes'])} MB, {x['segment_bytes_per_row']} bytes per row." for s, x in d["signals"].items()]
        out += [f"- {mb(d['data_folder_bytes'])} MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.",
                f"- Ready {d['seconds_until_ready']} s after the start.\n",
                table(["table", "rows", "parts", "MB", "bytes per row", "columns MB", "secondary indexes MB", "projections MB"],
                      [[t, f"{x['rows']:,}", x["parts"], mb(x["bytes"]), round(x["bytes"] / max(x["rows"], 1), 2), mb(x["column_bytes"]), mb(x["secondary_index_bytes"]), mb(sum(x["projections"].values()))]
                       for t, x in d["tables"].items()])]
    return "\n".join(out + measure.phase_section(r) + measure.query_sections(r))


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--profile", default="stock", choices=chlib.PROFILES)
    p.add_argument("--tool", required=True, help="path of the ollybench binary")
    p.add_argument("--name", required=True, help="name of the results files")
    p.add_argument("--results-dir", default=os.path.join(chlib.HERE, "results"))
    p.add_argument("--machine", default="", help="description of the machine for the report")
    p.add_argument("--commit", default="", help="commit of ollybench for the report")
    measure.add_options(p)
    p.add_argument("--file-rows", type=int, default=500_000, help="rows per direct insert")
    p.add_argument("--conns", type=int, default=4, help="inserts at the same time")
    p.add_argument("--fsync", action="store_true", help="sync every insert to disk, as Olly does. Not the default of ClickHouse")
    p.add_argument("--collector-seconds", type=float, default=120, help="time to send each signal through the collector. 0 leaves the collector out")
    p.add_argument("--collector-fraction", type=float, default=0.05, help="send at least this part of the rows through the collector")
    p.add_argument("--background-file-rows", type=int, default=100_000, help="rows per insert of the background load")
    p.add_argument("--keep-data", action="store_true", help="do not drop the tables at the end")
    p.add_argument("--step-timeout", type=float, default=4 * 3600)
    o = p.parse_args()
    measure.check_options(p, o)
    if min(o.file_rows, o.conns, o.background_file_rows) < 1:
        p.error("--file-rows, --conns and --background-file-rows must be at least 1")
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
