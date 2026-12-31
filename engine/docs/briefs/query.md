# Brief: query execution (`query/`, namespace `olly.query`)

Agent name: `query`. Folder: `query/`. Read `docs/AGENT_BRIEF.md` first and follow it. Then read `docs/SEMANTICS.md` (the contract; every sentence is a rule), `docs/PLAN.md` sections 4 and 8, the whole `seg/` folder (the segment reader API you build on; start with its header comment and its tests), `oracle/` (the reference evaluator and the generators `gen_records` / `gen_query` you test against), `api/` (`Patterns` for regexes) and `core/`. Scout notes: `docs/notes/codec.md` sections 3 to 8 (search, maps, numeric loops, sorting, heaps, sketches) and `docs/notes/server.md` sections 2 and 4 (`Shared`, `par_map_dynamic`, what worker callbacks may use).

## What you build

The read side: run a `olly.core.Query` over a point-in-time set of memtable batches and segments and return exactly what `olly.oracle` returns.

```
pub struct Ctl {
    cutoff_ts: i64           // retention cutoff: rows with ts < cutoff_ts are invisible
    deadline_ns: u64         // on the std.perf.now_ns() clock; 0 = none
    max_memory_bytes: u64    // budget for this query's working memory
}
pub shareable service Stop { fn stopped(query_id: u64) -> bool }   // cancel check; provide `Stop.Never` for tests
run_rows(q: Query, pats: olly.api.Patterns, mem: [std.sync.Shared<RowBuf>], segs: [std.sync.Shared<olly.seg.Segment>], ctl: Ctl)
    -> RowsResult needs { std.sys.Fs, std.tasks.Tasks, Stop } fails { olly.core.QueryError }
run_groups(same arguments) -> GroupsResult needs { ... } fails { olly.core.QueryError }
```

Adjust the exact parameter shapes to what compiles well in Blood (for example how a slice of `Shared` handles is borrowed), but keep the two entry points and keep them free of any engine or store dependency: tests build `RowBuf`s and segments directly.

## Requirements

1. **Correctness first.** Results must equal the oracle's for every query: same rows in the same order with the same `seq`, same `next` cursor, same groups in the same order, same aggregate values (quantiles within 1% relative error only once a group has more than 4096 values; exact below). Sources overlap in time arbitrarily, and rows inside a row group are in no particular order.
2. **Segments: column-at-a-time.** For each row group that survives pruning, evaluate the filter into a selection bitmap. Do not materialize rows to filter them.
   - Prune row groups by the time range (after applying `cutoff_ts` and the cursor), then by footer statistics: min/max for numeric comparisons, the 64-bit fingerprint for string equality and `In`, the trace bloom for `IdEq` on `trace_id`. Pruning must be sound: when unsure, read.
   - String comparisons and searches on dictionary-encoded chunks: evaluate the predicate once per dictionary entry, then test ids.
   - An attribute key may have several typed columns in one row group. Apply the kind rules of SEMANTICS (for example `Ne` is true for a present value of another kind, false for a missing one).
   - Body searches use the template parts as described in PLAN section 8 item 9: static hit, single-run needle through the variables blob, multi-run needle through run alignment, then rebuild and verify only the rows of templates that survive. `Token`, `Prefix` and `Regex` need their own exact rules on templates; when in doubt rebuild the row and call the same matching function the row evaluator uses (`olly.core.find_sub`, `has_prefix`, `has_token`, `Patterns.matches`), so there is one definition of a match.
   - `And` evaluates cheap children first and skips the rest of a row group once the selection is empty. `Or` and `Not` combine bitmaps.
3. **Memtable batches: row-at-a-time** with `olly.core.RowEval` and `row_matches`. Skip a batch by its `min_ts`/`max_ts`.
4. **Row queries.** Visit sources in the order that can end early: for descending order, newest `max_ts` first. Keep the best `limit` rows as (ts, seq, source, row). Stop when `limit` rows are held and no unvisited source (segment row group or memtable batch) can hold a row that beats the worst held one. Only then materialize the winners (`Segment.materialize`, `RowBuf.record`). A `LIMIT 100` query over 100M rows must read only a few row groups.
5. **Aggregations.** One partial state per unit of work (a row group or a memtable batch), merged at the end, groups sorted by the SEMANTICS order. Run units in parallel with `std.tasks.par_map_dynamic`. Read only the columns the filter, the group keys and the aggregates need. Fast paths worth having from the start: no filter and `Count` only (answer from row counts without reading columns when the time range covers the row group); a single dictionary-encoded string group key (accumulate in an array indexed by dictionary id, resolve strings once per row group); time bucket keys computed straight from the `ts` column. `CountDistinct` keeps a set of 64-bit hashes of (kind, value). `Quantile` is exact up to 4096 values per group, then switches to a log-bucket histogram with 1% relative error that also handles zero and negative values.
6. **Limits.** Between units check the deadline (`Timeout`), `Stop.stopped(q.id)` when `q.id != 0` (`Cancelled`), and an estimate of working memory against `ctl.max_memory_bytes` (`MemoryExceeded`); more than 1,000,000 groups is `MemoryExceeded`. A segment read error becomes `QueryError.Integrity` (checksum, format) or `QueryError.Io`. Nothing in this code may trap on segment contents.
7. **No hidden costs.** Reuse decode buffers across row groups within a worker. Arithmetic in scan loops uses `@overflow(wrap)` where wrapping is correct (see the notes: plain loops then vectorize).

## Tests (`query/*_tests.blood`)

- Gate 1 differential tests against `olly.oracle.run_rows` / `run_groups` using `olly.oracle.gen_records` and `gen_query`: split the generated records at random between several memtable `RowBuf`s and several segments (write with `olly.seg.write_segment_with` and a small `rg_rows` so there are many row groups; make sources overlap in time; put the same key with different types in different sources), then run many random queries of both kinds and both signals and require equal results. Run with many seeds in a release build and report the seeds and counts. Add paging walks with cursors across sources in both orders.
- Directed tests for each pruning rule proving soundness (a row that matches is never pruned) and effect (a counter of row groups read shows the prune happened): time range, fingerprint, numeric min/max, trace bloom, early stop of `LIMIT`.
- Body search on templates: needles inside static text, inside a variable, spanning static and variable parts, spanning two variables, at the start and end of the body, with separators at the edges, case-insensitive, with Unicode, an empty needle; tokens that are variables and tokens that are static; prefixes shorter and longer than the static head; regexes.
- Limits: deadline, cancel, memory, corrupt segment.
- Measure and report (release build): on about 2M synthetic log rows in segments (realistic shape: 20 services, about 50 templates, 8 attributes, trace ids on a third) the latency of: `service = X` newest 100; `icontains` of a rare static phrase; `contains` of an id that is a variable; `trace_id = X`; count grouped by service and a 1-minute bucket; avg and p99 of a numeric attribute grouped by service. Report rows scanned per second per core for the aggregations.

Final report as the brief says, with final signatures and the measured numbers.
