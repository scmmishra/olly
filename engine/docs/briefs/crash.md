# Brief: out-of-process crash and fault harness (Gate 2) and short soak (Gate 4)

Agent name: `crash`. You write Python 3 (standard library only) under `scripts/`. Read `SPEC.md` sections 3.3, 5 and 7 (Gates 2 and 4), `docs/API.md` if it exists (else `docs/briefs/server.md`) for the HTTP routes and flags, `docs/SEMANTICS.md` section "JSON forms" for queries, and `scripts/smoke.sh` for a working start/ingest/query/stop sequence. The server binary is built with `blood build -o /tmp/olly` in `/Users/shivammishra/scmmishra/olly/engine` (rebuild it yourself before you start; `blood build -h`). Do not edit Blood code. If the harness finds an engine bug, shrink it to the smallest reproduction you can, keep the data directory that shows it (copy it under `/tmp/olly-crash-evidence/`, at most 500 MB), and report it; do not try to fix the engine.

In-process tests already cover power loss, torn writes, ENOSPC and EIO on a simulated disk at every write (`store/crash_tests.blood`). Your harness covers what they cannot: a real process, real files, real concurrency, SIGKILL.

## `scripts/crash_test.py`

Arguments: `--server PATH --data-dir DIR --iterations N --seed S [--keep]`. One data directory lives across all iterations, so damage accumulates the way it would in production.

Each iteration:
1. Start the server on a free port with flags that make background work frequent: a small `--max-memory-bytes` so memtables freeze and flush every second or so, and (in some iterations) a disk ceiling with eviction off, so writes get rejected. Wait for `/readyz`.
2. Several writer threads POST NDJSON batches of random size (1 to 2000 rows) to `/v1/ndjson`. Every row carries: a batch id attribute `bid` (unique string), a row index attribute `idx` (int), and a body that embeds a checksum of (`bid`, `idx`) so a corrupt or mixed-up row is detectable. A batch counts as acknowledged only when the full 200 response was read and it reports every row accepted. Record acknowledged batches with their sizes, and separately the batches whose outcome is unknown (connection died mid-request).
3. Reader threads run queries during ingest (row queries and group counts) and check that every response is either a valid result or a documented error status; any 500 is a failure.
4. After a random time (0.05 to 4 s) send SIGKILL. In some iterations send SIGTERM instead and require exit code 0 within the shutdown timeout.
5. In some iterations, before restart, damage only what a real crash could leave: append random bytes to the newest WAL file (a torn extra write), and drop a garbage `*.tmp` file into `seg/`. Never cut or change bytes that an acknowledged batch may live in.
6. Restart, wait for `/readyz` (bounded; a server that needs manual help is a failure), then verify with queries (count by `bid`, with paging if needed, covering all rows in the directory):
   - every acknowledged batch has exactly its row count (lost rows and duplicate rows are both failures);
   - every batch with unknown outcome has either 0 rows or its full count;
   - no `bid` appears that was never sent;
   - a random sample of rows (fetch by `bid` and `idx`) has the right checksum in the body;
   - `/stats` shows `integrity_errors` 0 unless this iteration injected damage in step 5 (torn WAL tails are expected and must not count as integrity errors; check what the store does and assert that).
7. Keep the acknowledged set across iterations: old acknowledged batches must still be there after every later crash.

Also one separate phase with a short `--retention` (a few seconds) and kills during retention deletes: here rows expire, so only check that the server restarts by itself, answers queries, never returns a corrupt row, and never returns a row older than the cutoff.

Output: a JSON summary (iterations, kills by signal, acknowledged batches and rows, lost rows, duplicate rows, corrupt rows, phantom rows, failed restarts, unexpected statuses, the worst restart time) and exit 1 if any of the failure counts is non-zero. Print the failing iteration's seed and details so it can be replayed.

Run it: at least 150 iterations in total across seeds (it should take 10 to 20 minutes). Report the summary.

## `scripts/soak.py`

Arguments: `--server PATH --tool PATH --data-dir DIR --minutes M`. A shortened Gate 4: the spec asks for 24 hours; we run tens of minutes and say so.

- Start the server with a short `--retention` (for example 180 seconds) so TTL eviction is active the whole time, and a moderate `--max-memory-bytes`.
- Run `ollybench load` (the benchmark tool, built with `blood build olly.bench.main -o /tmp/ollybench`; see `bench/` and `ollybench load --help`) at a fixed moderate rate for logs and for traces, with current timestamps, for the whole duration. If the tool cannot produce current timestamps continuously, drive ingest from Python with NDJSON instead and say so.
- Run a query loop (a few row queries and aggregations per second) and two `/tail` subscribers (one fast, one that reads slowly).
- Every 10 seconds sample: server RSS and CPU (`ps`), bytes on disk (`du -sk`), `/stats` (rows held, segments, frozen generations, oldest and newest ts), ingest acknowledgement p99 and query p99 over the window, tail events received and dropped.
- At the end compute, over the part after a warm-up of 5 minutes: the slope of RSS (MB per hour) and of disk bytes, the retained time span against the TTL, the p99 latency of the first third against the last third, crash count, error count. Write `scripts/results/soak-<minutes>m.json` and print a short table.

Run it for 20 minutes once the crash test is done and report the table. Another agent may be running CPU-heavy work at the same time, so latency numbers are indicative; say so.

## Rules

- Kill only processes you started (track PIDs). Clean up data directories unless `--keep`. Disk has about 12 GB free: cap each data directory at about 2 GB.
- Python must not hide failures: no bare `except`, no retries that mask an error.
- Do not commit.

Final report: both summaries, every engine bug found with its reproduction, and anything in the spec's Gate 2 or Gate 4 lists that the harness does not cover.
