"""Kills a real olly server again and again and checks that no acknowledged row is lost or damaged.

  blood build -o build/olly && python3 scripts/crash_test.py --server build/olly --data-dir build/scratch/crash --iterations 60 --seed 1

First it checks some documented answers once. Then three phases follow, each with its own directory below --data-dir that lives across all its iterations:
  main       SIGKILL or SIGTERM during ingest, flushes, disk-ceiling rejects and recovery itself.
             Every acknowledged batch must stay complete for the rest of the phase.
  retention  a short --retention. Rows expire, so only rows that must still be alive are required.
  evict      a small --max-disk-bytes with eviction. Rows vanish, so only their correctness is checked.

Prints one JSON summary. Exits with 1 when a failure count is not zero. The random choices of an
iteration come from "<seed>/<phase>/<iteration>"; thread timing is not reproducible. The directory as
it was before the failing restart is kept below --evidence.
"""
import argparse
import collections
import hashlib
import http.client
import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time

from olly_server import Client, HttpStatus, NotReady, Server, disk_bytes

MB = 1 << 20
SECOND = 10**9
WRITERS = 6
READERS = 2
MAX_BATCH = 2000
ROWS_PER_ITERATION = 80_000
PAGE = 5000
WAL_HEADER_BYTES = 28
READY_LIMIT = 30
RETENTION_SECONDS = 3
EVICT_CEILING = 6 * MB
MAX_DIR_BYTES = 2000 * MB
MAX_EVIDENCE_BYTES = 500 * MB
# Statuses that API.md documents for a query under load. 500 is never fine.
QUERY_REFUSALS = {408, 422, 503}
WORDS = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike".split()
FAILURES = ["lost_rows", "duplicate_rows", "corrupt_rows", "phantom_rows", "torn_batches", "expired_rows",
            "failed_restarts", "unexpected_statuses", "connection_errors", "bad_exits", "integrity_errors",
            "leftover_files", "server_messages", "sequence_errors", "unreclaimed", "contract"]


def checksum(bid, idx, ts, pad):
    return hashlib.blake2b(f"{bid}|{idx}|{ts}|{pad}".encode(), digest_size=8).hexdigest()


def body_of(bid, idx, ts, pad):
    return f"batch {bid} row {idx} chk={checksum(bid, idx, ts, pad)}"


def row_problem(r):
    """Why a returned row is not one that was sent, or None."""
    a = r["attributes"]
    try:
        want = body_of(a["bid"], a["idx"], r["ts"], a["pad"])
    except KeyError as e:
        return f"no attribute {e}"
    return None if r.get("body") == want and r.get("service") == a["bid"].split("-")[2] else f"want {want!r}"


class Phase:
    def __init__(self, name, args, totals, failures):
        self.name = name
        self.args = args
        self.totals = totals
        self.failures = failures
        self.root = os.path.join(args.data_dir, name)
        self.data = os.path.join(self.root, "data")
        self.snapshot = os.path.join(self.root, "before-restart")
        os.makedirs(self.root)
        self.lock = threading.Lock()
        self.size = {}      # every batch ever sent -> rows
        self.min_ts = {}    # every batch ever sent -> smallest ts
        self.acked = set()  # must be complete
        self.unknown = set()
        self.absent = set()  # refused, or found missing after a crash: must never appear
        self.reported = set()
        self.first_seq = {}
        self.known_corrupt = set()
        self.iteration = 0
        self.incarnation = 0

    # ---- bookkeeping ----

    def fail(self, kind, count, detail):
        with self.lock:
            self.totals[kind] += count
            seed = f"{self.args.seed}/{self.name}/{self.iteration}"
            self.failures.append({"kind": kind, "count": count, "seed": seed, "detail": detail})
            print(f"FAIL {seed} {kind} x{count}: {detail}", file=sys.stderr, flush=True)

    def flags(self, rng):
        """The flags of the next server, and whether it may refuse writes for lack of space."""
        # A small ceiling refuses writes. Merging segments needs a large one.
        memory = rng.choice([2, 8, 16, 128, 256]) * MB
        flags = ["--max-memory-bytes", memory]
        if self.name == "retention":
            return flags + ["--retention", RETENTION_SECONDS]
        if self.name == "evict":
            return flags + ["--max-disk-bytes", EVICT_CEILING]
        if rng.random() < 0.25:
            ceiling = disk_bytes(self.data) + rng.randint(1, 6) * MB
            flags += ["--max-disk-bytes", ceiling, "--disk-full", "reject"]
        if rng.random() < 0.3:
            flags += ["--sync", "ordered"]
        return flags

    def start(self, rng):
        self.incarnation += 1
        s = Server(self.args.server, self.data, os.path.join(self.root, "server.log"), self.flags(rng))
        try:
            s.wait_ready(READY_LIMIT)
        except (NotReady, OSError, http.client.HTTPException) as e:
            if s.proc.poll() is None:
                s.kill()
            self.fail("failed_restarts", 1, f"flags {s.flags}: {e!r}")
            return None
        self.totals["worst_restart_ms"] = max(self.totals["worst_restart_ms"], round(s.ready_after * 1000))
        return s

    # ---- load ----

    def make_batch(self, rng, bid, worker):
        shape = rng.random()
        n = rng.randint(1, 20) if shape < 0.3 else rng.randint(1, 500) if shape < 0.8 else rng.randint(1, MAX_BATCH)
        now = time.time_ns()
        spread = 0
        if self.name == "retention":
            spread = rng.choice([0, 1, 2 * RETENTION_SECONDS]) * SECOND
        elif rng.random() < 0.1:
            # Out-of-order rows over some hours, so one flush writes several segments.
            spread = rng.randint(1, 5) * 3600 * SECOND
        lines, low = [], now
        for i in range(n):
            ts = now + i - (rng.randrange(spread) if spread else 0)
            low = min(low, ts)
            pad = " ".join(rng.choices(WORDS, k=rng.randint(1, 12)))
            lines.append(json.dumps({"ts": ts, "message": body_of(bid, i, ts, pad), "service": worker,
                                     "bid": bid, "idx": i, "it": self.iteration, "pad": pad}))
        return "\n".join(lines), n, low

    def writer(self, server, seed, worker, budget):
        rng = random.Random(seed)
        c = Client(server.port, timeout=30)
        n = 0
        while not server.stopping.is_set():
            bid = f"{self.iteration}-{n}-w{worker}"
            n += 1
            body, rows, low = self.make_batch(rng, bid, f"w{worker}")
            try:
                c.connect()
            except OSError as e:
                if not server.stopping.is_set():
                    self.fail("connection_errors", 1, f"connect: {e!r}")
                return
            with self.lock:
                self.size[bid] = rows
                self.min_ts[bid] = low
                self.unknown.add(bid)
                budget[0] -= rows
                slow = budget[0] < 0
            try:
                status, answer = c.call("POST", "/v1/ndjson", body)
            except (OSError, http.client.HTTPException) as e:
                if not server.stopping.is_set():
                    self.fail("connection_errors", 1, f"{bid} ({rows} rows, {len(body)} bytes): {e!r}")
                    c.close()
                    continue
                return
            if status == 200:
                a = json.loads(answer)
                if a["accepted"] != rows or a["rejected"] != 0:
                    self.fail("unexpected_statuses", 1, f"{bid}: sent {rows} rows, got {a}")
                    continue
                with self.lock:
                    self.unknown.discard(bid)
                    self.acked.add(bid)
                    self.totals["acked_batches"] += 1
                    self.totals["acked_rows"] += rows
            elif status in (429, 503, 507) and b'"io"' not in answer:
                with self.lock:
                    self.unknown.discard(bid)
                    self.absent.add(bid)
                    self.totals[f"refused_{status}"] += 1
                time.sleep(0.02)
            else:
                self.fail("unexpected_statuses", 1, f"ingest {bid}: {status} {answer[:300]!r}")
                time.sleep(0.02)
            if slow:
                time.sleep(rng.uniform(0.05, 0.2))

    def reader(self, server, seed):
        rng = random.Random(seed)
        c = Client(server.port)
        while not server.stopping.is_set():
            try:
                kind = rng.randrange(3)
                asked = time.time_ns()
                if kind == 0:
                    # Rows of this iteration that are in memory, in segments, or moving between them.
                    page = c.query(filter={"eq": ["it", self.iteration]}, order=rng.choice(["asc", "desc"]),
                                   limit=rng.randint(1, 1000))
                    self.check_rows(page["rows"], asked)
                elif kind == 1:
                    self.check_counts(self.batch_counts(c, {"eq": ["it", self.iteration]}), asked, live=True)
                else:
                    self.check_visible(c, rng)
                self.totals["live_queries"] += 1
            except HttpStatus as e:
                if e.status not in QUERY_REFUSALS:
                    self.fail("unexpected_statuses", 1, f"query: {e}")
                self.totals[f"query_refused_{e.status}"] += 1
            except (OSError, http.client.HTTPException) as e:
                if server.stopping.is_set():
                    return
                self.fail("connection_errors", 1, f"query: {e!r}")
                c.close()
            time.sleep(rng.uniform(0, 0.05))

    def check_visible(self, c, rng):
        """An acknowledged batch is visible at once."""
        with self.lock:
            mine = [b for b in self.acked if b.startswith(f"{self.iteration}-")]
        if not mine or self.name != "main":
            return
        bid = rng.choice(mine)
        rows = c.query(filter={"eq": ["bid", bid]}, limit=MAX_BATCH + 1)["rows"]
        self.check_rows(rows, time.time_ns())
        if sorted(r["attributes"]["idx"] for r in rows) != list(range(self.size[bid])):
            self.fail("lost_rows", abs(self.size[bid] - len(rows)) or 1,
                      f"live: {bid} has {len(rows)} of {self.size[bid]} rows after its 200")

    # ---- checks ----

    def batch_counts(self, c, flt=None):
        """bid -> (rows, distinct idx, smallest idx, largest idx, smallest ts)"""
        q = {"group_by": ["bid"], "aggs": [
            {"fn": "count"}, {"fn": "count_distinct", "field": "idx"}, {"fn": "min", "field": "idx"},
            {"fn": "max", "field": "idx"}, {"fn": "min", "field": "ts"}]}
        if flt:
            q["filter"] = flt
        return {g["key"][0]: g["values"] for g in c.query(**q)["groups"]}

    def check_counts(self, counts, asked, live):
        """Batches are all or nothing. In the phases where rows vanish, a part may be gone."""
        for bid, (n, distinct, low, high, min_ts) in counts.items():
            if bid in self.reported:
                continue
            size = self.size.get(bid)
            if size is None or bid in self.absent:
                self.reported.add(bid)
                self.fail("phantom_rows", int(n), f"batch {bid!r} was {'refused or gone' if size else 'never sent'}")
            elif n > size or n != distinct or low < 0 or high >= size:
                self.reported.add(bid)
                self.fail("duplicate_rows", int(max(n - distinct, 1)),
                          f"batch {bid}: sent {size}, found {n}, distinct {distinct}, idx {low}..{high}")
            elif n < size and self.name == "main" and (live or bid in self.unknown):
                self.reported.add(bid)
                self.fail("torn_batches", 1, f"batch {bid}: {n} of {size} rows {'during ingest' if live else 'after restart'}")
            # Doubles hold a timestamp to 256 ns.
            if self.name == "retention" and min_ts < asked - RETENTION_SECONDS * SECOND - 1000:
                self.fail("expired_rows", 1, f"batch {bid}: ts {min_ts} at {asked}")

    def check_rows(self, rows, asked):
        for r in rows:
            why = row_problem(r)
            if why:
                self.fail("corrupt_rows", 1, f"{r}: {why}")
            if self.name == "retention" and r["ts"] < asked - RETENTION_SECONDS * SECOND:
                self.fail("expired_rows", 1, f"ts {r['ts']} at {asked}")
        self.totals["rows_checked"] += len(rows)

    def note_sequence(self, r):
        """Rows of one request have consecutive numbers, and a number never changes."""
        a = r["attributes"]
        first = r["seq"] - a["idx"]
        if self.first_seq.setdefault(a["bid"], first) != first:
            self.fail("sequence_errors", 1, f"batch {a['bid']}: first seq {self.first_seq[a['bid']]} and {first}")

    def check_sequences(self):
        """No two batches share a sequence number."""
        spans = sorted((first, first + self.size[b], b) for b, first in self.first_seq.items() if b in self.size)
        for x, y in zip(spans, spans[1:]):
            if y[0] < x[1]:
                self.fail("sequence_errors", 1, f"batches {x} and {y} overlap")

    def verify(self, server, rng):
        c = Client(server.port)
        # The batches of the last iteration row by row, through the cursor.
        cursor, last = None, None
        while True:
            q = {"filter": {"eq": ["it", self.iteration]}, "order": "asc", "limit": PAGE}
            if cursor:
                q["cursor"] = cursor
            asked = time.time_ns()
            page = c.query(**q)
            self.check_rows(page["rows"], asked)
            for r in page["rows"]:
                if last is not None and (r["ts"], r["seq"]) <= last:
                    self.fail("sequence_errors", 1, f"paging returned {(r['ts'], r['seq'])} after {last}")
                last = (r["ts"], r["seq"])
                if row_problem(r) is None:
                    self.note_sequence(r)
            cursor = page.get("next_cursor")
            if not cursor:
                break
        # Every batch of the phase by count.
        asked = time.time_ns()
        counts = self.batch_counts(c)
        done = time.time_ns()
        self.check_counts(counts, asked, live=False)
        for bid in self.acked - self.reported:
            found = counts.get(bid, [0])[0]
            must_live = self.name == "main" or (
                self.name == "retention" and self.min_ts[bid] >= done - RETENTION_SECONDS * SECOND)
            if must_live:
                self.totals["batches_required"] += 1
            if must_live and found < self.size[bid]:
                self.reported.add(bid)
                self.fail("lost_rows", int(self.size[bid] - found), f"batch {bid}: {found} of {self.size[bid]} rows")
        # The crash decided the unknown batches. The decision must hold from now on.
        self.totals["unknown_batches"] += len(self.unknown)
        for bid in self.unknown:
            if bid in counts:
                self.totals["unknown_present"] += 1
                self.acked.add(bid)
            elif self.name == "main":
                self.absent.add(bid)
        self.unknown.clear()
        # Older batches, row by row.
        if self.name == "main" and self.acked:
            for bid in rng.sample(sorted(self.acked), min(3, len(self.acked))):
                rows = c.query(filter={"eq": ["bid", bid]}, limit=MAX_BATCH + 1)["rows"]
                self.check_rows(rows, asked)
                for r in rows:
                    self.note_sequence(r)
                idx = rng.randrange(self.size[bid])
                one = c.query(filter={"and": [{"eq": ["bid", bid]}, {"eq": ["idx", idx]}]})["rows"]
                if [r["attributes"]["idx"] for r in one] != [idx] and bid not in self.reported:
                    self.fail("lost_rows", 1, f"point lookup of {bid} row {idx} found {len(one)} rows")
                self.check_rows(one, asked)
        bad = c.stats()["integrity_errors"]
        if bad:
            self.fail("integrity_errors", bad, "integrity_errors in /stats, no synced byte was damaged")
        c.close()

    def check_files(self):
        """Recovery removes temporary files, and a crash never leaves a file that counts as damaged."""
        for root, _, names in os.walk(self.data):
            for n in names:
                p = os.path.join(root, n)
                if n.endswith(".corrupt") and p not in self.known_corrupt:
                    self.known_corrupt.add(p)
                    self.fail("leftover_files", 1, f"{p} was set aside as damaged")
                if n.startswith("garbage-") or n.endswith("ffff.seg.tmp"):
                    self.fail("leftover_files", 1, f"{p} is still there after the restart")

    # ---- crash ----

    def note_coverage(self):
        """Counts what the kill left behind, to show that kills hit the interesting moments."""
        wals = os.listdir(os.path.join(self.data, "wal"))
        segs = os.listdir(os.path.join(self.data, "seg"))
        gens = {n[:16] for n in wals}
        self.totals["left_rows_in_wal"] += any(
            os.path.getsize(os.path.join(self.data, "wal", n)) > WAL_HEADER_BYTES for n in wals)
        self.totals["left_several_wals"] += len(wals) > 1
        self.totals["left_unfinished_flush"] += any(n.endswith(".tmp") or n.split("-")[1] in gens for n in segs)

    def note_merges(self, server):
        """Counts merged segments, and the kills that come while merges are due or running."""
        try:
            stats = Client(server.port, timeout=1).stats()
        except (HttpStatus, OSError, http.client.HTTPException):
            return
        self.totals["merged_segments"] += stats["compacted_segments"]
        self.totals["left_unfinished_merges"] += stats["compaction_waiting"]

    def damage(self, rng):
        """Leaves what a crash can leave: a torn extra write and an unfinished segment file."""
        wal = os.path.join(self.data, "wal")
        files = sorted(n for n in os.listdir(wal) if n.endswith(".wal"))
        if files and rng.random() < 0.4:
            with open(os.path.join(wal, files[-1]), "ab") as f:
                f.write(rng.randbytes(rng.choice([1, 7, 64, 5000, 300_000])))
            self.totals["torn_tails"] += 1
        if rng.random() < 0.3:
            name = rng.choice([f"garbage-{self.iteration}.tmp", f"logs-{rng.randrange(1000):016x}-ffff.seg.tmp"])
            with open(os.path.join(self.data, "seg", name), "wb") as f:
                f.write(rng.randbytes(rng.randint(0, 100_000)))
            self.totals["garbage_tmp"] += 1

    def crash_recovery(self, rng):
        """Kills servers while they are still reading the directory."""
        while rng.random() < 0.35:
            s = Server(self.args.server, self.data, os.path.join(self.root, "recovery.log"), self.flags(rng))
            time.sleep(rng.uniform(0.002, 0.12))
            if s.proc.poll() is not None:
                self.fail("failed_restarts", 1, f"exit code {s.proc.returncode} during recovery: {s.log()[-500:]}")
            s.kill()
            self.totals["kills_in_recovery"] += 1

    def keep_evidence(self, before):
        if len(self.failures) == before or not os.path.exists(self.snapshot):
            return
        target = os.path.join(self.args.evidence, f"{self.args.seed}-{self.name}-{self.iteration}")
        size = disk_bytes(self.snapshot)
        if os.path.exists(target) or size + disk_bytes(self.args.evidence) > MAX_EVIDENCE_BYTES:
            print(f"evidence of {target} not kept ({size} bytes)", file=sys.stderr)
            return
        os.makedirs(self.args.evidence, exist_ok=True)
        clone(self.snapshot, target)
        shutil.copy(os.path.join(self.root, "server.log"), os.path.join(target, "after-restart.log"))
        print(f"evidence kept in {target}", file=sys.stderr, flush=True)

    def run(self, iterations):
        rng = random.Random(f"{self.args.seed}/{self.name}/start")
        server = self.start(rng)
        for i in range(1, iterations + 1):
            if server is None:
                return
            before = len(self.failures)
            self.iteration = i
            seed = f"{self.args.seed}/{self.name}/{i}"
            rng = random.Random(seed)
            budget = [ROWS_PER_ITERATION]
            work = [threading.Thread(target=self.writer, args=(server, f"{seed}/w{w}", w, budget)) for w in range(WRITERS)]
            work += [threading.Thread(target=self.reader, args=(server, f"{seed}/r{r}")) for r in range(READERS)]
            for t in work:
                t.start()
            # Half of the kills come early, where start-up work still runs.
            time.sleep(rng.uniform(0.05, 0.6) if rng.random() < 0.4 else rng.uniform(0.6, 4))
            self.note_merges(server)
            if server.proc.poll() is not None:
                self.fail("bad_exits", 1, f"the server died by itself with {server.proc.returncode}: {server.log()[-500:]}")
                server.stopping.set()
            elif rng.random() < 0.2:
                code = server.terminate()
                self.totals["sigterm"] += 1
                if code != 0:
                    self.fail("bad_exits", 1, f"exit code {code} after SIGTERM (None: had to be killed)")
            else:
                server.kill()
                self.totals["sigkill"] += 1
            for t in work:
                t.join()
            for line in server.error_lines():
                self.fail("server_messages", 1, line)
            self.note_coverage()
            self.damage(rng)
            shutil.rmtree(self.snapshot, ignore_errors=True)
            clone(self.data, self.snapshot)
            self.crash_recovery(rng)
            server = self.start(rng)
            if server:
                try:
                    self.verify(server, rng)
                except (HttpStatus, OSError, http.client.HTTPException) as e:
                    self.fail("unexpected_statuses", 1, f"verification query: {e!r}")
                self.check_files()
            self.keep_evidence(before)
            self.totals["iterations"] += 1
            size = disk_bytes(self.data)
            self.totals["largest_dir_mb"] = max(self.totals["largest_dir_mb"], size // MB)
            if i % 10 == 0:
                files = len(os.listdir(os.path.join(self.data, "seg")))
                print(f"{seed}: {len(self.acked)} batches, {size // MB} MB, {files} segments, "
                      f"{len(self.failures)} failures", file=sys.stderr, flush=True)
            if size > MAX_DIR_BYTES:
                raise SystemExit(f"{self.data} is larger than {MAX_DIR_BYTES} bytes, run fewer iterations")
        self.check_sequences()
        if server:
            self.finish(server)

    def finish(self, server):
        """The server is idle now. Space of expired and evicted rows must come back."""
        c = Client(server.port)
        deadline = time.monotonic() + RETENTION_SECONDS + 10
        while self.name != "main":
            s = c.stats()
            if self.name == "retention":
                left = s["segment_rows"] + s["memtable_rows"]
            else:
                left = max(0, s["wal_bytes"] + s["segment_bytes"] - EVICT_CEILING)
            if left == 0:
                break
            if time.monotonic() > deadline:
                self.fail("unreclaimed", 1, f"idle server still holds {left} {'rows' if self.name == 'retention' else 'bytes too much'}: {s}")
                break
            time.sleep(0.2)
        c.close()
        code = server.terminate()
        if code != 0:
            self.fail("bad_exits", 1, f"exit code {code} after SIGTERM (None: had to be killed)")


def check_contract(args, totals, failures):
    """Documented answers that the random phases may not reach: refused writes, /readyz and the lock file."""
    phase = Phase("contract", args, totals, failures)

    def expect(what, ok, got):
        totals["contract_checks"] += 1
        if not ok:
            phase.fail("contract", 1, f"{what}: got {got}")

    def start(*flags):
        s = Server(args.server, phase.data, os.path.join(phase.root, "server.log"), flags)
        s.wait_ready(READY_LIMIT)
        return s, Client(s.port)

    def send(c, rows, size):
        # Text that repeats takes no room, so every row has its own.
        lines = [json.dumps({"message": os.urandom(size // 2).hex()}) for _ in range(rows)]
        return c.call("POST", "/v1/ndjson", "\n".join(lines))

    def count(c):
        return c.query(aggs=[{"fn": "count"}])["groups"][0]["values"][0]

    s, c = start("--max-memory-bytes", 2 * MB)
    status, body = send(c, 3000, 1000)
    expect("a batch that can never fit the memory ceiling gets 413", status == 413 and b'"too_large"' in body, (status, body))
    expect("nothing of it is stored", count(c) == 0, count(c))
    status, body = send(c, 10, 100)
    expect("a small batch is stored after it", status == 200, (status, body))
    second = subprocess.run([args.server, "--data-dir", phase.data, "--listen", "127.0.0.1:0"],
                            capture_output=True, timeout=READY_LIMIT)
    expect("a second process on the directory exits with 1", second.returncode == 1, second)
    s.kill()
    expect("the lock file outlives SIGKILL", os.path.exists(os.path.join(phase.data, ".olly.lock")), "no file")

    # `start` fails when the old lock file or the disk ceiling stops the server.
    s, c = start("--max-disk-bytes", MB, "--disk-full", "reject")
    status, body = send(c, 2000, 1000)
    expect("a batch above the disk ceiling gets 507", status == 507, (status, body))
    ready = c.call("GET", "/readyz")
    # API.md allows 503 until the next good write. An engine that is ready at once is fine too.
    expect("/readyz after a refused write", ready in ((503, b"read only\n"), (200, b"ready\n")), ready)
    expect("old rows stay queryable", count(c) == 10, count(c))
    status, body = send(c, 10, 100)
    expect("a batch that fits is stored", status == 200, (status, body))
    ready = c.call("GET", "/readyz")
    expect("/readyz after a good write", ready == (200, b"ready\n"), ready)
    s.kill()
    s, c = start()
    expect("the stored batches survive", count(c) == 20, count(c))
    code = s.terminate()
    expect("SIGTERM gives exit code 0", code == 0, code)


def clone(src, dst):
    """Copy-on-write copy on APFS, an ordinary copy elsewhere."""
    flags = ["-cR"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
    subprocess.run(["cp", *flags, src, dst], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--server", required=True)
    p.add_argument("--data-dir", required=True, help="must not exist yet")
    p.add_argument("--iterations", type=int, required=True, help="iterations of the main phase")
    p.add_argument("--retention-iterations", type=int, help="default: a quarter of --iterations")
    p.add_argument("--evict-iterations", type=int, help="default: an eighth of --iterations")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--evidence", help="default: <data-dir>-evidence")
    p.add_argument("--keep", action="store_true", help="keep the data directory")
    args = p.parse_args()
    if args.evidence is None:
        args.evidence = args.data_dir.rstrip("/") + "-evidence"
    if os.path.exists(args.data_dir):
        raise SystemExit(f"{args.data_dir} exists")
    plan = {"main": args.iterations,
            "retention": args.iterations // 4 if args.retention_iterations is None else args.retention_iterations,
            "evict": args.iterations // 8 if args.evict_iterations is None else args.evict_iterations}
    totals, failures = collections.Counter(), []
    began = time.monotonic()
    # An exception in a thread is a bug of this script. It must not pass as a good run.
    crashed = []
    threading.excepthook = lambda a: (crashed.append(repr(a.exc_value)), sys.__excepthook__(a.exc_type, a.exc_value, a.exc_traceback))
    check_contract(args, totals, failures)
    for name, n in plan.items():
        if n:
            Phase(name, args, totals, failures).run(n)
    if not args.keep:
        shutil.rmtree(args.data_dir)
    summary = {"seed": args.seed, "minutes": round((time.monotonic() - began) / 60, 1), "planned_iterations": plan,
               **{k: totals[k] for k in sorted(totals) if k not in FAILURES},
               "failures": {k: totals[k] for k in FAILURES}, "harness_errors": crashed,
               "failure_details": failures[:20]}
    print(json.dumps(summary, indent=1))
    sys.exit(1 if failures or crashed else 0)


if __name__ == "__main__":
    main()
