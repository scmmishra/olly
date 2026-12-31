"""The 18 benchmark queries as ClickHouse SQL: one fixed form per query and profile.

README.md lists the forms that were tried on 10M logs and 10M spans, with their times.
"""

import http.server
import json
import re
import subprocess
import threading
import urllib.parse

from chlib import ID_BYTES, TABLES, Failed, literal

SECOND = 10**9
MINUTE = 60 * SECOND
# From this range on, the tuned profile counts whole minutes from its projection. A shorter range reads the rows.
PROJECTION_MIN_RANGE = 6 * 60 * MINUTE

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


# ---- what ollybench asks ----

class Asked:
    """One request of `ollybench query`: the name of the query and what the tool sent to the server."""

    def __init__(self, suite, name, run, method, path, body):
        self.suite, self.name, self.run, self.method, self.path, self.body = suite, name, run, method, path, body


def ask(corpus, rounds, first_run):
    """The exact requests `ollybench query` makes, as a list of rounds. It runs against a server that only takes notes."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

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

    named = json.loads(subprocess.run([corpus.tool, "list"], capture_output=True, text=True, check=True).stdout)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    args = [corpus.tool, "query", "--url", f"http://127.0.0.1:{server.server_port}", "--runs", rounds, "--first-run", first_run, "--rows", corpus.log_rows]
    # The tool exits with 1, because the empty answers lack rows it expects.
    out = subprocess.run([str(a) for a in args + corpus.stream_args()], capture_output=True, text=True)
    server.shutdown()
    server.server_close()
    if len(seen) != len(named) * rounds:
        raise Failed(f"expected {len(named) * rounds} requests from ollybench query, got {len(seen)}: {out.stderr.strip()}")
    n = len(named)
    return [[Asked(q["suite"], q["name"], first_run + k, *seen[k * n + i]) for i, q in enumerate(named)] for k in range(rounds)]


# ---- parts of a query ----

def time_bound(ns):
    return f"fromUnixTimestamp64Nano({ns})"


def time_range(signal, start, end):
    found = f"Timestamp >= {time_bound(start)} AND Timestamp < {time_bound(end)}"
    if signal == "logs":
        # The form the exporter's README gives, so that the primary key serves the range.
        found += (f" AND toStartOfFiveMinutes(Timestamp) >= toStartOfFiveMinutes({time_bound(start)})"
                  f" AND toStartOfFiveMinutes(Timestamp) <= toStartOfFiveMinutes({time_bound(end)})")
    return found


def contains(needle):
    """A case-insensitive substring. Never by the text index: at 100M rows its dictionary scan took over 160 s for one needle."""
    return f"positionCaseInsensitive(Body, {literal(needle)}) > 0"


def exact_contains(needle):
    """A case-sensitive substring. The words inside the needle are whole words of the body, so the text index can find them."""
    inner = re.findall(r"[a-z0-9]+", needle.lower())[1:-1]
    words = f"hasAllTokens(lower(Body), {literal(' '.join(inner))}) AND " if inner else ""
    return f"{words}position(Body, {literal(needle)}) > 0"


def has_token(token):
    """A whole word. The index splits at '_', which is part of a word for Olly, so the match checks the exact word."""
    word = token.lower()
    return f"hasAllTokens(lower(Body), {literal(word)}) AND match(lower(Body), '(^|{TOKEN_BYTES}){re.escape(word)}($|{TOKEN_BYTES})')"


class Writer:
    """Turns requests into SQL for one profile."""

    def __init__(self, profile):
        self.tuned = profile == "tuned"

    def write(self, asked):
        """The SQL of a request. Answers are JSONCompactEachRow."""
        return self.question(asked) + "\nFORMAT JSONCompactEachRow"

    def column(self, name):
        """SQL that gives a result column. A binary id becomes hex text again, and a missing one an empty string."""
        if not self.tuned or name not in ID_BYTES:
            return name
        return f"if({name} = toFixedString('', {ID_BYTES[name]}), '', lower(hex({name})))"

    def trace_is(self, trace):
        return f"TraceId = {literal(trace)}" if not self.tuned else f"TraceId = toFixedString(unhex({literal(trace)}), 16)"

    def attribute(self, signal, name):
        """The column with the attributes, and the key in it."""
        if name.startswith("resource."):
            return "ResourceAttributes", name.removeprefix("resource.")
        return ("LogAttributes" if signal == "logs" else "SpanAttributes"), name

    def field(self, signal, name):
        """SQL for a column or an attribute. A missing attribute is an empty string."""
        bare = name.removeprefix("attr:")
        if bare == name and name in FIELDS[signal]:
            return FIELDS[signal][name]
        column, key = self.attribute(signal, bare)
        if signal == "logs" and column == "ResourceAttributes" and key in MATERIALIZED:
            return f"`__otel_materialized_{key}`"
        return f"{column}[{literal(key)}]"

    def condition(self, signal, f):
        """SQL for a filter in the JSON form of docs/SEMANTICS.md. Only the filters of the benchmark are known."""
        (op, arg), = f.items()
        if op == "and":
            return " AND ".join(self.condition(signal, x) for x in arg) or "1"
        name, wanted = arg
        if op == "eq" and isinstance(wanted, str) and wanted != "":
            column = self.field(signal, name)
            found = f"{column} = {literal(wanted)}"
            if column.startswith("`__otel_materialized_"):
                # The materialized column has no index of its own. This uses the text index of the map.
                found += f" AND has(mapValues(ResourceAttributes), {literal(wanted)})"
            return found
        if op == "gte" and name in ("num1", "severity_number"):
            return f"SeverityNumber >= {int(wanted)}"
        if name == "body" and op in ("icontains", "contains", "token"):
            return {"icontains": contains, "contains": exact_contains, "token": has_token}[op](wanted)
        raise Failed(f"no SQL for the filter {f}")

    def aggregate(self, signal, agg):
        func = agg["fn"]
        if "field" not in agg:
            return "count()"
        column = self.field(signal, agg["field"])
        if func == "avg":
            return f"avg({column})"
        if func == "quantile":
            # Within 1% of the exact value, as docs/SEMANTICS.md asks of Olly: at most 0.73% off at 10M spans.
            return f"quantileBFloat16({agg['q']})({column})"
        if func == "count_distinct":
            return f"uniqCombinedIf({column}, {column} != '')"
        raise Failed(f"no SQL for the aggregate {agg}")

    def key(self, signal, g):
        if not isinstance(g, dict):
            return self.field(signal, g)
        if g["bucket"] != MINUTE:
            raise Failed(f"no SQL for the bucket {g}")
        return "toStartOfMinute(Timestamp)"

    def question(self, asked):
        if asked.method == "GET":
            return self.trace_endpoint(asked)
        q = asked.body
        signal, table = q["signal"], TABLES[q["signal"]]
        if signal == "traces" and "eq" in q.get("filter", {}) and q["filter"]["eq"][0] == "trace_id":
            return self.spans_of(q["filter"]["eq"][1], q["start"], q["end"], q["limit"], ", ".join(map(self.column, RESULT_COLUMNS["traces"])))
        where = time_range(signal, q["start"], q["end"])
        condition = self.condition(signal, q["filter"]) if q.get("filter") else "1"
        if not q.get("aggs"):
            way = "ASC" if q.get("order") == "asc" else "DESC"
            by = f"toStartOfFiveMinutes(Timestamp) {way}, Timestamp {way}" if signal == "logs" else f"Timestamp {way}"
            return f"SELECT {', '.join(map(self.column, RESULT_COLUMNS[signal]))} FROM {table} WHERE {where} AND {condition} ORDER BY {by} LIMIT {q['limit']}"
        keys = [self.key(signal, g) for g in q.get("group_by", [])]
        aggs = [self.aggregate(signal, a) for a in q["aggs"]]
        if not keys:
            return f"SELECT {', '.join(aggs)} FROM {table} WHERE {where} AND {condition}"
        names = ", ".join(f"k{i}" for i in range(len(keys)))
        named = ", ".join(f"{k} AS k{i}" for i, k in enumerate(keys))
        if self.tuned and signal == "logs" and aggs == ["count()"] and q["end"] - q["start"] >= PROJECTION_MIN_RANGE:
            return self.counted(q["start"], q["end"], condition, named, names)
        return f"SELECT {named}, {', '.join(aggs)} FROM {table} WHERE {where} AND {condition} GROUP BY {names} ORDER BY {names}"

    def counted(self, start, end, condition, named, names):
        """Counts over service, severity and minute: the whole minutes from the projection, the partial ones at both ends from the rows."""
        first, last = -(-start // MINUTE) * MINUTE, end // MINUTE * MINUTE
        minutes = f"toStartOfMinute(Timestamp) >= toDateTime({first // SECOND}) AND toStartOfMinute(Timestamp) < toDateTime({last // SECOND})"
        parts = [minutes, time_range("logs", start, first), time_range("logs", last, end)]
        rows = "\nUNION ALL ".join(f"SELECT {named}, count() AS n FROM otel_logs WHERE {p} AND {condition} GROUP BY {names}" for p in parts)
        return f"SELECT {names}, sum(n) FROM ({rows}) GROUP BY {names} ORDER BY {names}"

    def spans_of(self, trace, start, end, limit, columns):
        """The spans of a trace, by the index on the trace id."""
        return f"SELECT {columns} FROM otel_traces WHERE {self.trace_is(trace)} AND {time_range('traces', start, end)} ORDER BY Timestamp LIMIT {limit}"

    def trace_endpoint(self, asked):
        """The spans and the logs of a trace in one request."""
        url = urllib.parse.urlsplit(asked.path)
        args = dict(urllib.parse.parse_qsl(url.query))
        trace, start, end = url.path.rsplit("/", 1)[1], int(args["start"]), int(args["end"])
        ids, parent = f"{self.column('TraceId')}, {self.column('SpanId')}", self.column("ParentSpanId")
        spans = self.spans_of(trace, start, end, 10_000,
                              f"'span' AS Kind, Timestamp, {ids}, {parent}, toString(SpanName), toString(SpanKind), ServiceName, Duration,"
                              " toString(StatusCode), StatusMessage, ScopeName, toString(ScopeVersion), ResourceAttributes, SpanAttributes")
        logs = (f"SELECT 'log', Timestamp, {ids}, '', toString(SeverityText), toString(SeverityNumber), ServiceName, 0, '', Body, ScopeName,"
                f" toString(ScopeVersion), ResourceAttributes, LogAttributes FROM otel_logs WHERE {self.trace_is(trace)}"
                f" AND {time_range('logs', start, end)} ORDER BY toStartOfFiveMinutes(Timestamp), Timestamp LIMIT 10000")
        return f"({spans})\nUNION ALL\n({logs})"
