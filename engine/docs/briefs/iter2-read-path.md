# Spec: iteration 2, the read path and segment format 3

One agent implements this whole spec. Read `docs/AGENT_BRIEF.md` first, then this file to the end, before you write code.

## Goal

Make reads about 10x faster without growing the data on disk. Four phases, in this order. Each phase ends green and measured before the next one starts.

1. Fetch only the rows that are asked for.
2. Body templates that do not explode, and a text index.
3. Sort rows inside a row group, store runs, and compute on runs.
4. Cheaper time buckets and distinct counts.

The write path (memtable, WAL, flush pipeline) is the next iteration. Do not redesign it here.

## Where things stand

The benchmark of the current code is `bench/results/round1-10m.md`: 10M log rows and 2M spans on an 8-core Mac. A profile of that run found the following. Check each number yourself before you build on it.

- **Fetch.** 85 to 93% of every triage query and every trace lookup is `Segment.materialize` (`seg/materialize.blood`). It decodes all 16,384 rows of all 45 to 57 columns of a row group, with one read per column, to return 1 to 12 rows. One log row costs about 7 ms. `read_body` is 2.8 ms of that. `Enc.Split` on IP addresses and URLs is 1.0 ms of a span fetch. `Enc.Parents` reads the span id column a second time.
- **Templates.** A token is a variable only if it holds a digit (`seg/body.blood`). Free text without digits therefore becomes static text, and every distinct sentence becomes its own template. The benchmark corpus has 62 real templates and gets 2,386 templates per row group, 268 MB of template text in total. 24 row groups fall back to plain strings.
- **Search.** There is no index. `rare_token` and `request_id` decompress about 250 MB of variables to find 1 to 6 rows. `count_common_substring` for `user` decodes the variables twice (`read_var_text`, then `read_body_vars_of`) and takes 315 ms.
- **Aggregations.** `count_by_severity` and `error_count_by_service` scan all 10M rows. One-byte columns are widened to `i64` in `query/cols.blood`. `ts` is 32 MB of mostly random nanoseconds, and every time bucket reads all of it. `distinct_users_by_service` spends most of its time turning `Enc.Numbered` integers back into text such as `usr_1234567` and hashing the text.

## Targets

Hot p50 on the same 10M + 2M benchmark, on a quiet machine. "Now" is round 1.

| Query | Now, ms | Target, ms |
|---|---|---|
| `service_newest_100`, `service_30m_newest_100`, `pod_newest_100`, `substring_in_token_newest_100` | 4.0 to 7.0 | 1 |
| `service_errors_newest_100` | 7.0 (p95 28) | 1 (p95 3) |
| `rare_attribute_newest_100` | 21.9 | 3 |
| `spans_by_trace_id`, `trace_endpoint` | 14.4, 11.6 | 1, 1.5 |
| `rare_token`, `request_id`, `rare_phrase` | 64.5, 59.9, 29.2 | 3 |
| `count_common_substring` | 104 (p95 436) | 5 (p95 10) |
| `count_by_severity`, `error_count_by_service` | 8.0, 15.5 | 0.5 |
| `span_duration_by_service` | 7.5 | 2 |
| `count_by_service_minute_all` | 40.3 | 5 |
| `distinct_users_by_service` | 68.2 | 12 |

Limits that must hold at the end:

- Logs at most 34.25 bytes per row in the data directory, text index included. Spans no larger than now (34.15).
- Segment write speed at most 10% below round 1, measured with `seg/bench`. End to end ingest no lower than round 1 (930k log rows/s, 758k span rows/s).
- Every query answer equal to the oracle. Zero rows in the `errors` and `wrong` columns of the benchmark.

If a target cannot be reached, say what you measured and what blocks it. Do not trade exactness or durability for a target.

## How to work

- Working copy: `/Users/shivammishra/scmmishra/olly/.work/iter2`. Create it with `cp -R /Users/shivammishra/scmmishra/olly/engine /Users/shivammishra/scmmishra/olly/.work/iter2`. Work only there. Do not edit the main checkout. Do not run `git` commands that change anything. The orchestrator merges and commits.
- You own every folder in the copy. `core/` may change if a phase needs it, but keep such changes small and list them in the report.
- Scratch data and binaries go under `build/` in your copy. Never use `/tmp`.
- One format version bump for the whole iteration: segment format 3. Old files need not be readable.
- After each phase: run `blood test --release --timeout 600` (all 288 tests and your new ones must pass), run the benchmark, then save a snapshot: `tar -czf /Users/shivammishra/scmmishra/olly/.work/iter2-snapshots/phase<N>.tgz --exclude .blood --exclude build -C /Users/shivammishra/scmmishra/olly/.work iter2`. If you are cut off, the snapshot is what survives.
- Benchmark: `blood build -o build/olly && blood build olly.bench.main -o build/ollybench`, then `python3 bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench --name iter2-phase<N> --log-rows 10000000 --span-rows 2000000 --days 3 --seed 1`. It takes about two minutes. The data directory must be empty first. Use `seg/bench` and `query/bench` for the inner loops.
- A profiling pass left prototypes you may read: `/Users/shivammishra/scmmishra/olly/.work/neon/engine/bench/proto.blood` and `profile.blood` (Bloom filters over real segments, a row group sort, a dense grid aggregation, integer distinct counts). They are experiments, not finished code. Do not copy them without tests.
- Keep the code small. When a new path replaces an old one, delete the old one, its tests, its comments and its constants in the same phase. Update `docs/PLAN.md` section 8 and the layout comment in `seg/format.blood` so they describe what the code does.

## Phase 1: fetch only the rows asked for

The cost of `materialize(rg, rows)` must follow the number of rows asked for, not the size of the row group.

Required:

1. **Skip columns the rows do not have.** A log row has about 15 of 33 attribute columns. Decide from the footer, or from a small presence structure read first, that none of the picked rows has a value in a column, and then do not read that column at all.
2. **Decode a part, not the whole.** Store the payload streams of a row group in frames of 1,024 to 2,048 rows (or values), each compressed on its own, with an index of frame offsets. Dictionaries, templates and anything shared stay once per row group. A fetch decompresses only the frames that hold its rows. Notes from the agent who wrote the current encodings:
   - Easy to frame: `Dict`, `Derived`, `Prefixed`, `Numbered`, byte planes.
   - Need a small addition: `Delta` needs a start value per frame, buckets need a bit position per frame, `Decimal` needs its exceptions split by frame.
   - Hard: `Parents` points to any row of the group. Body variables and `Split` are streams whose sizes depend on counts over the whole row group, and about 200 small streams per frame would cost a lot in frame headers. Frame each stream by value count instead, and find a row's values from the template ids and prefix counts.
   - Two measured dead ends: shrinking the whole row group to 1,024 rows made fetch 16x faster but grew logs from 33.4 to 58.8 bytes per row. A side file of 256-row blocks cost 90 bytes per row. The frames must cost under 0.5 bytes per row.
3. **Body of a picked row.** Decode only the variable streams that the row's template uses, and only the frames that hold its values. Never plan all templates or reorder all variables for a fetch.
4. **Fewer reads.** One fetch from one row group should issue one read for the byte range it needs, or a few, not one per column. Do not use `mmap`: a read error on a mapped file arrives as a signal, and Gate 2 needs I/O errors to be error values.
5. **Small costs.** Reuse one `Scratch` per worker across picks. `Enc.Parents` must reuse the decoded span ids. Store canonical dotted IPv4 text as 4 bytes (a new encoding, exact round trip, anything else falls back) if it is smaller and faster than `Split`, which the profile says it is.
6. **Trace lookup.** Run the spans half and the logs half at the same time (`run_trace` in `server/queries.blood`).

Optional, only if a measurement says it matters: write JSON straight from the decoded slices for `/query` rows and `/trace`, without building `Record` values.

## Phase 2: templates and the text index

### 2a. Templates that do not explode

The rule "a token is a variable only if it has a digit" stays the first pass. Add a second pass per row group that merges templates which differ only in words.

- Goal: the number of templates in a row group is close to the number of real message shapes. On the benchmark corpus that is about 62, not 2,386. No row group of that corpus may fall back to plain strings.
- A workable method: group the first-pass templates by their separator skeleton and token count. In a group, a token position where many different words occur (more than a small bound) becomes a variable. A position with few different words splits the group. Repeat until every group is one template. You may choose another method. It must be deterministic, bounded in time and memory for hostile input (16,384 bodies with nothing in common), and it must never change what a body reads back as.
- This removes an assumption that the search code depends on: "a token without a digit is never a variable". Find every place that uses it (`query/text.blood`, `query/filter.blood`, `query/cols.blood`, the comments in `seg/`, PLAN section 8 items 8 and 9) and make each one correct for word variables.
- Store the number of rows per template per row group. A count over a filter that static text alone decides must then read neither the template ids nor the variables.
- Add a stream form for "fixed prefix plus decimal number" (`user123`, `stmt_7`, `v2`). A needle that is a prefix of the fixed part is then decided from the stream header.
- When the variables must be searched, decode each needed stream once. The current double decode (`read_var_text`, then `read_body_vars_of`) must go.
- Consider keeping one template list per segment with per row group counts. Keep it only if it is smaller and not slower.

### 2b. Text index

One blob per segment, loaded on first use and cached like the trace index (load outside the lock, count its memory against a cap, document the cap). Per row group it holds small Bloom filters. The profile measured these on the real 10M rows:

- A token filter over the variable values (about 12 bits per distinct token): `rare_token` scanned 7 of 666 row groups.
- A trigram filter over variable bytes (2 KB per row group): pruned every row group for letter needles such as `tion`.
- A trigram filter over template text (512 B to 1 KB per row group): `rare_phrase` scanned 7 of 666.
- The longest variable token of the row group, as a number. With it the token filter also answers `Contains` for a long single-run needle: `request_id` scanned 5 of 666, where the trigram filter kept 642 because hex trigrams saturate.

Leave low-cardinality streams (repeated words) out of the token filter. Their values are few and can be tested directly from the stream. That keeps the index near 2 bytes per row. Report the real size.

**Soundness.** A filter may only prove "no row of this row group can match". It never decides a match. Derive each rule from `docs/SEMANTICS.md` (`Contains`, `Prefix`, `Token`, with and without `ci`; `Regex` gets no index) and write each rule as one small function with tests for the rule and for the nearest case where it must not be used. At least:

- `Token(x)`: some whole token equals `x`, ignoring ASCII case. Hash lowercased whole tokens. Static text is decided from the templates.
- `Contains(n)` where `n` is one run of token bytes: `n` may be a part of a longer token. The token filter is usable only if `len(n)` is at least the longest variable token of the row group. Otherwise only the trigram filters apply, and only if `len(n) >= 3`.
- `Contains(n)` where `n` has separators: split `n` into runs. An interior run must be a whole token of the body. The first run must end a token and the last must start one, so only trigrams apply to them. A needle can span static text and a variable.
- `ci`: filters hold ASCII-lowercased bytes, and the needle is lowercased the same way. Bytes >= 0x80 are token bytes and are never case-folded.
- Row groups stored as plain strings (no templates) have no filter and are always scanned.

## Phase 3: sort inside a row group, store runs, compute on runs

PLAN section 8 item 6 says readers must not assume any row order inside a row group. Rely on that, and first prove it: before changing the writer, add a test mode that shuffles rows inside row groups and run the differential tests. Fix any reader that fails.

- Sort the rows of a row group by (service, severity, ts, seq) for logs. Choose the key for spans by measuring (service and span name is the candidate). Row groups of a segment keep non-overlapping, ascending `ts` ranges. The profile measured, on one real row group: service runs 2,019 to 20, severity runs 2,852 to 42, and `ts` unchanged in size.
- Add a run-length encoding for any column whose run count is far below its row count. Store the row count of every dictionary entry in the dictionary header.
- Compute on runs without expanding them:
  - A count grouped by one dictionary column, with no other filter, on a row group fully inside the time range: answer from the stored counts.
  - An equality or `IN` filter on a run-length column: turn it into row ranges, not a bitmap of 16,384 bits.
  - A newest-N query with such a filter: take the tail of each matching range, because `ts` is sorted inside a run.
  - Sum, average and quantiles grouped by a run-length column: feed each run's slice to one accumulator.
- Keep one-byte columns one byte wide through the filter and the accumulators.
- Cursors, paging and ordering by (`ts`, `seq`) must give exactly the same pages as before. Encodings that point at other rows (`Parents`) and the variable streams must follow the new row order.

## Phase 4: time buckets and distinct counts

- **Split `ts`** into whole seconds and the nanoseconds inside the second, as two streams. A bucket of one second or more, and a time filter on a second boundary, then read only the seconds. The profile estimates 0.5 MB against 32 MB for 10M rows. Keep it only if the total size of `ts` does not grow.
- **Integers stay integers.** For a column stored as prefix plus number, run `CountDistinct`, grouping and comparisons on the numbers, and build the text only for rows that are returned. The results must be identical to the text path, including values that are not canonical (leading zeros, another prefix), which must take the text path.
- **Distinct counts.** `docs/SEMANTICS.md` promises exact counts up to 16,384 values per group and "within 2%" above. Do not lower the sketch precision to gain speed unless the bound still holds with a wide margin, and prove it with the seeded error test. Per-group sketches should merge in parallel.
- **Dictionary column by time bucket.** A dense array indexed by (bucket, dictionary id) when both are small, instead of the general hash path. With the sort of phase 3, one run maps to one row of that array.
- **JSON for many groups.** Above a few thousand groups, write the JSON of group ranges in parallel and join the pieces. The output bytes must be the same as today.

## Checks that apply to every phase

- The differential tests against the oracle pass with many seeds in a release build (the test files show how seeds are set). Add generated cases that reach each new path: word variables, needles that are whole variables, parts of variables, spans of static and variable text, case variants, needles of 1 to 4 bytes, non-ASCII text, row groups with one row, one template, or no template.
- Every new on-disk structure has a checksum and length checks. Damaged bytes return an error and never trap. Extend the corruption tests to every new encoding, frame index and filter.
- No query may pass its memory budget because of an index or a cache. Count cached index bytes against a documented cap.
- The crash tests in `store/` still pass. This iteration should not change them.

## Report

Short plain sentences, one fact per sentence.

1. For each phase: what you built, what you dropped and why.
2. A table of every benchmark query: round 1, after each phase, and the target. Ingest rows/s, bytes per row for logs and spans with the index counted, segment write rows/s, peak RSS per benchmark phase.
3. The size of each new structure in bytes per row, and the fill and false-positive rate of each filter.
4. The final `blood test` line, and the seed counts of the differential and corruption runs.
5. Every change in `core/`, in public signatures, and in `docs/`.
6. What you would do next, and anything you are unsure about.
