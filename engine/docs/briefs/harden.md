# Brief: hardening of the write path and the server (`store/`, `server/`, `api/`)

Agent name: `harden`. Folders: `store/`, `wal/`, `server/`, `api/`, `engine/live.blood`. Read `docs/AGENT_BRIEF.md` first and follow it (private copy at `/Users/shivammishra/scmmishra/olly/.work/harden`, copy your folders back when green). Other agents are changing `seg/` and `query/` at the same time; do not touch those. Read `SPEC.md` sections 3.3, 5 and 6, `docs/API.md` (sections 6 and 9 list the known gaps), `store/` (all of it, `state.blood` first for the lock order) and `server/`.

Each item below was found by review or by live testing. Fix them in this order. Every fix needs a test that fails without it. All existing tests must keep passing, including the crash sweeps (`blood test store --timeout 300`, and in a release build with many seeds for seeded tests).

## Store

1. **Commit critical path.** `commit_group` in `store/ingest.blood` holds the writer lock across `publish` (which absorbs neighbouring batches and feeds live-tail queues) and across `rotate` (creates the next WAL file, syncs the directory). Every other ingest waits behind that. Keep under the writer lock only what ordering needs: write, sync, the memtable append and the assignment of results. Feed tails after releasing it (order of rows within one subscription must still follow WAL order). Make rotation cheap on the commit path (for example create and sync the next WAL file ahead of time in `tick`, and only switch to it under the lock). Measure with `store/bench` before and after, with `stable_sync` true: 8 tasks x 1000-row batches, 8 tasks x 5000-row batches, 32 tasks x 1000-row batches.
2. **Admission.** `admit` reads memory use outside the pending lock and counts a batch twice during publish. Make the check and the reservation one step, so concurrent callers cannot overshoot `max_memory_bytes` by more than one batch, and a batch is counted once. A batch that alone is larger than `max_memory_bytes` can never be accepted: answer a distinct error that the server maps to 413 with a clear message, not `Busy`.
3. **Failure paths of group commit.** Add tests (on the simulated disk) for: a write error followed by a failed rollback; a failed rotation under concurrent callers; many callers at the memory ceiling. Followers must always get an answer; no caller may hang.
4. **Readiness recovers.** After a failed or refused write, `Stats.read_only` stays true until a later write succeeds, so `/readyz` stays 503 for a load balancer that stops sending writes on 503. Clear the condition from `tick` when the cause is gone: for the disk ceiling when usage is back under it, for a failed write by a cheap probe (for example a zero-length sync or a small scratch file write and delete in the data directory).
5. **Expired rows at low ingest rates.** Expired rows stay in the memtable and the WAL until a flush. With `ttl_ns > 0`, freeze the active generation from `tick` when it holds rows and its oldest row is older than a bound (use `min(ttl / 4, 15 minutes)` since the generation's first append), so disk space is reclaimed within the spec's one hour after expiry. Test with the test clock.
6. **Integrity errors found by queries.** A segment read that fails its checksum during a query returns an error but does not raise `Stats.integrity_errors`. Add a `Store` op the query path can call to count it (and call it from `engine/live.blood` when a query fails with `QueryError.Integrity`).
7. **Tail queue.** One batch with more matching rows than `tail_queue` drops rows even for a fast client. Raise the default of `Config.tail_queue` consumers see by bounding the queue in bytes as well as rows: allow up to 65,536 rows or 32 MiB per subscription, whichever comes first. (`engine/service.blood` holds the `Config` default; you may edit that default and its comment.)

## Server and API

8. **Attribute names that collide with field names.** In query JSON, a name such as `name`, `body`, `kind`, `duration` or `service` always means the built-in field, so an attribute with that key cannot be queried. Accept the prefix `attr:` (for example `"attr:name"`) to force an attribute key, in `api/parse.blood`, and write it in `query_to_json` when a key would otherwise collide. Document it in `docs/SEMANTICS.md` (section "Field names in the JSON API") and `docs/API.md`.
9. **`/trace` truncation.** It cuts each list at 10,000 rows silently. Add `"spans_truncated": true` / `"logs_truncated": true` to the response when a list hit the cap.
10. **Uncounted 503s.** A 503 from a full worker queue is not in the metrics. Count it if the http package gives a hook; if not, say so.
11. **Process memory.** `--max-memory-bytes` limits only rows held in memtables. Add to `/metrics` and `/stats` the process RSS if not already there, and in `docs/API.md` state plainly what the flag covers. Do not attempt a full memory governor.

## Report

For each item: fixed or not, the test name, and for item 1 the before/after table. Paste the final test lines for `wal store server api engine`. List anything you saw and did not fix.
