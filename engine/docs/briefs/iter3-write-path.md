# Spec: iteration 3, the write path

One agent implements this whole spec. Read `docs/AGENT_BRIEF.md` first, then this file to the end, before you write code.

## Goal

Make ingest cheaper per row and make queries under ingest as fast as queries on an idle engine. Speed is the goal. Lower memory is welcome where it costs no speed, and is never a reason to slow anything down.

Five phases, in this order. Each phase ends green and measured before the next one starts.

1. A columnar batch in memory, in place of the row buffer.
2. A flush that encodes once.
3. WAL frames prepared before the lock.
4. Compaction of small segments.
5. Leftovers on the read path.

The engine will next be measured against ClickHouse on a Linux x86-64 VM with 4 vCPUs and 100M rows. Two consequences:

- Ingest there is limited by CPU, not by the disk. Server CPU per row is the number that matters most.
- Do not tune for 8 cores or for macOS. Nothing may depend on how `F_FULLFSYNC` behaves on APFS.

## Where things stand

The benchmark of the current code is `bench/results/iter2-10m.md`: 10M log rows and 2M spans on an 8-core Mac. A profile of that run found the following. Check each number yourself before you build on it.

- **Queries under ingest are 4x to 31x slower than on an idle engine.** Up to 1.2M rows (about 600 MB) sit in `RowBuf` batches, which are row oriented and have no index. `count_by_severity` takes 0.40 ms idle and 12.6 ms with those rows. `rare_token`: 3.3 ms and 51 ms.
- **A `RowBuf` row is 495 bytes, 1.36x the OTLP protobuf it came from.** 212 bytes of it (43%) are the resource and scope attributes, which `otlp/rows.blood` copies onto every row. The WAL stores the same bytes.
- **59% of server CPU is `write_segment`** (1.87 us per row, 536k rows/s on one thread). For 500k logs: body work is 53% of it (split 128 ms, template merge 113 ms, variables 89 ms, text index 66 ms, pack 98 ms). Attribute passes are 31% (`assign_columns` and `gather_attrs` each walk every attribute of every row, and every string attribute is interned again per row group). 18,016 zstd calls take 130 ms, with 2,059 padded retries and 155 second tries of another encoding. Row groups of one segment are encoded one after another on one thread.
- **A flush clones every batch** (`b.rows.with { x => x.clone() }` in `store/maint.blood`).
- **74% of ingest wall time on the Mac is the WAL sync**, about 8.5 MB per sync. A write of 1 to 1.5 MB synced 2.7x faster than a write of 8 to 10 MB.
- **There is no compaction.** 10M logs became 108 segments and 2M spans became 79. At 100M rows that is well over a thousand files, and the store keeps 128 open.
- **Templates.** The corpus has 62 real message shapes. The segments hold 161,098 templates in total (about 1,667 in one segment), and 63 MB of cached text index. UUIDs split into 5 variables. URLs, user agents and stack traces vary in token count, so the merge pass cannot join them.
- **`count_common_substring` takes 36 ms.** The 26-bit letter mask that guards a variable stream is wrong 73 to 91% of the time. Opening the variables chunk reads and checksums all of it (167 MB in total) when a query needs 1 to 3% of it. A count still decodes the template id of every row.

## Targets

Same benchmark, quiet machine. "Now" is iteration 2.

| Measure | Now | Target |
|---|---|---|
| Server CPU per log row | 3.17 us | 1.0 us |
| Server CPU per span | 2.62 us | 1.0 us |
| Log ingest, 8 connections | 1.25M rows/s | 2.5M rows/s |
| Under-load p50 of every query | up to 31x its hot p50 | at most 2x its hot p50 |
| Segment files after the 10M + 2M load settles | 187 | at most 30 |
| `count_common_substring`, hot p50 | 36.5 ms | 5 ms |
| Templates per segment on the corpus | about 1,667 | at most 200 |

Limits that must hold at the end:

- Logs at most 34.25 bytes per row in the data directory. Spans at most 31.7.
- No query's hot p50 more than 10% above iteration 2.
- Every query answer equal to the oracle. Zero rows in the `errors` and `wrong` columns of the benchmark.
- A row is acknowledged only after its bytes are synced, exactly as now. All crash tests pass.

If the load tool, not the server, limits ingest, raise `--conns` and report both numbers. If a target cannot be reached, say what you measured and what blocks it.

## How to work

- Working copy: `.work/iter3`. Create it with `cp -R engine .work/iter3` from the repository root. Work only there. Do not edit the main checkout. Do not run `git` commands that change anything. The orchestrator merges and commits.
- You own every folder in the copy, `core/` included. A new package dependency is allowed when a phase needs it (`blood pkg add lz4` for the WAL, for example). Report it.
- Scratch data and binaries go under `build/` in your copy. Never use `/tmp`.
- Format versions: WAL 3 and segment 4, each bumped once for the iteration. Old files need not be readable.
- After each phase: run `blood test --release --timeout 600` (all 304 tests and your new ones must pass), run the benchmark, then save a snapshot: `tar -czf .work/iter3-snapshots/phase<N>.tgz --exclude .blood --exclude build -C .work iter3` from the repository root. If you are cut off, the snapshot is what survives.
- Benchmark: `blood build -o build/olly && blood build olly.bench.main -o build/ollybench`, then `python3 bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench --name iter3-phase<N> --log-rows 10000000 --span-rows 2000000 --days 3 --seed 1`. It takes about two minutes. Run it once before you change anything, as your own baseline.
- A profiling pass left harnesses you may read: `.work/neon/bench/profile_write.blood`, `profile_read.blood`, `profile_deep.blood` and `proto_verify.blood` (a columnar scan of 1.2M rows, an LZ4 batch, direct grid to JSON, a stream filter). They are experiments, not finished code.
- Keep the code small. When a new path replaces an old one, delete the old one, its tests, its comments and its constants in the same phase. Update `docs/PLAN.md` section 8, `docs/API.md` where behaviour or defaults change, and the layout comments.
- Nothing may be keyed to a benchmark query. A stored summary must be about core fields (time, service, name, severity, duration, ids, body), or apply to every attribute column by one general rule.

## Phase 1: a columnar batch in memory

Replace the row layout of `olly.core.RowBuf` with a columnar batch. This is the largest change of the iteration. Every later phase builds on it.

Required properties:

1. **Resource and scope attributes are stored once per group**, with a small group id per row. The decoders in `otlp/` must fill the batch that way, without first building per-row copies. NDJSON rows have no groups. They must not pay for the feature.
2. **Core fields are arrays**: time, duration, the two one-byte numbers, service, name, body, and the ids. Attributes are typed columns, or another layout that a column scan can read without walking every attribute of every row.
3. **Queries read a batch with the same column kernels as a row group.** The row-at-a-time evaluation of batches in `query/` goes away. `core/eval.blood` stays as the reference the oracle uses.
4. **Each batch carries summaries**, computed on the ingest worker before the commit lock: the time range, row counts per (service, name, severity) and per minute, a trace id filter, and the body token and trigram filters of the text index. A query then skips or answers from a batch the way it does from a row group. The soundness rules of the text index apply unchanged.
5. **A flush hands batches to the segment writer by shared handle.** No clone and no row-to-column pass.
6. **Small batches still merge** (`store/merge.blood`). A stream of one-row requests must not create one batch per row.
7. **Memory accounting stays exact.** Admission, `--max-memory-bytes` and the tail queue limits count the real bytes of the new batch.
8. **Live tail** evaluates its filter on a new batch through the column path.

Keep a builder that tests and the oracle can use to make a batch from records, so test code changes little. The WAL stores an encoded batch, so its entry format changes here. Phase 3 changes how and where it is encoded.

Proof for this phase: the differential tests with rows in batches only, in segments only, and in both. The under-load columns of the benchmark.

## Phase 2: a flush that encodes once

1. **Choose each encoding once.** Pick the encoding of a column from cheap statistics (distinct count, value range, a sample), then compress once. Remove the retries with padding and the second tries with another encoding unless a measurement shows that one of them pays for itself in bytes per row. Segments keep zstd, because the size limit leaves no room.
2. **Encode the row groups of a segment in parallel**, and the segments of a generation as now.
3. **Do not intern again what the batch already knows.** Resource and scope values come from the group table. A string that is constant in a row group is found without hashing every row.
4. **Compound variables.** A variable may be a span of bytes that holds separators, when the span is one value: a UUID, an IPv4 or IPv6 address, a timestamp, a URL path, a quoted string, the tail of a multi-line message. Rules:
   - The choice must come from general patterns and from the template budget of a row group, not from the names of fields or services.
   - A body must read back byte for byte.
   - Search must stay exact. A needle may now match inside a variable across separators. `Token` is still defined by token bytes, so the token filter must hold every token inside a span. Derive the pruning rules again from `docs/SEMANTICS.md` and test each one with its nearest unsound case, as in iteration 2.
   - Goal: at most 200 templates per segment on the corpus, and a body stage that costs a third of today's.

Proof: `seg/bench` write speed, bytes per row per column before and after, the corruption tests on every changed encoding.

## Phase 3: WAL frames prepared before the lock

1. Encode, compress and checksum the WAL frame of a batch on the request's own worker, before it joins the group commit. The commit leader only concatenates frames, writes once and syncs once.
2. Compress frames with LZ4 if the `lz4` package is sound: test the round trip with random and hostile input. The frame checksum covers the stored bytes, and replay checks lengths before it expands anything. If the package is not usable, keep frames uncompressed and say so.
3. Do not stripe the WAL over several files. The gain was measured only for full syncs on APFS, and it makes recovery order harder to prove.
4. Do not turn the WAL into level 0 segments in this iteration.

Proof: every crash test in `store/` and `wal/`, extended to the new frame (torn frame, damaged compressed bytes, a frame that claims a huge expanded size). `scripts/crash_test.py` with at least 60 iterations on the real binary.

## Phase 4: compaction of small segments

Merge small segments of one signal into larger ones in the background, so the number of files grows slowly with the data.

- A policy with one or two constants: for example, merge neighbours in time while the result has at most about 1M rows, and never rewrite a segment that is already large. Document it in `docs/PLAN.md`.
- Compaction must be crash atomic. At no point may a row be missing from the visible set or present twice, during the merge, across a kill at any write, or after recovery. Use the pattern the flush uses (temporary file, sync, rename, directory sync, then remove the inputs), and make recovery finish or undo a half-done compaction. Add simulated-disk sweeps that kill at every operation of a compaction, like the flush sweeps.
- Queries that run during a compaction keep their snapshot. Retention and the disk ceiling still work. The retention rules for a segment that mixes expired and live rows must be stated and tested.
- Compaction must not starve flushes or hold the locks that ingest needs. Bound its memory.
- Rewriting decodes and encodes rows. Check that a compacted segment gives exactly the same answers, including `seq`, paging cursors and trace lookups.

Proof: the crash sweeps, the differential tests on compacted stores, the segment count and query numbers of the benchmark after it settles (the runner waits for settle; make sure "settled" includes compaction).

## Phase 5: leftovers on the read path

Take these in order, and stop when the time is better spent on an earlier phase.

1. **Counting a substring that occurs in variables.** Give each variable stream a small trigram filter in the stream header. Answer word-list and prefix streams from their metadata. Store a checksum per part or stream, so opening a chunk reads and verifies only the bytes it needs. When a count needs no rows (a template with one matching stream, or a stream that matches all of its rows), add the stored counts and do not decode template ids.
2. **Fetch.** Slice the held bytes in place of copying a chunk before decoding. Verify per part. Keep a segment's templates decoded once per open segment.
3. **Fixed cost per query.** One shared snapshot handle per query, not one reference count per segment. Run a plan inline on the calling thread when it is small. Do not ramp row query workers 1, 2, 4, 8 with a barrier between rounds when the first round shows that many row groups are needed.
4. **Many groups.** Write JSON for the HTTP API straight from the bucket table, without building a group value per row of output. The library API keeps its result types.
5. **Distinct counts.** Faster merging and no exact sets for a column whose footer already says it has many values. Keep the sketch precision. `docs/SEMANTICS.md` promises "within 2%", and a smaller sketch breaks that promise about once in a hundred queries.

## Checks that apply to every phase

- The differential tests against the oracle pass with many seeds in a release build.
- Every new on-disk or in-WAL structure has a checksum and length checks. Damaged bytes return an error and never trap.
- No query passes its memory budget because of an index, a cache or a summary.
- Hostile input: a request with 100,000 resource groups of one row each, a batch whose rows all have different attribute keys, bodies of several megabytes, and empty everything. None may trap, and none may cost more memory than the admission check counted.

## Report

Short plain sentences, one fact per sentence.

1. For each phase: what you built, what you dropped and why.
2. A table of every benchmark query, hot p50 and under-load p50: iteration 2, after each phase, and the target. Ingest rows/s and server CPU per row for logs and spans. Bytes per row. Segment count. Peak RSS and peak WAL per benchmark phase.
3. `seg/bench` write speed and `store/bench` commit numbers, before and after.
4. The final `blood test` line, the seed counts, and the `scripts/crash_test.py` summary.
5. Every change in `core/`, in public signatures, in formats, in defaults and in `docs/`. Every new dependency.
6. What you would do next, and anything you are unsure about.
