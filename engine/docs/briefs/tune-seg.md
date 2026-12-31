# Brief: smaller segments (`seg/`)

Agent name: `tune-seg`. Folder: `seg/`. Read `docs/AGENT_BRIEF.md` first and follow it (private copy at `/Users/shivammishra/scmmishra/olly/.work/tune-seg`, copy `seg/` back when green). Read all of `seg/` (start with the layout comment in `format.blood`, then `writer.blood`, `ints.blood`, `cols.blood`, `reader.blood`) and `seg/bench/bench.blood`. Other agents are changing `query/` and `store/` at the same time; they call the reader API, so the public reader and writer signatures must not change. Bump the format version; old files need not be readable.

Baseline, measured by the previous agent on 1M synthetic log rows (`blood build olly.seg.bench.main -o /tmp/segbench && /tmp/segbench`): 29.8 bytes per row. Shares: body 7.31 B/row (variables 22.8%), trace_id 4.67, ts 4.00, a float attribute `duration_ms` 3.60, `user.id` 3.50, span_id 2.79, the rest small. The standard zstd has no levels.

## Changes, in this order. Measure bytes per row after each and keep a change only if it helps.

1. **`ts`**. Today one fixed width is chosen per row group, so one large gap widens every delta. Store deltas so that an outlier costs only itself: for example zigzag varint of delta-of-delta, or delta minus the row group's median delta. First divide out a common power-of-ten factor (1000 or 1,000,000) when every value in the row group is an exact multiple. Then let zstd run over the result as today, and keep whichever of the old and new encoding is smaller for the chunk. Expected saving: about 2 B/row. Apply the same outlier-tolerant packing to `seq` and to integer attribute columns if it helps them.
2. **Float columns**. Raw f64 bits compress badly. If every non-NaN, finite value of the chunk round-trips exactly as `round(x * 10^s) / 10^s` for some `s` in 0..=4 (bit-for-bit equal after decoding, and `-0.0` handled), store the scale and the scaled integers with the integer packing. Otherwise store the bytes transposed (all first bytes, then all second bytes, and so on) before zstd, and keep whichever is smaller. Decoding must give back the exact bits in every case. Expected saving: about 2 B/row.
3. **`span_id`**. Check on the bench corpus whether several rows share a span id. If so, encode it like `trace_id` (dictionary plus ids) when that is smaller for the chunk. Random ids do not compress, so also make sure such chunks are stored without a zstd attempt costing write time.
4. **Row group byte cap**. Offsets inside a row group are u32. Close a row group early when its string bytes pass 1 GiB, so no offset can overflow, and add a test with a low test-only cap.
5. **String attribute columns with high cardinality** (`user.id` at 3.5 B/row). Try the cheap options and keep what helps: if every value of the chunk is decimal digits without a leading zero, store them as integers; if values share a common prefix, store the prefix once; otherwise leave as is.

## Checks

- All existing `seg` tests pass, plus new round-trip tests for each encoding with edge cases: one row, all equal, huge gaps, negative and unsorted `ts` within the allowed order, i64 extremes, NaN with different payloads, infinities, `-0.0`, values that almost round-trip, mixed chunks. Corruption tests still return errors and never trap on the new encodings (extend the damage tests to them).
- Run the seeded tests with many seeds in a release build.
- After copying back, run `blood test seg query store` in the main checkout (the other areas read your files); if `query` or `store` fail because of your change, fix your side.
- Report: bytes per row before and after each change with the per-column table, write rows/s before and after, and decode time of `ts` and of a float column for one row group before and after.

Do not change row order inside a row group or the body encoding; a later step may do that.
