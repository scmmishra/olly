#!/usr/bin/env python3
"""Estimates the bytes per row that ClickHouse would store for the corpus of `ollybench`, in the tables of the
OpenTelemetry Collector exporter. It does not run ClickHouse. It lays the rows out in the same column streams,
in the order of the table, and compresses each stream block by block with the `zstd` command line tool.

    ollybench sample --rows 1000000 --total-rows 10000000 --span-rows 2000000 | bench/ch_size.py --signal logs
    ollybench sample --signal traces --format json --rows 1000000 --total-rows 2000000 | bench/ch_size.py --signal traces

Give --total-rows and --span-rows the sizes of the benchmark. Then the sample has the same rows per second.
Logs are read as NDJSON. Spans are read as OTLP JSON, one request per line, because NDJSON lacks span fields.

Table layouts (--schema, for logs only):
  classic   ORDER BY (ServiceName, TimestampTime, Timestamp), with the column TimestampTime.
  current   the logs_table.sql of the exporter read on 2026-12-31: ORDER BY (toStartOfFiveMinutes(Timestamp),
            ServiceName, Timestamp), no TimestampTime, and 8 columns copied out of ResourceAttributes.
Spans use ORDER BY (ServiceName, SpanName, toDateTime(Timestamp), Timestamp).

Ways to cut a stream into blocks. Both are always reported:
  1MB       every 1 MiB, and at the end. This is the best case for compression.
  granule   as I understand the ClickHouse writer: also after every 8192 rows, if the block then holds at least
            64 KiB (min_compress_block_size). Not checked against a running ClickHouse.

"""

SIMPLIFICATIONS = """\
One part holds the whole sample. Real tables have several parts until merges finish.
Primary key marks, checksums and column files' own metadata are not counted.
Skip indexes and text indexes are not counted. "+25%" adds the text index overhead measured in docs/notes/clickhouse-baseline.md.
All Map values are strings, as in the exporter. Floats are printed as Python prints them.
A LowCardinality column is one dictionary per part, and ids of 1 byte (up to 256 values) or 2 bytes. The per-granule headers are left out.
A String is a varint length and the bytes in one stream. Newer ClickHouse versions can store lengths apart.
Map and Array lengths are 8-byte numbers, one per row.
Every block has a 16-byte header. ClickHouse uses 25 bytes.
Every column uses zstd at the same level. The real tables use LZ4 for the columns without a codec, which are nearly constant here.
Duration uses zstd alone, without the T64 codec.
Sparse serialization of mostly empty columns is not modelled. Those columns compress to almost nothing anyway.
The zstd command line tool stands in for the zstd inside ClickHouse, which can be another version."""

import argparse
import array
import json
import marshal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

GRANULE_ROWS = 8192
MAX_BLOCK = 1 << 20
MIN_BLOCK = 64 << 10
BLOCK_HEADER = 16
LEVELS = (1, 3)
CUTS = ("1MB", "granule")
TEXT_INDEX = 1.25
SECOND = 10**9
FIVE_MINUTES = 300 * SECOND
KINDS = ["Unspecified", "Internal", "Server", "Client", "Producer", "Consumer"]
STATUS = ["Unset", "Ok", "Error"]
# The columns that the current logs table copies out of ResourceAttributes.
COPIED = ["k8s.cluster.name", "k8s.container.name", "k8s.deployment.name", "k8s.namespace.name", "k8s.node.name",
          "k8s.pod.name", "k8s.pod.uid", "deployment.environment.name"]
LOG_SLOTS = {"ts", "service", "severity_text", "severity_number", "trace_id", "span_id", "body", "scope.name", "scope.version"}


class Origins:
    """The resource and scope of rows. Few differ, so a row holds an index."""

    def __init__(self):
        self.index = {}
        self.items = []

    def add(self, service, resource, scope_name, scope_version, scope_attrs):
        key = (service, resource, scope_name, scope_version, scope_attrs)
        if key not in self.index:
            self.index[key] = len(self.items)
            self.items.append(key)
        return self.index[key]


def text(v):
    return v if isinstance(v, str) else json.dumps(v)


def read_logs(lines, origins, users):
    """Yields (sort service, ts, row). A row is (ts, trace, span, severity text, severity number, body, attributes, origin)."""
    for line in lines:
        r = json.loads(line)
        resource, attrs = [("service.name", r["service"])], []
        for k, v in r.items():
            if k.startswith("resource."):
                resource.append((k[9:], text(v)))
            elif k not in LOG_SLOTS:
                attrs.append((k, text(v)))
                if k.endswith("user.id"):
                    users.add(v)
        origin = origins.add(r["service"], tuple(resource), r.get("scope.name", ""), r.get("scope.version", ""), ())
        yield (r["service"], r["ts"]), (r["ts"], r.get("trace_id", ""), r.get("span_id", ""), r.get("severity_text", ""),
                                        r.get("severity_number", 0), r.get("body", ""), tuple(attrs), origin)


def otlp_attrs(items):
    def value(v):
        (kind, x), = v.items()
        return x if kind == "intValue" else text(x)
    return tuple((a["key"], value(a["value"])) for a in items)


def read_spans(lines, origins, users):
    """Yields (sort key, row). A row is (ts, trace, span, parent, name, kind, duration, status, message, attributes, origin)."""
    for line in lines:
        for rs in json.loads(line)["resourceSpans"]:
            resource = otlp_attrs(rs["resource"]["attributes"])
            service = dict(resource)["service.name"]
            for ss in rs["scopeSpans"]:
                scope = ss["scope"]
                origin = origins.add(service, resource, scope["name"], scope["version"], otlp_attrs(scope["attributes"]))
                for s in ss["spans"]:
                    attrs = otlp_attrs(s["attributes"])
                    users.update(v for k, v in attrs if k.endswith("user.id"))
                    ts = int(s["startTimeUnixNano"])
                    yield (service, s["name"], ts), (ts, s["traceId"], s["spanId"], s["parentSpanId"], s["name"], KINDS[s["kind"]],
                                                     int(s["endTimeUnixNano"]) - ts, STATUS[s["status"]["code"]], s["status"]["message"], attrs, origin)


# ---- streams: a stream is a list of byte strings, one per granule ----

def granules(rows):
    for i in range(0, len(rows), GRANULE_ROWS):
        yield rows[i:i + GRANULE_ROWS]


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


VARINTS = [varint(n) for n in range(1 << 14)]


def strings(values):
    out = []
    for v in values:
        b = v.encode()
        out.append(VARINTS[len(b)] if len(b) < len(VARINTS) else varint(len(b)))
        out.append(b)
    return b"".join(out)


def numbers(code, values):
    return array.array(code, values).tobytes()


class Dictionary:
    """A LowCardinality column: ids per granule, and one dictionary."""

    def __init__(self):
        self.ids = {}
        self.granules = []

    def add(self, values):
        self.granules.append([self.ids.setdefault(v, len(self.ids)) for v in values])

    def streams(self):
        if len(self.ids) > 65536:
            raise SystemExit("ch_size.py: a LowCardinality column has more than 65536 values")
        code = "B" if len(self.ids) <= 256 else "H"
        return [[strings(self.ids)], [numbers(code, g) for g in self.granules]]


def low_cardinality(get):
    def build(rows):
        d = Dictionary()
        for part in granules(rows):
            d.add([get(marshal.loads(r)) for r in part])
        return d.streams()
    return build


def string(get):
    return lambda rows: [[strings([get(marshal.loads(r)) for r in part]) for part in granules(rows)]]


def number(code, get):
    return lambda rows: [[numbers(code, [get(marshal.loads(r)) for r in part]) for part in granules(rows)]]


def attributes(get):
    """Map(LowCardinality(String), String): lengths, key ids with their dictionary, and values."""
    def build(rows):
        sizes, values, keys = [], [], Dictionary()
        for part in granules(rows):
            maps = [get(marshal.loads(r)) for r in part]
            sizes.append(numbers("Q", [len(m) for m in maps]))
            keys.add([k for m in maps for k, _ in m])
            values.append(strings([v for m in maps for _, v in m]))
        return [sizes, *keys.streams(), values]
    return build


def log_columns(origins, schema):
    o = origins.items
    columns = {
        "Timestamp": number("q", lambda r: r[0]),
        "TraceId": string(lambda r: r[1]),
        "SpanId": string(lambda r: r[2]),
        "TraceFlags": number("B", lambda r: 0),
        "SeverityText": low_cardinality(lambda r: r[3]),
        "SeverityNumber": number("B", lambda r: r[4]),
        "ServiceName": low_cardinality(lambda r: o[r[7]][0]),
        "Body": string(lambda r: r[5]),
        "ResourceSchemaUrl": low_cardinality(lambda r: ""),
        "ResourceAttributes": attributes(lambda r: o[r[7]][1]),
        "ScopeSchemaUrl": low_cardinality(lambda r: ""),
        "ScopeName": string(lambda r: o[r[7]][2]),
        "ScopeVersion": low_cardinality(lambda r: o[r[7]][3]),
        "ScopeAttributes": attributes(lambda r: o[r[7]][4]),
        "LogAttributes": attributes(lambda r: r[6]),
    }
    if schema == "classic":
        columns["TimestampTime"] = number("I", lambda r: r[0] // SECOND)
    else:
        columns["EventName"] = string(lambda r: "")
        for key in COPIED:
            columns["copy of " + key] = low_cardinality(lambda r, key=key: dict(o[r[7]][1]).get(key, ""))
    return columns


def span_columns(origins):
    o = origins.items
    return {
        "Timestamp": number("q", lambda r: r[0]),
        "TraceId": string(lambda r: r[1]),
        "SpanId": string(lambda r: r[2]),
        "ParentSpanId": string(lambda r: r[3]),
        "TraceState": string(lambda r: ""),
        "SpanName": low_cardinality(lambda r: r[4]),
        "SpanKind": low_cardinality(lambda r: r[5]),
        "ServiceName": low_cardinality(lambda r: o[r[10]][0]),
        "ResourceAttributes": attributes(lambda r: o[r[10]][1]),
        "ScopeName": string(lambda r: o[r[10]][2]),
        "ScopeVersion": string(lambda r: o[r[10]][3]),
        "ScopeAttributes": attributes(lambda r: o[r[10]][4]),
        "SpanAttributes": attributes(lambda r: r[9]),
        "Duration": number("Q", lambda r: r[6]),
        "StatusCode": low_cardinality(lambda r: r[7]),
        "StatusMessage": string(lambda r: r[8]),
        # The corpus has no events and no links, so only their lengths are stored.
        "Events": number("Q", lambda r: 0),
        "Links": number("Q", lambda r: 0),
    }


# ---- compression ----

def blocks(stream, cut):
    pending = bytearray()
    for granule in stream:
        pending += granule
        while len(pending) >= MAX_BLOCK:
            yield bytes(pending[:MAX_BLOCK])
            del pending[:MAX_BLOCK]
        if cut == "granule" and len(pending) >= MIN_BLOCK:
            yield bytes(pending)
            pending.clear()
    if pending:
        yield bytes(pending)


def delta(block):
    """The Delta(8) codec: the first value, then differences."""
    v = array.array("q", block)
    return array.array("q", [v[0], *(b - a for a, b in zip(v, v[1:]))]).tobytes()


def packed_size(zstd, block, level):
    cmd = [zstd, "-q", f"-{level}", "--single-thread", "--no-check", f"--stream-size={len(block)}", "-c"]
    return len(subprocess.run(cmd, input=block, stdout=subprocess.PIPE, check=True).stdout) + BLOCK_HEADER


def measure(name, streams, zstd, pool):
    """Returns {"raw": bytes, (cut, level): bytes} of a column."""
    sizes = {"raw": sum(len(g) for s in streams for g in s)}
    for cut in CUTS:
        cut_blocks = [b for s in streams for b in blocks(s, cut)]
        if name == "Timestamp":
            cut_blocks = [delta(b) for b in cut_blocks]
        for level in LEVELS:
            sizes[cut, level] = sum(pool.map(lambda b: packed_size(zstd, b, level), cut_blocks))
    return sizes


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--signal", choices=["logs", "traces"], default="logs")
    p.add_argument("--schema", choices=["classic", "current"], default="classic", help="layout of the logs table")
    p.add_argument("--zstd", default="/opt/homebrew/bin/zstd")
    p.add_argument("--jobs", type=int, default=4, help="zstd processes at the same time")
    opts = p.parse_args()

    origins, users, keyed, input_bytes = Origins(), set(), [], 0

    def lines():
        nonlocal input_bytes
        for line in sys.stdin.buffer:
            input_bytes += len(line)
            yield line

    if opts.signal == "traces":
        for (service, name, ts), row in read_spans(lines(), origins, users):
            keyed.append((service, name, ts, marshal.dumps(row)))
        columns = span_columns(origins)
        layout = "otel_traces, ORDER BY (ServiceName, SpanName, toDateTime(Timestamp), Timestamp)"
    else:
        for (service, ts), row in read_logs(lines(), origins, users):
            first = (service, ts) if opts.schema == "classic" else (ts // FIVE_MINUTES, service, ts)
            keyed.append((*first, marshal.dumps(row)))
        columns = log_columns(origins, opts.schema)
        order = "(ServiceName, TimestampTime, Timestamp)" if opts.schema == "classic" else "(toStartOfFiveMinutes(Timestamp), ServiceName, Timestamp)"
        layout = f"otel_logs, {opts.schema} schema, ORDER BY {order}"
    if not keyed:
        raise SystemExit("ch_size.py: no rows on standard input")
    keyed.sort()
    rows = [k[-1] for k in keyed]
    del keyed

    variants = [(cut, level) for cut in CUTS for level in LEVELS]
    total = dict.fromkeys(["raw", *variants], 0)
    n = len(rows)
    print(f"## ClickHouse size estimate: {layout}\n")
    print(f"{n:,} rows. Input text {input_bytes / n:.1f} bytes per row. {len(users):,} distinct user ids in attributes. All numbers are bytes per row.\n")
    print("| column | raw | " + " | ".join(f"{cut} blocks, zstd -{level}" for cut, level in variants) + " |")
    print("|" + "---|" * (len(variants) + 2))

    def line(name, sizes, factor=1.0):
        print(f"| {name} | " + " | ".join(f"{sizes[k] * factor / n:.2f}" for k in total) + " |", flush=True)

    with ThreadPoolExecutor(opts.jobs) as pool:
        for name, build in columns.items():
            sizes = measure(name, build(rows), opts.zstd, pool)
            for k in total:
                total[k] += sizes[k]
            line(name, sizes)
    line("**total, data only**", total)
    print("| **total +25%** | - | " + " | ".join(f"{total[k] * TEXT_INDEX / n:.2f}" for k in variants) + " |")
    print("\nSimplifications:\n")
    print("\n".join("- " + s for s in SIMPLIFICATIONS.splitlines()))


if __name__ == "__main__":
    main()
