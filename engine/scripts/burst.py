"""Load for the kill -9 step of smoke.sh.

burst.py send PORT ROUND FILE   posts batches until the server goes away, and appends the id of every
                                acknowledged batch to FILE
burst.py verify PORT FILE       requires every row of every batch in FILE exactly once
"""
import http.client
import json
import sys
import threading
import time

THREADS = 8
ROWS = 50
PAGE = 5000


def send(port, round_no, path):
    acked, lock = [], threading.Lock()

    def worker(w):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        n = 0
        while True:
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
                return
            if answer.status == 200:
                with lock:
                    acked.append(batch)
            elif answer.status == 429:
                time.sleep(0.05)
            else:
                raise SystemExit(f"unexpected status {answer.status}")

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if not acked:
        raise SystemExit("no batch was acknowledged")
    with open(path, "a") as f:
        f.writelines(b + "\n" for b in acked)


def verify(port, path):
    acked = set(open(path).read().split())
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    seen, cursor, total = {}, None, 0
    while True:
        q = {"signal": "logs", "filter": {"exists": "burst"}, "order": "asc", "limit": PAGE,
             "max_memory_bytes": 268435456}  # the servers of smoke.sh have a tiny default budget
        if cursor:
            q["cursor"] = cursor
        conn.request("POST", "/query", json.dumps(q))
        answer = conn.getresponse()
        page = json.loads(answer.read())
        if answer.status != 200:
            raise SystemExit(f"query failed: {page}")
        for r in page["rows"]:
            a = r["attributes"]
            if r["body"] != f"burst {a['burst']} row {a['row']}":
                raise SystemExit(f"damaged row: {r}")
            seen.setdefault(a["burst"], []).append(a["row"])
            total += 1
        cursor = page.get("next_cursor")
        if not cursor:
            break
    lost = [b for b in acked if sorted(seen.get(b, [])) != list(range(ROWS))]
    # A batch without an answer may be there, but only whole.
    torn = [b for b in seen if b not in acked and sorted(seen[b]) != list(range(ROWS))]
    if lost or torn:
        raise SystemExit(f"{len(lost)} of {len(acked)} acknowledged batches are wrong, {len(torn)} others are torn")
    print(f"ok: {len(acked)} acknowledged batches present, {total} rows, {len(seen) - len(acked)} unacknowledged")


if sys.argv[1] == "send":
    send(int(sys.argv[2]), sys.argv[3], sys.argv[4])
else:
    verify(int(sys.argv[2]), sys.argv[3])
