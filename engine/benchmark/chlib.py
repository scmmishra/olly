"""Shared parts of the ClickHouse benchmark: HTTP, SQL, staging of the corpus, process control."""

import glob
import http.client
import http.server
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
CH_HOST, CH_PORT = "127.0.0.1", 8123
OTLP_ENDPOINT = "127.0.0.1:4318"
DB = "otel"
COLLECTOR_DB = "otel_collector"
TABLES = {"logs": "otel_logs", "traces": "otel_traces"}
USER_FILES = "/var/lib/clickhouse/user_files"
STAGE_DIR = "olly_bench"
# Rows staged at once. It bounds the disk space the staging table needs.
STAGE_SEGMENT = 20_000_000
STAGE_BATCH = 20_000

COLUMNS = {
    "logs": ["Timestamp", "TraceId", "SpanId", "TraceFlags", "SeverityText", "SeverityNumber", "ServiceName", "Body", "ResourceSchemaUrl",
             "ResourceAttributes", "ScopeSchemaUrl", "ScopeName", "ScopeVersion", "ScopeAttributes", "LogAttributes"],
    "traces": ["Timestamp", "TraceId", "SpanId", "ParentSpanId", "TraceState", "SpanName", "SpanKind", "ServiceName", "ResourceAttributes",
               "ScopeName", "ScopeVersion", "SpanAttributes", "Duration", "StatusCode", "StatusMessage"],
}
MAP_TYPE = "Map(LowCardinality(String), String)"
TYPES = {"Timestamp": "DateTime64(9)", "TraceFlags": "UInt8", "SeverityNumber": "UInt8", "Duration": "UInt64",
         "ResourceAttributes": MAP_TYPE, "ScopeAttributes": MAP_TYPE, "LogAttributes": MAP_TYPE, "SpanAttributes": MAP_TYPE,
         "SeverityText": "LowCardinality(String)", "ServiceName": "LowCardinality(String)", "SpanName": "LowCardinality(String)",
         "SpanKind": "LowCardinality(String)", "StatusCode": "LowCardinality(String)"}


sys.path.insert(0, os.path.join(HERE, "..", "bench"))
from run import background_start, measured, merge_cold  # noqa: E402,F401 - the rules that both runners share

# The time limit of a query, the same that ollybench gives Olly.
QUERY_SECONDS = 60


class Failed(Exception):
    """A step could not be done. The message is for the user."""


class TimedOut(Failed):
    """A query passed its time limit."""


def say(text):
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


# ---- ClickHouse over HTTP ----

class Client:
    """One keep-alive connection."""

    def __init__(self, database="default", settings=None, timeout=3600):
        self.params = {"database": database, **(settings or {})}
        self.path = "/?" + urllib.parse.urlencode(self.params)
        self.conn = http.client.HTTPConnection(CH_HOST, CH_PORT, timeout=timeout, blocksize=1 << 20)

    def close(self):
        self.conn.close()

    def post(self, path, body, headers=None):
        try:
            self.conn.request("POST", path, body, headers or {})
            reply = self.conn.getresponse()
            data = reply.read()
        except TimeoutError:
            self.conn.close()
            raise TimedOut(f"no answer within {self.conn.timeout} s") from None
        except (OSError, http.client.HTTPException) as e:
            self.conn.close()
            raise Failed(f"ClickHouse did not answer: {e!r}") from None
        # An error after the first bytes of the answer comes with status 200 and the message at the end.
        if b"TIMEOUT_EXCEEDED" in data[-4000:]:
            raise TimedOut("ClickHouse stopped the query at its time limit")
        if reply.status != 200 or b"DB::Exception" in data[-4000:]:
            raise Failed(f"ClickHouse: HTTP {reply.status}: {data[-1500:].decode(errors='replace').strip()}")
        return data

    def run(self, sql):
        return self.post(self.path, sql.encode())

    def rows(self, sql):
        return [json.loads(line) for line in self.run(sql + "\nFORMAT JSONCompactEachRow").splitlines()]

    def value(self, sql):
        return self.rows(sql)[0][0]

    def insert_file(self, sql, path):
        """Inserts one LZ4 file."""
        url = "/?" + urllib.parse.urlencode({**self.params, "query": sql})
        with open(path, "rb") as f:
            self.post(url, f, {"Content-Encoding": "lz4", "Content-Length": str(os.path.getsize(path))})


def sql(text):
    """Runs one statement on a fresh connection."""
    c = Client()
    try:
        return c.run(text)
    finally:
        c.close()


def rows(text):
    c = Client()
    try:
        return c.rows(text)
    finally:
        c.close()


def value(text):
    return rows(text)[0][0]


class QueryClient(Client):
    """A connection for measured queries. Each one has a time limit, and does not run on after it."""

    # The server gets some time to stop a query itself before the client gives up on it.
    GRACE_SECONDS = 5
    # Some work, such as reading a text index, may not notice that it was cancelled.
    CANCEL_SECONDS = 600

    def __init__(self):
        super().__init__(DB, {"max_execution_time": QUERY_SECONDS}, QUERY_SECONDS + self.GRACE_SECONDS)

    def ask(self, text):
        query_id = str(uuid.uuid4())
        try:
            return self.post(f"{self.path}&query_id={query_id}", text)
        except TimedOut:
            self.cancel(query_id)
            raise

    def cancel(self, query_id):
        """Stops a query and waits until it is gone, so that it does not slow down the next one."""
        started = time.monotonic()
        while value(f"SELECT count() FROM system.processes WHERE query_id = '{query_id}'") > 0:
            if time.monotonic() - started > self.CANCEL_SECONDS:
                raise Failed(f"a query still runs {self.CANCEL_SECONDS} s after it was cancelled")
            try:
                sql(f"KILL QUERY WHERE query_id = '{query_id}' ASYNC")
            except Failed as e:
                # It ended between the two statements.
                if "NOTHING_TO_KILL" not in str(e):
                    raise
            time.sleep(0.2)


def literal(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


# ---- the server process ----

def systemctl(*args):
    out = subprocess.run(["systemctl", *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise Failed(f"systemctl {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def server_pid():
    pid = int(systemctl("show", "-p", "MainPID", "--value", "clickhouse-server"))
    if pid == 0:
        raise Failed("clickhouse-server is not running")
    return pid


def wait_ready(timeout=300):
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            if value("SELECT 1") == 1:
                return round(time.monotonic() - started, 3)
        except (Failed, OSError):
            time.sleep(0.05)
    raise Failed(f"ClickHouse was not ready after {timeout} s")


def wait_for_merges(database, quiet_seconds=10, timeout=7200):
    """Waits until no merge of the database has run for some time. Returns the seconds until the last one ended."""
    started = time.monotonic()
    last_busy = started
    while time.monotonic() - started < timeout:
        if value(f"SELECT count() FROM system.merges WHERE database = '{database}'") > 0:
            last_busy = time.monotonic()
        elif time.monotonic() - last_busy >= quiet_seconds:
            return round(last_busy - started, 3)
        time.sleep(0.5)
    raise Failed(f"merges did not end within {timeout} s")


def usage(pid):
    """RSS in bytes and CPU seconds of a process, from /proc. None when it is gone."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
    except OSError:
        return None
    return int(fields[21]) * os.sysconf("SC_PAGE_SIZE"), (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


class Sampler:
    """Reads RSS and CPU time of a process once per second, for one phase."""

    def __init__(self, pid):
        self.pid = pid
        self.samples = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def sample(self):
        now = usage(self.pid)
        if now:
            self.samples.append(now)

    def watch(self):
        while not self.done.wait(1.0):
            self.sample()

    def __enter__(self):
        self.started = time.monotonic()
        self.load = [round(os.getloadavg()[0], 1)]
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()
        self.sample()
        self.seconds = time.monotonic() - self.started
        self.load.append(round(os.getloadavg()[0], 1))

    def report(self):
        if not self.samples or usage(self.pid) is None:
            raise Failed(f"process {self.pid} ended during a phase")
        rss = [s[0] for s in self.samples]
        cpu = self.samples[-1][1] - self.samples[0][1]
        return {"seconds": round(self.seconds, 3), "samples": len(rss), "peak_rss_bytes": max(rss), "mean_rss_bytes": sum(rss) // len(rss),
                "server_cpu_seconds": round(cpu, 2), "server_mean_cores": round(cpu / self.seconds, 2),
                "rss_mb_each_second": [b // 1_000_000 for b in rss], "machine_load_start_end": self.load}


# ---- the collector ----

class Collector:
    """The OpenTelemetry Collector with the ClickHouse exporter. It creates the tables of `database` when it starts."""

    def __init__(self, database, log_path):
        self.database, self.log_path = database, log_path

    def __enter__(self):
        sql(f"CREATE DATABASE IF NOT EXISTS {self.database}")
        env = {**os.environ, "CH_DATABASE": self.database, "OTLP_ENDPOINT": OTLP_ENDPOINT}
        with open(self.log_path, "ab") as log:
            self.proc = subprocess.Popen(["otelcol-contrib", "--config", os.path.join(HERE, "otel-collector.yaml")],
                                         env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        host, port = OTLP_ENDPOINT.split(":")
        for _ in range(300):
            if self.proc.poll() is not None:
                raise Failed(f"the collector exited with {self.proc.returncode}. See {self.log_path}")
            try:
                conn = http.client.HTTPConnection(host, int(port), timeout=1)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                return self
            except OSError:
                time.sleep(0.1)
        self.proc.kill()
        raise Failed("the collector was not ready after 30 s")

    def __exit__(self, *_):
        self.proc.terminate()
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


def create_tables(database, log_path):
    """Empty tables, created by the exporter itself."""
    sql(f"DROP DATABASE IF EXISTS {database} SYNC")
    with Collector(database, log_path):
        pass
    found = {r[0] for r in rows(f"SELECT name FROM system.tables WHERE database = '{database}'")}
    if not {"otel_logs", "otel_traces", "otel_traces_trace_id_ts"} <= found:
        raise Failed(f"the exporter did not create its tables, only {sorted(found)}. See {log_path}")


def schema_of(database):
    names = rows(f"SELECT name, create_table_query FROM system.tables WHERE database = '{database}' ORDER BY name")
    return "\n\n".join(value(f"SELECT formatQuery({literal(q)})") + ";" for _, q in names) + "\n"


# ---- the corpus ----

class Corpus:
    """What `ollybench` generates. The same values give the same rows and the same query parameters."""

    def __init__(self, tool, seed, log_rows, span_rows, start_ts, span_seconds):
        self.tool, self.seed, self.log_rows, self.span_rows = tool, seed, log_rows, span_rows
        self.start_ts, self.span_seconds = start_ts, span_seconds

    def size(self, signal):
        return self.log_rows if signal == "logs" else self.span_rows

    def stream_args(self):
        return ["--seed", self.seed, "--start-ts", self.start_ts, "--span-seconds", self.span_seconds, "--span-rows", self.span_rows]

    def load(self, url, signal, first, count, *extra):
        """Runs `ollybench load` and returns its report."""
        args = [self.tool, "load", "--url", url, "--signal", signal, "--first-row", first, "--rows", count, "--total-rows", self.size(signal)]
        out = subprocess.run([str(a) for a in args + self.stream_args() + list(extra)], capture_output=True, text=True)
        if out.returncode != 0:
            raise Failed(f"ollybench load failed: {out.stderr.strip()} {out.stdout.strip()}")
        report = json.loads(out.stdout)
        if report["rows_acked"] != count:
            raise Failed(f"only {report['rows_acked']} of {count} rows were acknowledged")
        return report


def stage(corpus, signal, name, file_rows):
    """Writes the rows of a corpus as LZ4 files in ClickHouse's Native format. Not a measured step.

    `ollybench` posts OTLP/JSON to ClickHouse, which parses it into a plain staging table. Then each time slice
    of that table becomes a file. Returns the files in time order.
    """
    folder = os.path.join(USER_FILES, STAGE_DIR, name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    shutil.chown(os.path.dirname(folder), "clickhouse", "clickhouse")
    shutil.chown(folder, "clickhouse", "clickhouse")
    total = corpus.size(signal)
    cols = ", ".join(f"{c} {TYPES.get(c, 'String')}" for c in COLUMNS[signal])
    sql("CREATE DATABASE IF NOT EXISTS stage")
    started = time.monotonic()
    for first in range(0, total, STAGE_SEGMENT):
        count = min(STAGE_SEGMENT, total - first)
        sql(f"DROP TABLE IF EXISTS stage.{signal} SYNC")
        sql(f"CREATE TABLE stage.{signal} ({cols}) ENGINE = MergeTree ORDER BY Timestamp")
        corpus.load(f"http://{CH_HOST}:{CH_PORT}", signal, first, count, "--format", "json", "--batch", STAGE_BATCH, "--conns", 4)
        found = value(f"SELECT count() FROM stage.{signal}")
        if found != count:
            raise Failed(f"the staging table holds {found} of {count} rows")
        export(signal, corpus, name, first, count, file_rows)
        say(f"  staged {first + count:,} of {total:,} {signal} rows, {time.monotonic() - started:.0f} s")
    sql(f"DROP TABLE stage.{signal} SYNC")
    files = sorted(glob.glob(os.path.join(folder, "*.lz4")))
    held = value(f"SELECT count() FROM file('{STAGE_DIR}/{name}/*.native.lz4', Native)")
    if held != total:
        raise Failed(f"the staged files hold {held} of {total} rows")
    return files


def export(signal, corpus, name, first, count, file_rows):
    """Writes the staging table to files, one per time slice."""
    slices = max(1, round(count / file_rows))
    per_row = corpus.span_seconds * 10**9 / corpus.size(signal)
    edges = [corpus.start_ts + int((first + count * i / slices) * per_row) for i in range(slices + 1)]

    def write(i):
        # Late rows can lie before the first edge, so the outer slices are open.
        where = [] if i == 0 else [f"Timestamp >= fromUnixTimestamp64Nano({edges[i]})"]
        where += [] if i == slices - 1 else [f"Timestamp < fromUnixTimestamp64Nano({edges[i + 1]})"]
        sql(f"INSERT INTO FUNCTION file('{STAGE_DIR}/{name}/{first:012d}-{i:06d}.native.lz4', Native) SELECT * FROM stage.{signal}"
            f" WHERE {' AND '.join(where) or '1'} ORDER BY Timestamp SETTINGS max_threads = 1, engine_file_truncate_on_insert = 1")

    in_parallel(4, range(slices), write)


def in_parallel(workers, items, work):
    """Calls `work(item)` for every item on some threads. The first error stops all and is raised."""
    todo = queue.SimpleQueue()
    for item in items:
        todo.put(item)
    errors = []

    def loop():
        while not errors:
            try:
                item = todo.get_nowait()
            except queue.Empty:
                return
            try:
                work(item)
            except Exception as e:  # noqa: BLE001 - raised again below
                errors.append(e)

    threads = [threading.Thread(target=loop, daemon=True) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]


def insert_statement(database, signal, shifted=False):
    """The INSERT for one staged file. `shifted` moves the timestamps by the query parameter `shift`, in nanoseconds."""
    cols = ", ".join(COLUMNS[signal])
    target = f"INSERT INTO {database}.{TABLES[signal]} ({cols})"
    if not shifted:
        return f"{target} FORMAT Native"
    structure = ", ".join(f"{c} {TYPES.get(c, 'String')}" for c in COLUMNS[signal])
    rest = ", ".join(COLUMNS[signal][1:])
    return f"{target} SELECT Timestamp + toIntervalNanosecond({{shift:Int64}}), {rest} FROM input('{structure}') FORMAT Native"


def insert_files(database, signal, files, conns):
    """Inserts staged files over HTTP. Returns the latency of each insert in milliseconds."""
    statement = insert_statement(database, signal)
    latencies = []
    local = threading.local()

    def insert(path):
        if not hasattr(local, "client"):
            local.client = Client(database)
        started = time.perf_counter()
        local.client.insert_file(statement, path)
        latencies.append((time.perf_counter() - started) * 1e3)

    in_parallel(conns, files, insert)
    return latencies


# ---- the queries ----

class Asked:
    """One request of `ollybench query`: the name of the query and what the tool sent to the server."""

    def __init__(self, suite, name, run, method, path, body):
        self.suite, self.name, self.run, self.method, self.path, self.body = suite, name, run, method, path, body


def ask(corpus, runs, first_run):
    """The exact requests `ollybench query` makes, in its order. It runs against a server that only takes notes."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def answer(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append((self.command, self.path, json.loads(body) if body else None))
            self.send_response(200)
            self.send_header("Content-Length", "11")
            self.end_headers()
            self.wfile.write(b'{"rows":[]}')

        do_GET = do_POST = answer

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    args = [corpus.tool, "query", "--url", f"http://127.0.0.1:{server.server_port}", "--runs", runs, "--first-run", first_run,
            "--rows", corpus.log_rows] + corpus.stream_args()
    # The tool exits with 1, because the empty answers lack rows it expects.
    out = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    server.shutdown()
    server.server_close()
    try:
        named = [(q["suite"], q["name"]) for q in json.loads(out.stdout)["queries"]]
    except (ValueError, KeyError):
        raise Failed(f"ollybench query gave no report: {out.stderr.strip()}") from None
    if len(seen) != len(named) * runs:
        raise Failed(f"expected {len(named) * runs} requests from ollybench query, got {len(seen)}")
    return [Asked(*named[i // runs], first_run + i % runs, *seen[i]) for i in range(len(seen))]


FIELDS = {
    "logs": {"service": "ServiceName", "body": "Body", "severity_number": "SeverityNumber", "severity_text": "SeverityText",
             "num1": "SeverityNumber", "name": "SeverityText", "trace_id": "TraceId"},
    "traces": {"service": "ServiceName", "duration": "Duration", "trace_id": "TraceId", "name": "SpanName", "span_name": "SpanName"},
}
RESULT_COLUMNS = {
    "logs": ["Timestamp", "TraceId", "SpanId", "SeverityText", "SeverityNumber", "ServiceName", "Body", "ResourceAttributes",
             "ScopeName", "ScopeVersion", "LogAttributes"],
    "traces": ["Timestamp", "TraceId", "SpanId", "ParentSpanId", "SpanName", "SpanKind", "ServiceName", "Duration", "StatusCode",
               "StatusMessage", "ResourceAttributes", "ScopeName", "ScopeVersion", "SpanAttributes"],
}
# Resource attributes that the exporter's log table also keeps in a column of their own.
MATERIALIZED = {"k8s.cluster.name", "k8s.container.name", "k8s.deployment.name", "k8s.namespace.name", "k8s.node.name", "k8s.pod.name",
                "k8s.pod.uid", "deployment.environment.name"}
TOKEN_BYTES = "[^a-z0-9_\\\\x80-\\\\xff]"


def like(needle):
    return literal("%" + re.sub(r"([\\%_])", r"\\\1", needle) + "%")


def time_bound(ns):
    return f"fromUnixTimestamp64Nano({ns})"


def field(signal, name):
    """SQL for a field that is a column or an attribute. A missing attribute reads as an empty string."""
    bare = name.removeprefix("attr:")
    if bare == name and name in FIELDS[signal]:
        return FIELDS[signal][name]
    if bare.startswith("resource."):
        key = bare.removeprefix("resource.")
        if signal == "logs" and key in MATERIALIZED:
            return f"`__otel_materialized_{key}`"
        return f"ResourceAttributes[{literal(key)}]"
    return f"{'LogAttributes' if signal == 'logs' else 'SpanAttributes'}[{literal(bare)}]"


def condition(signal, f, newest):
    """SQL for a filter in the JSON form of docs/SEMANTICS.md. Only the filters of the benchmark are known.

    `newest` says that the query wants the newest rows and not an aggregate.
    """
    (op, arg), = f.items()
    if op == "and":
        return " AND ".join(condition(signal, x, newest) for x in arg) or "1"
    column, wanted = field(signal, arg[0]), arg[1]
    if op == "eq" and isinstance(wanted, str) and wanted != "":
        return f"{column} = {literal(wanted)}"
    if op == "gte" and arg[0] in ("num1", "severity_number"):
        return f"{column} >= {int(wanted)}"
    if arg[0] == "body":
        # The exporter indexes lower(Body). A condition must name that expression for the index to help.
        if op == "icontains" and newest:
            # A scan from the newest row stops at the limit. At 10M rows it was 5 times faster than the index. FORMS has the other way.
            return f"Body ILIKE {like(wanted.lower())}"
        if op == "icontains":
            return f"lower(Body) LIKE {like(wanted.lower())}"
        if op == "contains":
            return f"lower(Body) LIKE {like(wanted.lower())} AND Body LIKE {like(wanted)}"
        if op == "token":
            # The index splits at '_', which is part of a token for Olly. The match checks the exact token.
            word = re.escape(wanted.lower())
            exact = f"(^|{TOKEN_BYTES}){word}($|{TOKEN_BYTES})"
            return f"hasAllTokens(lower(Body), {literal(wanted.lower())}) AND match(lower(Body), '{exact}')"
    raise Failed(f"no SQL for the filter {f}")


def time_range(signal, start, end):
    found = f"Timestamp >= {time_bound(start)} AND Timestamp < {time_bound(end)}"
    if signal == "logs":
        # The form the exporter's README gives, so that the primary key serves the range.
        found += (f" AND toStartOfFiveMinutes(Timestamp) >= toStartOfFiveMinutes({time_bound(start)})"
                  f" AND toStartOfFiveMinutes(Timestamp) <= toStartOfFiveMinutes({time_bound(end)})")
    return found


def trace_spans(trace, start, end, limit, columns):
    """The lookup of the exporter's README: the time of the trace first, then its spans."""
    times = f"FROM otel_traces_trace_id_ts WHERE TraceId = {literal(trace)}"
    return (f"SELECT {columns} FROM otel_traces WHERE TraceId = {literal(trace)} AND {time_range('traces', start, end)}"
            f" AND Timestamp >= (SELECT min(Start) {times}) AND Timestamp <= (SELECT max(End) + 1 {times})"
            f" ORDER BY Timestamp LIMIT {limit}")


def aggregate(signal, agg):
    func = agg["fn"]
    if "field" not in agg:
        return "count()"
    column = field(signal, agg["field"])
    if func == "avg":
        return f"avg({column})"
    if func == "quantile":
        # Within 1% of the exact value on this corpus, as docs/SEMANTICS.md asks of Olly. The plain `quantile` samples and was up to 4% off.
        return f"quantileTDigest({agg['q']})({column})"
    if func == "count_distinct":
        return f"uniqIf({column}, {column} != '')"
    raise Failed(f"no SQL for the aggregate {agg}")


# Queries with two reasonable forms that differ a lot in speed. The first form is the SQL that `question` gives.
# The runner measures all forms, and compare.py uses the faster one of each phase.
FORMS = {
    "count_common_substring": {"text index": lambda q: q, "plain scan": lambda q: q + " SETTINGS use_skip_indexes = 0"},
    "substring_in_token_newest_100": {"scan from the newest row": lambda q: q, "text index": lambda q: q.replace("Body ILIKE", "lower(Body) LIKE")},
}
ONLY_FORM = {None: lambda q: q}


def forms(name):
    """The names of the forms of a query. None when it has only one."""
    return list(FORMS.get(name, ONLY_FORM))


def to_sql(asked, form):
    """The same question as SQL. Answers are JSONCompactEachRow."""
    return FORMS.get(asked.name, ONLY_FORM)[form](question(asked)) + "\nFORMAT JSONCompactEachRow"


def question(asked):
    if asked.method == "GET":
        url = urllib.parse.urlsplit(asked.path)
        args = dict(urllib.parse.parse_qsl(url.query))
        trace, start, end = url.path.rsplit("/", 1)[1], int(args["start"]), int(args["end"])
        spans = trace_spans(trace, start, end, 10_000,
                            "'span' AS Kind, Timestamp, TraceId, SpanId, ParentSpanId, toString(SpanName) AS Name, toString(SpanKind) AS Type, ServiceName,"
                            " Duration, StatusMessage AS Text, ResourceAttributes, ScopeName, toString(ScopeVersion) AS Version, SpanAttributes AS Attributes")
        logs = (f"SELECT 'log', Timestamp, TraceId, SpanId, '', toString(SeverityText), toString(SeverityNumber), ServiceName, 0, Body, ResourceAttributes,"
                f" ScopeName, toString(ScopeVersion), LogAttributes FROM otel_logs WHERE TraceId = {literal(trace)}"
                f" AND {time_range('logs', start, end)} ORDER BY toStartOfFiveMinutes(Timestamp), Timestamp LIMIT 10000")
        return f"({spans})\nUNION ALL\n({logs})"
    q = asked.body
    signal = q["signal"]
    if "eq" in q.get("filter", {}) and q["filter"]["eq"][0] == "trace_id" and signal == "traces":
        return trace_spans(q["filter"]["eq"][1], q["start"], q["end"], q["limit"], ", ".join(RESULT_COLUMNS[signal]))
    where = time_range(signal, q["start"], q["end"])
    if q.get("filter"):
        where += " AND " + condition(signal, q["filter"], not q.get("aggs"))
    table = TABLES[signal]
    if not q.get("aggs"):
        way = "ASC" if q.get("order") == "asc" else "DESC"
        by = f"toStartOfFiveMinutes(Timestamp) {way}, Timestamp {way}" if signal == "logs" else f"Timestamp {way}"
        return f"SELECT {', '.join(RESULT_COLUMNS[signal])} FROM {table} WHERE {where} ORDER BY {by} LIMIT {q['limit']}"
    keys = []
    for g in q.get("group_by", []):
        if isinstance(g, dict):
            if g["bucket"] != 60 * 10**9:
                raise Failed(f"no SQL for the bucket {g}")
            keys.append("toUnixTimestamp(toStartOfMinute(Timestamp))")
        else:
            keys.append(field(signal, g))
    aggs = ", ".join(aggregate(signal, a) for a in q["aggs"])
    if not keys:
        return f"SELECT {aggs} FROM {table} WHERE {where}"
    grouped = ", ".join(f"{k} AS k{i}" for i, k in enumerate(keys))
    names = ", ".join(f"k{i}" for i in range(len(keys)))
    return f"SELECT {grouped}, {aggs} FROM {table} WHERE {where} GROUP BY {names} ORDER BY {names}"
