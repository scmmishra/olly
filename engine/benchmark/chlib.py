"""Shared parts of the ClickHouse benchmark: HTTP, SQL, staging of the corpus, process control."""

import glob
import http.client
import json
import os
import queue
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
# `stock` is the schema of the exporter. `tuned` is tuned-schema.sql, where ids are binary, of these sizes.
PROFILES = ["stock", "tuned"]
ID_BYTES = {"TraceId": 16, "SpanId": 8, "ParentSpanId": 8}
TYPES = {"Timestamp": "DateTime64(9)", "TraceFlags": "UInt8", "SeverityNumber": "UInt8", "Duration": "UInt64",
         "ResourceAttributes": MAP_TYPE, "ScopeAttributes": MAP_TYPE, "LogAttributes": MAP_TYPE, "SpanAttributes": MAP_TYPE,
         "SeverityText": "LowCardinality(String)", "ServiceName": "LowCardinality(String)", "SpanName": "LowCardinality(String)",
         "SpanKind": "LowCardinality(String)", "StatusCode": "LowCardinality(String)"}


sys.path.insert(0, os.path.join(HERE, "..", "bench"))
from measure import QUERY_SECONDS, Failed, say  # noqa: E402


# The error code of a query that passed `max_execution_time`.
TIMEOUT_EXCEEDED = 159


class TimedOut(Failed):
    """A query passed its time limit."""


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
        # An error before the first bytes of the answer has a header with its code. A later one is in the body, between two
        # marks with a random tag that another header gives. A row cannot hold that tag.
        code, tag = reply.getheader("X-ClickHouse-Exception-Code"), reply.getheader("X-ClickHouse-Exception-Tag")
        broken = data.rfind(b"__exception__\r\n" + tag.encode()) if tag else -1
        if reply.status == 200 and code is None and broken < 0:
            return data
        message = data[max(broken, 0):][:1500].decode(errors="replace").strip()
        if code == str(TIMEOUT_EXCEEDED) or f"Code: {TIMEOUT_EXCEEDED}." in message:
            raise TimedOut("ClickHouse stopped the query at its time limit")
        raise Failed(f"ClickHouse: HTTP {reply.status}, code {code}: {message}")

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


def create_tables(database, profile, log_path):
    """Empty tables. Those of the stock profile are created by the exporter itself."""
    sql(f"DROP DATABASE IF EXISTS {database} SYNC")
    if profile == "tuned":
        sql(f"CREATE DATABASE {database}")
        client = Client(database)
        with open(os.path.join(HERE, "tuned-schema.sql")) as f:
            for statement in f.read().split(";\n"):
                if statement.strip():
                    client.run(statement)
        client.close()
        return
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

    def __init__(self, tool, seed, log_rows, span_rows, start_ts, span_seconds, kind="standard"):
        self.tool, self.seed, self.log_rows, self.span_rows, self.kind = tool, seed, log_rows, span_rows, kind
        self.start_ts, self.span_seconds = start_ts, span_seconds

    def size(self, signal):
        return self.log_rows if signal == "logs" else self.span_rows

    def stream_args(self):
        return ["--corpus", self.kind, "--seed", self.seed, "--start-ts", self.start_ts, "--span-seconds", self.span_seconds, "--span-rows", self.span_rows]

    def load(self, url, signal, first, count, *extra):
        """Runs `ollybench load` and returns its report. With `--max-seconds` among the extra arguments it may send fewer rows."""
        args = [self.tool, "load", "--url", url, "--signal", signal, "--first-row", first, "--rows", count, "--total-rows", self.size(signal)]
        out = subprocess.run([str(a) for a in args + self.stream_args() + list(extra)], capture_output=True, text=True)
        if out.returncode != 0:
            raise Failed(f"ollybench load failed: {out.stderr.strip()} {out.stdout.strip()}")
        report = json.loads(out.stdout)
        if report["rows_acked"] != count and "--max-seconds" not in extra:
            raise Failed(f"only {report['rows_acked']} of {count} rows were acknowledged")
        return report


def staged_type(column):
    """The type of a column in the staging tables. Attributes are lists of (key, text of the value, whether it is a string)."""
    return "Array(Tuple(LowCardinality(String), String, Bool))" if TYPES.get(column) == MAP_TYPE else TYPES.get(column, "String")


def stored_type(column, profile):
    if profile == "tuned" and column in ID_BYTES:
        return f"FixedString({ID_BYTES[column]})"
    return TYPES.get(column, "String")


def stored_value(column, profile):
    """SQL that turns a staged column into the type of the table of a profile."""
    if profile == "tuned" and column in ID_BYTES:
        return f"toFixedString(unhex({column}), {ID_BYTES[column]}) AS {column}"
    if TYPES.get(column) != MAP_TYPE:
        return column
    # The exporter writes the float 12.0 as `12`.
    return f"CAST(arrayMap(a -> (a.1, if(a.3, a.2, replaceRegexpOne(a.2, '[.]0$', ''))), {column}), '{MAP_TYPE}') AS {column}"


def stage(corpus, signal, name, file_rows, profile):
    """Writes the rows of a corpus, in the column types of a profile, as LZ4 files in ClickHouse's Native format. Not a measured step.

    `ollybench` posts OTLP/JSON to ClickHouse, which parses it into a plain staging table. Then each time slice
    of that table becomes a file. Returns the files in time order.
    """
    folder = os.path.join(USER_FILES, STAGE_DIR, name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    shutil.chown(os.path.dirname(folder), "clickhouse", "clickhouse")
    shutil.chown(folder, "clickhouse", "clickhouse")
    total = corpus.size(signal)
    cols = ", ".join(f"{c} {staged_type(c)}" for c in COLUMNS[signal])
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
        export(signal, corpus, name, first, count, file_rows, profile)
        say(f"  staged {first + count:,} of {total:,} {signal} rows, {time.monotonic() - started:.0f} s")
    sql(f"DROP TABLE stage.{signal} SYNC")
    files = sorted(glob.glob(os.path.join(folder, "*.lz4")))
    held = value(f"SELECT count() FROM file('{STAGE_DIR}/{name}/*.native.lz4', Native)")
    if held != total:
        raise Failed(f"the staged files hold {held} of {total} rows")
    return files


def with_rows(files):
    """Pairs of path and rows. A file holds one time slice, so the numbers of rows differ a little."""
    folder = os.path.relpath(os.path.dirname(files[0]), USER_FILES)
    counts = dict(rows(f"SELECT _file, count() FROM file('{folder}/*.native.lz4', Native) GROUP BY _file"))
    return [(f, int(counts[os.path.basename(f)])) for f in files]


def export(signal, corpus, name, first, count, file_rows, profile):
    """Writes the staging table to files, one per time slice."""
    slices = max(1, round(count / file_rows))
    per_row = corpus.span_seconds * 10**9 / corpus.size(signal)
    columns = ", ".join(stored_value(c, profile) for c in COLUMNS[signal])
    edges = [corpus.start_ts + int((first + count * i / slices) * per_row) for i in range(slices + 1)]

    def write(i):
        # Late rows can lie before the first edge, so the outer slices are open.
        where = [] if i == 0 else [f"Timestamp >= fromUnixTimestamp64Nano({edges[i]})"]
        where += [] if i == slices - 1 else [f"Timestamp < fromUnixTimestamp64Nano({edges[i + 1]})"]
        sql(f"INSERT INTO FUNCTION file('{STAGE_DIR}/{name}/{first:012d}-{i:06d}.native.lz4', Native) SELECT {columns} FROM stage.{signal}"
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


def insert_statement(database, signal, profile, shifted=False):
    """The INSERT for one staged file. `shifted` moves the timestamps by the query parameter `shift`, in nanoseconds."""
    cols = ", ".join(COLUMNS[signal])
    target = f"INSERT INTO {database}.{TABLES[signal]} ({cols})"
    if not shifted:
        return f"{target} FORMAT Native"
    structure = ", ".join(f"{c} {stored_type(c, profile)}" for c in COLUMNS[signal])
    rest = ", ".join(COLUMNS[signal][1:])
    return f"{target} SELECT Timestamp + toIntervalNanosecond({{shift:Int64}}), {rest} FROM input('{structure}') FORMAT Native"


def insert_files(database, signal, profile, files, conns):
    """Inserts staged files over HTTP. Returns the latency of each insert in milliseconds."""
    statement = insert_statement(database, signal, profile)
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
