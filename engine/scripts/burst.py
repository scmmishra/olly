"""Load and verification for the kill -9 step of smoke.sh.

burst.py send PORT ROUND FILE   posts log and trace batches while querying concurrently until the server
                                goes away, and appends `L <batch>` / `T <batch>` for every acked batch to FILE
burst.py verify PORT FILE       requires every row of every batch in FILE exactly once and verifies
                                body-search count and trace duration aggregations
"""
import http.client
import json
import math
import sys
import threading
import time

LOG_THREADS = 8
TRACE_THREADS = 2
ROWS = 50
PAGE = 5000
QUERY_MEM = 268435456  # the servers of smoke.sh have a tiny default budget


def rank_of(q, n):
    return min(max(math.ceil(q * n), 1), n)


def trace_dur(i, n):
    return 1000 + (i * 37 + n * 13) % 50000


def send(port, round_no, path):
    acked_logs, acked_traces, reader_errors = [], [], []
    lock = threading.Lock()
    stop = threading.Event()

    def log_worker(w):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        n = 0
        while not stop.is_set():
            batch = f"{round_no}-{w}-{n}"
            n += 1
            now = time.time_ns()
            rows = [{"ts": now + i, "message": f"burst {batch} row {i}", "pad": f"{batch}-{i}" * 8,
                     "service": f"w{w}", "burst": batch, "row": i} for i in range(ROWS)]
            body = "\n".join(map(json.dumps, rows))
            try:
                conn.request("POST", "/v1/ndjson", body)
                answer = conn.getresponse()
                answer.read()
            except (OSError, http.client.HTTPException):
                stop.set()
                return
            if answer.status == 200:
                with lock:
                    acked_logs.append(batch)
            elif answer.status == 429:
                time.sleep(0.05)
            else:
                raise SystemExit(f"unexpected log status {answer.status}")

    def trace_worker(w):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        n = 0
        while not stop.is_set():
            batch = f"t{round_no}-{w}-{n}"
            n += 1
            now = time.time_ns()
            spans = []
            for i in range(ROWS):
                dur = trace_dur(i, n)
                spans.append({
                    "traceId": f"{int(round_no):04x}{w:04x}{n:016x}{i:08x}",
                    "spanId": f"{w:04x}{n:08x}{i:04x}",
                    "name": f"op-{i % 3}",
                    "kind": 2,
                    "startTimeUnixNano": str(now + i),
                    "endTimeUnixNano": str(now + i + dur),
                    "attributes": [
                        {"key": "burst", "value": {"stringValue": batch}},
                        {"key": "row", "value": {"intValue": str(i)}},
                    ],
                })
            body = json.dumps({"resourceSpans": [{
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": f"tr-w{w}"}}]},
                "scopeSpans": [{"spans": spans}],
            }]})
            try:
                conn.request("POST", "/v1/traces", body, {"Content-Type": "application/json"})
                answer = conn.getresponse()
                answer.read()
            except (OSError, http.client.HTTPException):
                stop.set()
                return
            if answer.status == 200:
                with lock:
                    acked_traces.append(batch)
            elif answer.status == 429:
                time.sleep(0.05)
            else:
                raise SystemExit(f"unexpected trace status {answer.status}")

    def reader():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        queries = [
            {"signal": "logs", "filter": {"contains": ["body", "burst"]}, "aggs": [{"fn": "count"}], "max_memory_bytes": 67108864},
            {"signal": "traces", "group_by": ["service"], "aggs": [{"fn": "count"}, {"fn": "quantile", "field": "duration", "q": 0.99}], "max_memory_bytes": 67108864},
        ]
        idx = 0
        while not stop.is_set():
            try:
                conn.request("POST", "/query", json.dumps(queries[idx % len(queries)]), {"Content-Type": "application/json"})
                answer = conn.getresponse()
                raw = answer.read()
            except (OSError, http.client.HTTPException):
                return
            if answer.status != 200:
                with lock:
                    reader_errors.append(f"status {answer.status}: {raw[:200]}")
                return
            try:
                json.loads(raw)
            except Exception as e:
                with lock:
                    reader_errors.append(f"bad json: {e}")
                return
            idx += 1

    threads = [threading.Thread(target=log_worker, args=(w,)) for w in range(LOG_THREADS)]
    threads += [threading.Thread(target=trace_worker, args=(w,)) for w in range(TRACE_THREADS)]
    threads += [threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if reader_errors:
        raise SystemExit(f"concurrent reader failed: {reader_errors[0]}")
    if not acked_logs or not acked_traces:
        raise SystemExit(f"missing acked batches: logs={len(acked_logs)}, traces={len(acked_traces)}")
    with open(path, "a") as f:
        f.writelines(f"L {b}\n" for b in acked_logs)
        f.writelines(f"T {b}\n" for b in acked_traces)


def _query(conn, q):
    conn.request("POST", "/query", json.dumps(q), {"Content-Type": "application/json"})
    answer = conn.getresponse()
    raw = answer.read()
    if answer.status != 200:
        raise SystemExit(f"query failed ({answer.status}): {raw}")
    return json.loads(raw)


def verify(port, path):
    acked_logs, acked_traces = set(), set()
    for line in open(path):
        parts = line.split()
        if len(parts) == 2 and parts[0] == "L":
            acked_logs.add(parts[1])
        elif len(parts) == 2 and parts[0] == "T":
            acked_traces.add(parts[1])
        elif len(parts) == 1:
            acked_logs.add(parts[0])

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)

    # Verify all logs via cursor paging.
    seen_logs, cursor, total_logs = {}, None, 0
    log_svcs = {}
    row7_total, row7_by_svc = 0, {}
    burst_total, burst_by_svc = 0, {}
    while True:
        q = {"signal": "logs", "filter": {"exists": "burst"}, "order": "asc", "limit": PAGE,
             "max_memory_bytes": QUERY_MEM}
        if cursor:
            q["cursor"] = cursor
        page = _query(conn, q)
        for r in page["rows"]:
            a = r["attributes"]
            body = r["body"]
            if body != f"burst {a['burst']} row {a['row']}":
                raise SystemExit(f"damaged log row: {r}")
            svc = r["service"]
            log_svcs[svc] = log_svcs.get(svc, 0) + 1
            if "row 7" in body:
                row7_total += 1
                row7_by_svc[svc] = row7_by_svc.get(svc, 0) + 1
            if "burst" in body.lower():
                burst_total += 1
                burst_by_svc[svc] = burst_by_svc.get(svc, 0) + 1
            seen_logs.setdefault(a["burst"], []).append(a["row"])
            total_logs += 1
        cursor = page.get("next_cursor")
        if not cursor:
            break
    lost = [b for b in acked_logs if sorted(seen_logs.get(b, [])) != list(range(ROWS))]
    torn = [b for b in seen_logs if b not in acked_logs and sorted(seen_logs[b]) != list(range(ROWS))]
    if lost or torn:
        raise SystemExit(f"{len(lost)} of {len(acked_logs)} acked log batches are wrong, {len(torn)} others are torn")

    # Verify all traces via cursor paging.
    seen_traces, cursor, total_traces = {}, None, 0
    tr_durs = {}
    while True:
        q = {"signal": "traces", "filter": {"exists": "burst"}, "order": "asc", "limit": PAGE,
             "max_memory_bytes": QUERY_MEM}
        if cursor:
            q["cursor"] = cursor
        page = _query(conn, q)
        for r in page["rows"]:
            a = r["attributes"]
            batch = a["burst"]
            seen_traces.setdefault(batch, []).append(a["row"])
            tr_durs.setdefault(r["service"], []).append(r["duration"])
            total_traces += 1
        cursor = page.get("next_cursor")
        if not cursor:
            break
    lost_t = [b for b in acked_traces if sorted(seen_traces.get(b, [])) != list(range(ROWS))]
    torn_t = [b for b in seen_traces if b not in acked_traces and sorted(seen_traces[b]) != list(range(ROWS))]
    if lost_t or torn_t:
        raise SystemExit(f"{len(lost_t)} of {len(acked_traces)} acked trace batches are wrong, {len(torn_t)} others are torn")

    # Verify post-crash body-search counts (count_streams path across multi-row-group segments).
    for label, flt, want_total, want_by_svc in [
        ("contains row 7", {"contains": ["body", "row 7"]}, row7_total, row7_by_svc),
        ("icontains BURST", {"icontains": ["body", "BURST"]}, burst_total, burst_by_svc),
        ("token burst", {"token": ["body", "burst"]}, burst_total, burst_by_svc),
    ]:
        got = _query(conn, {"signal": "logs", "filter": flt, "aggs": [{"fn": "count"}], "max_memory_bytes": QUERY_MEM})["groups"][0]["values"][0]
        if got != want_total:
            raise SystemExit(f"{label}: got {got}, want {want_total}")
        grouped = _query(conn, {"signal": "logs", "filter": flt, "group_by": ["service"], "aggs": [{"fn": "count"}], "max_memory_bytes": QUERY_MEM})["groups"]
        got_by_svc = {g["key"][0]: g["values"][0] for g in grouped}
        if got_by_svc != want_by_svc:
            raise SystemExit(f"{label} by service: got {got_by_svc}, want {want_by_svc}")

    distinct_svcs = _query(conn, {"signal": "logs", "filter": {"exists": "burst"}, "aggs": [{"fn": "count_distinct", "field": "service"}], "max_memory_bytes": QUERY_MEM})["groups"][0]["values"][0]
    if distinct_svcs != len(log_svcs):
        raise SystemExit(f"count_distinct service: got {distinct_svcs}, want {len(log_svcs)}")

    # Verify post-crash trace duration aggregations (core-field filter hits DurTable).
    tr_aggs = _query(conn, {
        "signal": "traces",
        "filter": {"or": [{"eq": ["service", f"tr-w{w}"]} for w in range(TRACE_THREADS)]},
        "group_by": ["service"],
        "aggs": [
            {"fn": "count"},
            {"fn": "sum", "field": "duration"},
            {"fn": "min", "field": "duration"},
            {"fn": "max", "field": "duration"},
            {"fn": "quantile", "field": "duration", "q": 0.99},
        ],
        "max_memory_bytes": QUERY_MEM,
    })["groups"]
    got_tr = {g["key"][0]: g["values"] for g in tr_aggs}
    if set(got_tr) != set(tr_durs):
        raise SystemExit(f"trace agg services: got {set(got_tr)}, want {set(tr_durs)}")
    for svc, durs in tr_durs.items():
        durs.sort()
        cnt, total, lo, hi, p99 = got_tr[svc]
        want_cnt = len(durs)
        want_p99 = durs[rank_of(0.99, want_cnt) - 1]
        if (cnt, total, lo, hi) != (want_cnt, sum(durs), durs[0], durs[-1]):
            raise SystemExit(f"trace agg {svc}: got {(cnt, total, lo, hi)}, want {(want_cnt, sum(durs), durs[0], durs[-1])}")
        if want_cnt <= 4096:
            if p99 != want_p99:
                raise SystemExit(f"trace exact p99 {svc}: got {p99}, want {want_p99}")
        elif abs(p99 - want_p99) / want_p99 > 0.01:
            raise SystemExit(f"trace approx p99 {svc}: got {p99}, want {want_p99}")

    print(
        f"ok: {len(acked_logs)} log batches ({total_logs} rows, {len(seen_logs) - len(acked_logs)} unacked), "
        f"{len(acked_traces)} trace batches ({total_traces} spans, {len(seen_traces) - len(acked_traces)} unacked), "
        f"body counts and trace aggs verified"
    )


if sys.argv[1] == "send":
    send(int(sys.argv[2]), sys.argv[3], sys.argv[4])
else:
    verify(int(sys.argv[2]), sys.argv[3])
