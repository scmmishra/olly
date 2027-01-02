"""End-to-end checks invoked by smoke.sh against the real `olly` binary."""
import gzip
import http.client
import json
import math
import struct
import sys
import time

TRACE_HEX = "11223344556677889900aabbccddeeff"
SPAN_HEX = "0102030405060708"
CHECKOUT_ROWS = 4500
AUTH_ROWS = 40
BATCH = 500
AUTH_MSG = "auth-span"


def _varint(n):
    out = bytearray()
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _tag(field, wire):
    return _varint((field << 3) | wire)


def _bytes(field, b):
    return _tag(field, 2) + _varint(len(b)) + b


def _str(field, s):
    return _bytes(field, s.encode("utf-8"))


def _fixed64(field, v):
    return _tag(field, 1) + struct.pack("<Q", v & 0xFFFFFFFFFFFFFFFF)


def _msg(field, payload):
    return _bytes(field, payload)


def _kv_str(field, k, v):
    return _msg(field, _str(1, k) + _msg(2, _str(1, v)))


def _kv_int(field, k, v):
    return _msg(field, _str(1, k) + _msg(2, _tag(3, 0) + _varint(v)))


def encode_logs_proto(service, ts, body, trace_id, span_id, attr_key, attr_val):
    log_rec = (
        _fixed64(1, ts)
        + _tag(2, 0) + _varint(9)
        + _str(3, "INFO")
        + _msg(5, _str(1, body))
        + _kv_int(6, attr_key, attr_val)
        + _bytes(9, trace_id)
        + _bytes(10, span_id)
    )
    resource = _msg(1, _kv_str(1, "service.name", service))
    scope = _msg(2, _msg(2, log_rec))
    return _msg(1, resource + scope)


def encode_traces_proto(service, name, start_ns, end_ns, trace_id, span_id, msg):
    span = (
        _bytes(1, trace_id)
        + _bytes(2, span_id)
        + _str(5, name)
        + _tag(6, 0) + _varint(2)
        + _fixed64(7, start_ns)
        + _fixed64(8, end_ns)
        + _msg(15, _str(2, msg) + _tag(3, 0) + _varint(1))
    )
    resource = _msg(1, _kv_str(1, "service.name", service))
    scope = _msg(2, _msg(2, span))
    return _msg(1, resource + scope)


def call(port, method, path, body=None, headers=None, timeout=30):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        res = conn.getresponse()
        return res.status, res.read()
    finally:
        conn.close()


def post_json(port, path, obj):
    return call(port, "POST", path, json.dumps(obj).encode("utf-8"), {"Content-Type": "application/json"})


def rank_of(q, n):
    return min(max(math.ceil(q * n), 1), n)


def checkout_dur(i):
    return 1000 + (i * 37) % 100000


def auth_dur(i):
    return 500 + i * 111


def check_proto_gzip(port):
    now = time.time_ns()
    trace_bytes = bytes.fromhex(TRACE_HEX)
    span_bytes = bytes.fromhex(SPAN_HEX)

    # 1. Gzipped OTLP JSON logs.
    otlp_json = json.dumps({"resourceLogs": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "gw-gzip"}}]},
        "scopeLogs": [{"logRecords": [{
            "timeUnixNano": str(now),
            "severityNumber": 9,
            "severityText": "INFO",
            "body": {"stringValue": "gzipped proto check"},
            "traceId": TRACE_HEX,
            "spanId": SPAN_HEX,
        }]}],
    }]}).encode("utf-8")
    st, body = call(port, "POST", "/v1/logs", gzip.compress(otlp_json), {
        "Content-Type": "application/json",
        "Content-Encoding": "gzip",
    })
    assert st == 200 and json.loads(body) == {}, (st, body)

    # 2. OTLP protobuf logs.
    pb_logs = encode_logs_proto("gw-proto", now + 1, "protobuf log line", trace_bytes, span_bytes, "proto_tag", 99)
    st, body = call(port, "POST", "/v1/logs", pb_logs, {"Content-Type": "application/x-protobuf"})
    assert st == 200 and body == b"", (st, body)

    # 3. OTLP protobuf traces.
    pb_traces = encode_traces_proto("gw-proto", "PROTO /op", now, now + 12345, trace_bytes, span_bytes, "ok")
    st, body = call(port, "POST", "/v1/traces", pb_traces, {"Content-Type": "application/x-protobuf"})
    assert st == 200 and body == b"", (st, body)

    # Verify /query and /trace/{id}.
    st, body = post_json(port, "/query", {
        "signal": "logs",
        "filter": {"eq": ["proto_tag", 99]},
    })
    assert st == 200, (st, body)
    rows = json.loads(body)["rows"]
    assert len(rows) == 1 and rows[0]["body"] == "protobuf log line" and rows[0]["service"] == "gw-proto", rows

    st, body = post_json(port, "/query", {
        "signal": "logs",
        "filter": {"eq": ["service", "gw-gzip"]},
    })
    assert st == 200, (st, body)
    rows = json.loads(body)["rows"]
    assert len(rows) == 1 and rows[0]["body"] == "gzipped proto check", rows

    st, body = call(port, "GET", f"/trace/{TRACE_HEX}")
    assert st == 200, (st, body)
    tr = json.loads(body)
    assert len(tr["spans"]) == 1 and tr["spans"][0]["duration"] == 12345 and tr["spans"][0]["name"] == "PROTO /op", tr
    assert sorted(r["body"] for r in tr["logs"]) == ["gzipped proto check", "protobuf log line"], tr
    print("ok: OTLP protobuf and gzipped JSON ingest round-trip through /query and /trace")


def check_http_contracts(port):
    # count_distinct over logs.
    st, body = post_json(port, "/query", {
        "signal": "logs",
        "aggs": [{"fn": "count_distinct", "field": "service"}],
    })
    assert st == 200, (st, body)
    distinct = json.loads(body)["groups"][0]["values"][0]
    assert distinct >= 4, distinct

    # Time-bucketed group_by.
    st, body = post_json(port, "/query", {
        "signal": "logs",
        "group_by": [{"bucket": 1000}],
        "aggs": [{"fn": "count"}],
    })
    assert st == 200, (st, body)
    groups = json.loads(body)["groups"]
    assert len(groups) > 0 and all(len(g["key"]) == 1 and isinstance(g["key"][0], int) for g in groups), groups

    # Memory limit rejection.
    st, body = post_json(port, "/query", {
        "signal": "logs",
        "group_by": ["body"],
        "aggs": [{"fn": "count"}],
        "max_memory_bytes": 1,
    })
    assert st == 422 and json.loads(body)["error"]["code"] == "memory_exceeded", (st, body)

    # Cancel endpoint contracts.
    st, body = call(port, "POST", "/query/123/cancel")
    assert st == 202 and body == b"", (st, body)
    st, body = call(port, "POST", "/query/0/cancel")
    assert st == 400 and json.loads(body)["error"]["code"] == "bad_query", (st, body)
    print("ok: HTTP contracts (count_distinct, bucket, 422 memory_exceeded, cancel)")


def _send_trace_batch(port, spans):
    payload = json.dumps({"resourceSpans": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": spans[0][0]}}]},
        "scopeSpans": [{"spans": [
            {
                "traceId": f"{idx + 1:032x}",
                "spanId": f"{idx + 1:016x}",
                "name": name,
                "kind": 2,
                "startTimeUnixNano": str(start_ns),
                "endTimeUnixNano": str(start_ns + dur),
                "status": {"code": 1, "message": msg},
                "attributes": [{"key": "pad", "value": {"stringValue": f"{idx:06d}" + (f"{(idx * 2654435761) & 0xFFFFFFFF:08x}" * 30)}}] if idx < CHECKOUT_ROWS else [],
            }
            for _svc, idx, name, start_ns, dur, msg in spans
        ]}],
    }]}).encode("utf-8")
    for _ in range(200):
        st, body = call(port, "POST", "/v1/traces", payload, {"Content-Type": "application/json"})
        if st == 200:
            assert json.loads(body) == {}, body
            return
        if st == 429:
            time.sleep(0.02)
            continue
        raise SystemExit(f"traces-send failed: {st} {body}")
    raise SystemExit("traces-send stayed busy")


def traces_send(port, now):
    for start in range(0, CHECKOUT_ROWS, BATCH):
        end = min(start + BATCH, CHECKOUT_ROWS)
        spans = [(i, "POST /pay", now + i * 10, checkout_dur(i), "ok") for i in range(start, end)]
        batch = [("checkout", *s) for s in spans]
        _send_trace_batch(port, batch)
    auth_batch = [("auth", CHECKOUT_ROWS + i, "GET /me", now + i * 10, auth_dur(i), AUTH_MSG) for i in range(AUTH_ROWS)]
    _send_trace_batch(port, auth_batch)

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        st, body = call(port, "GET", "/stats")
        assert st == 200, (st, body)
        stats = json.loads(body)
        if stats["segment_rows"] >= 2500:
            print(f"ok: sent {CHECKOUT_ROWS + AUTH_ROWS} traces, flushed segment_rows={stats['segment_rows']}")
            return
        time.sleep(0.05)
    raise SystemExit(f"traces did not flush in time: {stats}")


def traces_check(port):
    st, body = post_json(port, "/query", {
        "signal": "traces",
        "group_by": ["service"],
        "aggs": [
            {"fn": "count"},
            {"fn": "avg", "field": "duration"},
            {"fn": "min", "field": "duration"},
            {"fn": "max", "field": "duration"},
            {"fn": "sum", "field": "duration"},
            {"fn": "quantile", "field": "duration", "q": 0.5},
            {"fn": "quantile", "field": "duration", "q": 0.99},
        ],
        "max_memory_bytes": 67108864,
    })
    assert st == 200, (st, body)
    by_svc = {g["key"][0]: g["values"] for g in json.loads(body)["groups"]}

    for svc, durs, exact in [
        ("checkout", sorted(checkout_dur(i) for i in range(CHECKOUT_ROWS)), False),
        ("auth", sorted(auth_dur(i) for i in range(AUTH_ROWS)), True),
    ]:
        assert svc in by_svc, by_svc.keys()
        cnt, avg, lo, hi, total, p50, p99 = by_svc[svc]
        want_cnt = len(durs)
        want_sum = sum(durs)
        want_avg = want_sum / want_cnt
        want_p50 = durs[rank_of(0.5, want_cnt) - 1]
        want_p99 = durs[rank_of(0.99, want_cnt) - 1]
        assert cnt == want_cnt, (svc, cnt, want_cnt)
        assert lo == durs[0], (svc, lo, durs[0])
        assert hi == durs[-1], (svc, hi, durs[-1])
        assert total == want_sum, (svc, total, want_sum)
        assert abs(avg - want_avg) <= 1e-6 * max(1.0, abs(want_avg)), (svc, avg, want_avg)
        if exact:
            assert p50 == want_p50 and p99 == want_p99, (svc, (p50, p99), (want_p50, want_p99))
        else:
            assert abs(p50 - want_p50) / want_p50 <= 0.01, (svc, p50, want_p50)
            assert abs(p99 - want_p99) / want_p99 <= 0.01, (svc, p99, want_p99)
    print("ok: flushed DurTable trace duration aggregations verified")


def main():
    cmd, port = sys.argv[1], int(sys.argv[2])
    if cmd == "proto-gzip":
        check_proto_gzip(port)
    elif cmd == "http-contracts":
        check_http_contracts(port)
    elif cmd == "traces-send":
        traces_send(port, int(sys.argv[3]))
    elif cmd == "traces-check":
        traces_check(port)
    else:
        raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
