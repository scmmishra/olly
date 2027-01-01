# Spec: iteration 4, indexes and counts

One agent implements this whole spec. Read `docs/AGENT_BRIEF.md` first, then this file to the end, before you write code.

## Goal

Olly must be at least 2x ahead of a tuned ClickHouse on every query, on two corpora: the standard one, and a harder one with thousands of message shapes. The comparison is `benchmark/REPORT.md`. This iteration fixes the searches Olly loses and the counts that lose their fast path.

Seven phases, in this order. Each phase ends green and measured before the next one starts.

Round 1, the index:

1. A bucketed index, and the trace index on it.
2. A body index on the same structure, and searches that ask it first.

Round 2, counts and segments:

3. More runs in a row group.
4. Counts per segment.
5. Compaction that joins large segments.
6. Queries that do not wait behind a flush.
7. Many groups written straight to JSON.

Out of scope: how bodies are stored, how columns are encoded, how many templates a segment has, ingest speed, and reading parts of a chunk. They are the next iteration. Do not start them.

## Where things stand

The numbers are from a 4 vCPU Linux VM (`benchmark/REPORT.md`, `benchmark/results/`). Check each claim in the code before you build on it.

- **A body that is not stored as templates has no text index.** `put_body` in `seg/writer.blood` returns `.None` when a row group has more than `max(256, rows / 4)` templates. On the hard corpus most row groups do. `rare_token` and `request_id` then take 2,792 ms on 10M rows. ClickHouse takes 24 to 29 ms.
- **The text index is loaded whole.** It is one blob per segment (`seg/textindex.blood`), 5 to 7 bytes per row in memory, under a cache of 512 MiB (`query/plan.blood`). At 100M rows it does not fit. A cold lookup reads and expands every segment's index. Cold `request_id` takes 295 ms.
- **The token filter passes 2% to 3% of row groups by chance** (8 bits, 5 probes). At 100M rows a lookup of a token that occurs once opens 130 to 190 row groups. Hot `request_id` takes 50 ms. ClickHouse takes 32 ms.
- **The filters cover variables only, and the query relies on that.** `find_in` in `query/text.blood` skips the rebuild of a row group when no variable can hold a piece of the needle. A count skips a row group when no variable can hold the needle (`known` in `judge_units`, `query/plan.blood`).
- **One phrase is slow.** Of the four phrases of `rare_phrase`, `lost during leader handover` takes 218 to 268 ms, and the others 48 to 65 ms. Row groups pass the filters by chance, and about 23% of their rows are rebuilt.
- **The trace index is a Bloom filter per row group, loaded whole per segment** (`seg/bloom.blood`). A cold trace lookup reads about 25 MB and takes 32 ms. The target is under 20 ms.
- **A row group has at most 255 runs** (`MAX_RUNS` in `seg/writer.blood`). The hard corpus has more (service, severity) pairs than that. `cut_runs` then groups by service only, and filters on severity read rows. `error_count_by_service` goes from 7 ms to 31 ms hot and 136 ms cold on a tenth of the rows.
- **A count walks every row group.** `add_runs` in `query/runs.blood` loads the footer entries of each of 6,104 row groups, even when the whole segment is inside the time range.
- **Compaction did not run.** `find_inputs` in `store/compact.blood` takes segments of at most `compact_rows / 2` = 262,144 rows. A flushed segment has about 423,000 log rows or 763,000 spans. The 100M + 100M run ended with 369 segments, and 897 under ingest.
- **A flush encodes on all cores of the pool that queries use.** `write_file` in `seg/writer.blood` starts `Tasks.width()` workers, and two flushes can run at once (`lane_a`, `lane_b` in `store/maint.blood`). Under ingest at half of peak, `error_count_by_service` has samples of 40 to 96 ms against 8 to 11 ms idle.
- **`count_by_service_minute_all` builds 86,400 group values** (`grid_result` in `query/grid.blood`) and then writes them as JSON.

## Targets

You measure on the Mac, with short runs (see "How to work"). The VM run comes after you, and is not your job. "Now" is your own baseline run of the unchanged code.

| Measure | Target |
|---|---|
| `rare_token`, `request_id`, hard corpus, hot p50 | at most 5 ms |
| `rare_phrase`, hard corpus, hot p50 | at most 10 ms |
| `request_id`, `rare_token`, standard corpus, hot p50 | at most a third of now |
| `rare_phrase`, standard corpus, hot p95 | at most 1.5x its p50 |
| Cold p50 of the three searches and of the two trace lookups | at most a quarter of now |
| `spans_by_trace_id`, `trace_endpoint`, hot p50 | at most half of now |
| `count_by_severity`, `error_count_by_service`, both corpora, hot p50 | at most 1 ms |
| `error_count_by_service`, hard corpus | not slower than on the standard corpus |
| `count_by_service_minute_all`, hot p50 | at most a third of now |
| Under-ingest p95 of every query | at most 2x its hot p95 |
| Segment files of a signal after the load settles | at most rows / 2,000,000 + 3 |
| Server RSS after the hot query phase | at least 40% below now |

Limits that must hold at the end:

- Standard corpus: logs at most 38 bytes per row in the data directory, spans at most 31.
- Hard corpus: logs at most 6 bytes per row above now.
- Ingest rows per second on both corpora: at most 5% below now.
- No query's hot p50 more than 10% above now.
- Every query answer equal to the oracle. Zero rows in the `errors` and `wrong` columns of the benchmark.
- All crash tests pass.

If a target cannot be reached, say what you measured and what blocks it.

## How to work

- Working copy: `.work/iter4`. Create it with `rsync -a --exclude build --exclude .blood engine/ .work/iter4/` from the repository root. Work only there. Do not edit the main checkout. Do not run `git` commands that change anything. Do not run `hcloud`. The orchestrator merges and commits.
- You own every folder in the copy. Report any new package dependency.
- Scratch data and binaries go under `build/` in your copy. Never use `/tmp`.
- Segment format 5, bumped once. Old files need not be readable. The WAL does not change.
- After each phase: run `blood test --release --timeout 600` (all 317 tests and your new ones must pass), run the smoke benchmark if the phase changes a number, then save a snapshot: `tar -czf .work/iter4-snapshots/phase<N>.tgz --exclude .blood --exclude build -C .work iter4` from the repository root. If you are cut off, the snapshot is what survives.
- **Keep benchmarks short and quick.** A final benchmark runs after you on a VM, so yours only have to show the direction. Build with `blood build -o build/olly && blood build olly.bench.main -o build/ollybench`. Smoke run: `python3 bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench --name iter4-phase<N> --log-rows 2000000 --span-rows 500000 --days 1 --seed 1`, and the same with `--corpus hard`. Read `python3 bench/run.py --help` and shorten the under-ingest step as far as the flags allow. Run one 10M + 2M run per corpus before you start, as the baseline, and one at the very end. No other long runs. Do not repeat a run to polish a number.
- Keep the code small. When a new path replaces an old one, delete the old one, its tests, its comments and its constants in the same phase. Update `docs/PLAN.md` section 8, `docs/API.md` where behaviour or defaults change, and the layout comments.
- Nothing may be keyed to a benchmark query, a corpus, or the name of a field or a service. A stored summary must be about core fields (time, service, name, severity, duration, ids, body).

## Round 1

### Phase 1: a bucketed index, and the trace index on it

Build one on-disk structure that maps a key to the row groups of a segment that may hold it. Use it first for trace ids, which is the simplest case. Phase 2 puts bodies on it.

Required properties of the structure:

1. **A lookup reads one small block.** Keys are split into buckets by the top bits of a hash. A table of bucket offsets is all that stays in memory per open segment. A lookup reads the one bucket of its key from the file, a few KB, and scans it.
2. **The hash width is a constant of the format**, about 29 bits, and the same in every segment. Only the number of buckets depends on the size of a segment. Two indexes then merge without loss. Size the width so that a lookup of an absent key in 100M rows returns less than one wrong row group on average.
3. **Two kinds of entry in a bucket, and no third.** Pairs: the rest of the hash, sorted and stored as the step from the one before, then the row group. A key in a few row groups repeats. Sets: the rest of the hash and a bit per row group, for a key that occurs in many. The row group is one byte when a segment has at most 256 row groups. A pair should cost 2 to 2.5 bytes.
4. **It only proves absence.** Two keys can share a hash. A lookup returns "these row groups may hold it". The scan of the row group still decides.
5. **Every bucket has a checksum and length checks.** Damaged bytes return an error and never trap.
6. **Two indexes merge bucket by bucket without the rows**, by shifting row group numbers, in little memory. Phase 5 needs this.
7. **A batch in memory** (`seg/batch.blood`) has one row group, so it keeps only a sorted list of the same hashes. It uses the same hash function, so there is one definition of a match.

The trace index: the key is the trace id. Logs and spans both get it. A lookup reads one bucket per segment. Delete `seg/bloom.blood`, `TRACE_CACHE_BYTES` and the cached trace index of `SegFile`.

Proof: round trip and merge tests of the structure, the corruption tests on its blob, the trace tests, the trace lookups of the smoke benchmark.

### Phase 2: a body index, and searches that ask it first

Replace the token filter and the trigram filter of `seg/textindex.blood`, and change the query to match. Write the new query path once.

The index:

1. **Every body is indexed, however it is stored.** The writer never returns "no index" for a row group that has bodies. When `put_body` falls back to a plain string column, it already holds the templates and the variables of the row group. Index from those.
2. **Keys are the tokens of the body**, ASCII-lowercased, by the token bytes of `docs/SEMANTICS.md`: the tokens of static template text and the variables. The rule for short plain hex variables (`SHORT_HEX`) stays.
3. **Each entry says whether a variable holds the key.** One flag in the stored hash: 0 when the key occurs only in static template text, 1 when it occurs in a variable. Every token of a body stored as a plain string counts as a variable. One lookup then answers two questions: which row groups can hold the token at all, and in which can a variable hold it. The second is what `find_in` and `known` use today, and they must keep their effect.
4. **Trigrams of variables that are not plain hex are keys too**, with a different hash seed than tokens. The rule for plain hex stays: no trigrams, and the length of the longest one per row group.
5. **Templates and their row counts per row group stay, in a blob of their own.** Counts and the classes of templates come from them. A query loads the blob only when it needs it. A search that the index narrows to a few row groups must not load it.
6. **No cache of text indexes.** Delete `TEXT_CACHE_BYTES`, the cached text index of `SegFile`, and `with_index` with its `room` counters. The bucket table is what stays in memory. If the hot p50 of a query then rises more than 10%, add back a small cache of template blobs and say so.

The query:

7. **A search asks the index before it opens anything else of a segment.** A token search looks up the token. A phrase looks up every whole token in it and the trigrams of its partial first and last tokens, and intersects the sets before it looks at templates or rows.
8. **The result goes through the filter tree with the three-valued logic that exists** (`verdict` in `query/filter.blood`). A search under `Not`, or under `Or` with another field, must not drop a row group because a lookup was empty.
9. A search that the index cannot help (a short part of a token, a regex without fixed text) works as now.
10. Row queries still stop when the page is full. Do not look up every segment when the newest ones fill the page.

Derive the pruning rules again from `docs/SEMANTICS.md`, and test each with its nearest unsound case: a token next to each kind of separator, a needle that spans two tokens, mixed case, bytes from 0x80 on, a needle with the variable mark, plain hex of each length near the limit, a token that is static in one template and a variable in another, a token and a trigram with the same bytes.

Proof: the differential tests with plain bodies, template bodies and both in one segment. The corruption tests on the new blobs. The smoke benchmark on both corpora.

## Round 2

### Phase 3: more runs in a row group

1. **The source of a derived chunk moves to the footer.** `Derived` and `DerivedBytes` chunks hold the id of their source column in their own bytes today. Store it in the chunk entry of the footer. Two things depend on this. `by_run` (`seg/runs.blood`) finds the source only in a chunk that is inlined in the footer, and a chunk of about a thousand runs is too large to inline. And phase 5 copies chunks into a file whose attribute columns have other ids.
2. **A row group may have up to `max(255, rows / 8)` runs**, 2,048 in a full one. Above that it falls back to coarser runs as now. The cap keeps the run lengths and the per-run bitmaps of the footer small.
3. **The order column takes one byte per row up to 256 runs and two bytes above.** A reader widens both to one type, so there is one code path.
4. **Run-level answers work at every run count up to the cap**: `select_runs`, `add_runs`, run counts, derived columns. Fixed arrays of 256 entries are in `rows_by_rank` (`seg/reader.blood`), `find_hot` (`seg/runs.blood`), `rows_of_runs` and `count_runs` (`query/runs.blood`). Find the rest.

Proof: the differential tests on row groups with 300, 1,000 and 2,048 runs and with one more than the cap. `error_count_by_service` on the hard corpus.

### Phase 4: counts per segment

1. **The footer of a segment holds a table of row counts per (run key, minute).** The run key is (service, name, severity), as in a row group. The table is sparse: a pair without rows takes no space.
2. **It replaces the Minutes chunk everywhere.** A batch in memory fills the same table. Delete `Enc.Minutes`, `C_MINUTES` and their readers.
3. **It answers a count, with or without a time bucket, that filters on and groups by run key fields only.** Whole minutes inside the time range come from the table. The partial minutes at the two ends are scanned as a normal query over that short time range. When both ends fall in one minute, scan the range once. A bucket must start and end on whole minutes. A segment inside the range is answered without a look at its row groups.
4. **Decide which run keys pass the filter with `olly.core.row_matches`** on a record that holds only the key fields, so the table and the oracle share one definition. Do not write a second evaluator.
5. **Bound the table** at a fixed share of the bytes of the segment, 2% to 3%. Above that, keep counts per run key only, and let counts over time use the row group path. Test both sides of the bound.
6. `grid_plan` (`query/grid.blood`) takes its time range from the units today. It must take it from the segments in range, because a segment answered from its table has no units.

Proof: the differential tests with time ranges that start and end inside a minute, inside the same minute, and on minute edges. The count queries of the smoke benchmark on both corpora.

### Phase 5: compaction that joins large segments

1. **A join copies the chunk bytes of each input in one piece.** Chunks of a file lie back to back from offset 0. The new footer shifts the offsets and renumbers the attribute columns, which phase 3 made possible. The indexes merge by phase 1. The template blobs and the count tables merge without a read of rows.
2. **One driver.** Reuse `find_inputs`, the commit protocol, `replaces` and recovery of `store/compact.blood`. Only `merge_segments` chooses: a merge with few rows rewrites them as now, so small row groups become full ones. A larger merge joins.
3. **Policy:** raise the default of `compact_rows` so that a result has at most 256 row groups, 4,194,304 rows. The rule that an input has at most half of that then lets a flushed segment be joined once and never again. Document it in `docs/PLAN.md`.
4. **Budget a join by what it needs**, not by `COMPACT_ROW_BYTES` per row. That check would refuse every join today.
5. It is crash atomic by the same protocol. Extend the simulated-disk sweeps to it.
6. Row groups of a joined segment may overlap in time. Check that every reader allows that, and say so in `docs/PLAN.md`.
7. A joined segment gives exactly the same answers as its inputs, including `seq`, paging cursors and trace lookups. Queries that run during a join keep their snapshot. Retention and the disk ceiling still work.
8. After the load settles the store holds far fewer files than `MAX_OPEN`. Do not change `MAX_OPEN`.

Proof: the crash sweeps, the differential tests on joined stores, the segment counts of the smoke benchmark.

### Phase 6: queries that do not wait behind a flush

1. **A small plan runs on the thread of its request**, without the task pool: an answer from count tables, a plan of one unit, a lookup that the index narrowed to a few row groups. Check first that the HTTP workers are not threads of the task pool.
2. **Background work leaves a core free while a query runs.** One counter for the whole store covers both flush lanes and compaction. While at least one query is active, at most `cores - 1` background workers encode. A worker checks between two row groups, so a query that arrives during a flush waits for one row group at most. With no query active, a flush uses all cores as now.

Proof: the under-ingest columns of the smoke benchmark. Ingest speed with no queries.

### Phase 7: many groups straight to JSON

The HTTP API writes the groups of a grid to JSON without a group value per output row. Run the query once, in one internal function that returns a grid or a table. The library API turns that into its result types as now. The HTTP path writes a grid with the value printers of `olly.api`, and formats each distinct key once.

## Checks that apply to every phase

- The differential tests against the oracle pass with many seeds in a release build.
- Every new on-disk structure has a checksum and length checks. Damaged bytes return an error and never trap.
- No query passes its memory budget because of an index or a table.
- Hostile input: a body with 100,000 different tokens, a row group where every body has a different shape, 70,000 different (service, severity) pairs in one row group, a segment with one row. None may trap.

## Report

Short plain sentences, one fact per sentence.

1. For each phase: what you built, what you dropped and why.
2. A table of every benchmark query on both corpora: hot p50 and p95, cold p50, under-ingest p95, for the baseline and the end. Ingest rows/s. Bytes per row, with the indexes and the count tables listed apart. Segment count. RSS after the hot phase.
3. The final `blood test` line and the seed counts.
4. Every change in `core/`, in public signatures, in formats, in defaults and in `docs/`. Every new dependency.
5. What you would do next, and anything you are unsure about.
