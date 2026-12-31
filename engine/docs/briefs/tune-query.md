# Brief: query scaling and hardening (`query/`)

Agent name: `tune-query`. Folder: `query/`. Read `docs/AGENT_BRIEF.md` first and follow it (private copy at `/Users/shivammishra/scmmishra/olly/.work/tune-query`, copy `query/` back when green). Read all of `query/` and its tests, `docs/SEMANTICS.md`, and `engine/live.blood` (how the engine calls you). Another agent is changing encodings inside `seg/` at the same time; the reader API you call stays the same. The public entry points of `query/` must keep their signatures.

The engine is correct against the oracle today. The goal now is that it stays fast at 100M rows (about 6100 row groups in about 100 segments) and that no query can exhaust memory. Keep every differential test passing; run them with many seeds in a release build before you copy back.

Measured on 2M rows (8 threads / 1 thread): `service = X` newest 100: 0.49 ms. Trace id lookup: 1.35 ms. Count by `user.id` with 200k groups: 169 / 341 ms (only 2x from 8 threads).

## Changes

1. **Row queries plan lazily.** Today `plan_units` visits and sorts every row group of every segment before reading the first one. For a row query, order segments by their best possible `ts` (`max_ts` for descending, `min_ts` for ascending) and expand a segment into row group units only when the scan reaches it. Stop when the held rows beat the next segment's bound. A newest-100 query over 100 segments should look at one or two segments' footers, not all. Keep the memtable batches in the same ordered walk.
2. **Parallel merge of group states.** Worker partial states are merged on one thread. Merge them pairwise in parallel (a tree), so a query with hundreds of thousands of groups scales with cores. Keep the group limit and memory checks exact across the merge.
3. **Trace index cache.** `warm_trace` holds the cache mutex during disk I/O and keeps every loaded index forever. Load outside the lock (two tasks may both load; the second result is dropped), and document how much memory the cache can hold (it is about 0.33 bytes per row). If a simple cap is cheap (for example drop the index of segments not used by the last N lookups), add it; if not, report the size instead.
4. **Needle with byte 0xFF.** `text.blood` `classify` treats 0xFF in a template as the variable marker. A needle that contains 0xFF (possible through the library API, not through JSON) must not match the marker. Bodies are valid UTF-8, so such a needle matches no body: answer "no row" for it, and test it for `Contains`, `Prefix` and `Token`.
5. **Memory budget that holds.** (a) `fetch_rows` / `fetch_pick` materialize every picked row before any check: account for materialized bytes as they are produced and fail with `MemoryExceeded` when the budget is passed; also cap `limit` at a documented maximum (for example 100,000 rows) as `BadQuery`. (b) In aggregations each worker can hold up to the group limit; make the group limit and the memory estimate apply to the sum over workers (a shared atomic counter is enough), checked as groups are created, not only after a merge. (c) Count decode buffers in the estimate, roughly.
6. **Memtable scan speed.** Measure a newest-100 query and an aggregation when 500k rows sit in memtable batches (no segments). If the row-at-a-time path is slower than 5 ms for the newest-100 case, make batch pruning tighter (visit batches newest first and stop early exactly as for row groups).

## Report

For each change: what you did, the test that covers it, and before/after numbers from `query/bench` (extend the bench to build a larger set, for example 16M rows in 64 segments if disk and time allow; keep scratch under 1 GB and delete it). Paste the final `blood test query` line and the seed counts of the differential runs.
