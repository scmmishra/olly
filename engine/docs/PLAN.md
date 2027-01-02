# Olly Engine: architecture plan (draft v0, for review)

Goal: pass as much of `../SPEC.md` as one night allows, with the Gate 3 performance targets driving the design. Language: Blood 0.0.28 (pre-alpha). One package, one binary.

## 1. Data model

One physical row shape for every signal. Each signal (logs, traces, later metrics) is its own table.

| Slot | Type | Logs | Spans |
|---|---|---|---|
| `ts` | i64 ns | time_unix_nano (observed time if 0) | start time |
| `seq` | u64 | ingest sequence, tie-break for equal `ts` | same |
| `dur` | i64 | 0 | end - start |
| `num1` | u8 | severity_number | kind |
| `num2` | u8 | 0 | status code |
| `trace_id` | 16 bytes or empty | same | same |
| `span_id` | 8 bytes or empty | same | same |
| `parent_id` | 8 bytes or empty | empty | parent span |
| `service` | str | resource `service.name` | same |
| `name` | str | severity_text | span name |
| `body` | str | log body | status message |
| attrs | list of (key, Value) | resource.*, scope.*, record attrs | same |

`Value` is `Str | Int(i64) | Float(f64) | Bool`. Arrays, kvlists and bytes are stored as a JSON string. Attribute keys are plain strings: `resource.<k>`, `scope.<k>`, and the bare key for record attributes.

Type heterogeneity: one key can hold several types. Each (key, type) pair is its own column. Comparison rules: numbers compare with numbers (int and float mix), strings with strings, bools with bools. A comparison across kinds is false, except `!=` which is true. These rules are fixed and documented.

## 2. Write path

1. HTTP handler reads the body (OTLP protobuf, OTLP JSON, NDJSON; gzip or zstd).
2. It decodes the body into a `RowBuf`: one byte arena holding compactly encoded rows, plus an offsets array. No per-row heap objects. Records outside the lateness window (default 24 h) are rejected and counted for OTLP partial success.
3. Under one short lock: append a WAL entry and append the rows to the active memtable. Order in the WAL equals order in the memtable, so `seq` is the same after replay.
4. Group commit: the request waits until an fsync covers its WAL offset. Then it returns 2xx.

**WAL entry = the raw request.** The entry holds `{recv_time_ns, signal, format, content-encoding, body bytes as received}` with a length and a checksum. Replay runs the normal decode function with the stored `recv_time_ns`, so the same records are accepted. There is no second row codec for the WAL.

**Memtable.** `RowBuf` per signal, append only. Every 4096 rows it records a chunk with min and max `ts`. When the memtable passes a row or byte limit it is frozen, and a background task flushes it.

**Generations and crash safety, with no manifest.** Each memtable generation `G` has exactly one WAL file `wal/G.wal`. A flush writes `seg/<signal>-G-<part>.seg` files (write to a temp name, fsync, rename, fsync the directory), then deletes `wal/G.wal`. Deleting the WAL file is the commit point. Recovery rule: if `wal/G.wal` exists, delete every segment of generation `G` and replay the WAL. Otherwise the segments of `G` are live. A torn entry at the tail of the last WAL file was never acknowledged, so replay stops there. A bad checksum anywhere else is reported as an integrity error.

A flush splits rows by hour of `ts`, one segment per hour, so TTL can drop whole files close to their expiry.

## 3. Segment file

Immutable, columnar. A segment is a list of row groups (section 8, items 6 and 7). Row groups in one segment have ascending, non-overlapping `ts` ranges.

Each row group stores one compressed chunk per column, each with a checksum:

- `ts`: delta encoded. `seq`: delta encoded. `dur`: varint. `num1`, `num2`: bytes.
- `trace_id`, `span_id`, `parent_id`: fixed width, concatenated.
- String columns (`service`, `name`, string attrs): dictionary per row group when few distinct values, else lengths plus bytes.
- `body`: template encoding. The tokenizer splits on separators. A token containing a digit is a variable. The template is the body with variables replaced by a marker byte. The chunk stores three parts that can be read separately: the template dictionary, the template id per row, and a blob of variables per row.
- Attribute columns: one per (key, type), with a presence bitmap when sparse.

Footer (compressed, checksummed), kept in memory per open segment: for each row group the row count, min and max `ts`, and for each chunk its offset, length, encoding and a small statistic. For numeric columns the statistic is min and max. For low-cardinality string columns it is a 64-bit fingerprint (one bit per hash of each distinct value), which lets `service = X` skip a row group without reading it. A string column with 33 to 512 distinct values has a small Bloom filter over them as well, which does the same for `pod = X`.

Per segment, a key index of its trace ids (section 8, item 10).

## 4. Read path

A query names a signal, a time range, a filter tree, and either a row request (order by ts, limit, cursor) or an aggregation.

- **Sources:** active memtable, frozen memtables, segments whose `ts` range overlaps.
- **Segments:** prune row groups by time, then by footer statistics. Evaluate the filter per row group into a selection bitmap, column at a time. Decode only the columns the filter and the output need.
- **Memtable:** see section 8, item 3.
- **ts DESC LIMIT N:** visit sources newest first and keep a top-N heap on (`ts`, `seq`). Stop when no remaining source can hold a newer row than the heap's last entry. The cursor is the (`ts`, `seq`) of the last row returned.
- **Substring search on body:** check each template in the dictionary. If the needle is inside the static text, every row with that template matches and no variable data is read. If the template has no variables, no row matches. Otherwise rebuild the candidate rows and search them. For a needle that is a single token, search the variables blob of the row group first and skip the group on no hit.
- **Trace lookup:** read one bucket of the key index per segment, then only the row groups that hit.
- **Aggregation:** per row group partial results keyed by the encoded group key, merged at the end. Row groups run in parallel. COUNT, SUM, MIN, MAX, AVG are exact. COUNT_DISTINCT keeps a set of 64-bit hashes. Quantiles use a DDSketch (relative error 1%).
- **Limits:** each query has a deadline and a memory budget, checked between row groups. Cancel is a flag checked at the same points.

## 5. Other parts

- **Live tail:** each subscriber has a filter and a bounded queue. After ingest, new rows are tested against each filter. A full queue increments a drop counter, and the subscriber gets a "dropped N" event. Transport: Server-Sent Events.
- **Retention:** a sweeper deletes segments whose max `ts` is past the TTL. Queries also filter by the TTL cutoff. With `--max-disk-bytes` it either deletes the oldest segments or rejects writes, by configuration.
- **Backpressure:** if memtable bytes plus frozen bytes pass the memory limit, or the WAL write fails (ENOSPC), ingest returns 429 or 503. Existing data stays queryable.
- **Observability:** `/healthz`, `/readyz`, `/metrics` (Prometheus text), `/stats`.
- **API:** `POST /v1/logs`, `POST /v1/traces` (OTLP), `POST /v1/ndjson`, `POST /query`, `GET /trace/{id}`, `POST /tail`. OTLP/gRPC only if the Blood `grpc` package can serve it. Metrics signal only if time allows. Profiles are out.

## 6. Tests and benchmarks

- **Gate 1:** property tests. Generate random records, ingest them through the real path (memtable and flushed segments), run random queries, compare with a brute-force evaluator over the decoded records.
- **Gate 2:** an out-of-process harness sends batches, records acknowledged ids, sends SIGKILL at random times, restarts, and checks that every acknowledged id is present and no row is corrupt. It also truncates and corrupts WAL tails and temp files between restarts. In-process tests inject ENOSPC through a wrapping `Fs` layer if Blood allows it.
- **Gate 3:** a Blood load generator and query driver. Dataset as large as disk and time allow (15 GB free), target 100M log rows and 20M spans. Compare with ClickHouse numbers taken from public benchmarks (`notes/clickhouse-baseline.md`).
- **Gate 4:** a shortened soak (tens of minutes, not 24 h), reported as such.
- **Gate 5:** `docs/API.md`.

## 7. Build phases

0. Core types and the `RowBuf` codec, query AST, row evaluator (orchestrator writes this).
1. In parallel: OTLP/NDJSON decoders and encoders. Segment writer and reader. Brute-force oracle and query JSON.
2. Store: WAL, memtable, flush, recovery, retention. Query execution over memtable and segments. Gate 1 tests.
3. Server: HTTP endpoints, tail, metrics, backpressure, shutdown, CLI.
4. In parallel: crash harness. Load generator and benchmark. API docs.
5. Profile and tune against the Gate 3 table.

## 8. Decisions after review (v1). These override the sections above.

Sources: Neon's review, and the scout notes in `docs/notes/`.

1. **WAL entry = an encoded batch**, not the raw request (`wal/entry.blood`, `wal/batch.blood`). The caller of an ingest encodes and checksums the entry before it asks for a commit. The leader of a commit group adds the sequence number and the place in the file, writes all entries at once and syncs once. A zero-length entry is invalid (a zero-filled tail must not pass the checksum). LZ4 on entries was measured and dropped: it halved the WAL, but cost 5% more server CPU and gave no more throughput.
2. **Durable before visible.** One writer task takes pending batches, writes them, syncs with `SyncMode.Stable`, then appends them to the memtable in WAL order, then acknowledges. `seq` is assigned by the writer and stored in the WAL.
3. **Memtable = a list of immutable batches** behind shared handles. Nothing a reader holds is ever reallocated.
   - A batch is columnar (`olly.core.RowBuf`). Its rows lie in (`ts`, `seq`) order. Resource and scope attributes are stored once per group, and a row holds the number of its group. Other attributes are columns by (key, type). Strings are dictionaries, or plain when most of them differ. Bodies are templates and variables from the start.
   - A batch in memory is a segment with one row group (`seg/batch.blood`): it has a footer with statistics, runs, a count table, the keys of its trace ids and of its bodies. They are made on the worker of the request, before the commit lock. Queries, pruning and live tail have one code path for files and batches. The only difference is `RowGroup.mixed`: the rows of a run do not lie side by side in a batch.
   - Small neighbouring batches are merged after the commit, so one-row requests do not leave one batch per row.
   - Memory limits count the bytes that a batch really holds, summaries included, until nobody holds it any more: a slow query keeps the batches of its snapshot in memory after their flush. The disk ceiling counts the bytes of its WAL entry.
   - A flush gives handles to the segment writer. It copies no batch. `seg/gather.blood` collects the columns of a row group from the batches, and maps their dictionaries instead of hashing every row.
4. **Generations.** `wal/<G as 16 hex digits>.wal`. The next WAL file is created and the directory synced before the old one is deleted, so the highest `G` is always on disk. A flush writes every signal's segments for `G`, syncs, renames, syncs the directory, then deletes `wal/G.wal`. Only the highest `G` may have a torn tail. At startup each WAL file is replayed into a frozen memtable and flushed; ingest goes to a fresh `G`.
5. **Segments stay readable while deleted.** A segment object holds its open file. Retention removes it from the list and unlinks the file. A running query keeps its handle.
6. **Row groups of 16384 rows** (constant `RG_ROWS`). The row groups that one flush or rewrite makes have non-overlapping `ts` ranges in ascending order. Those of a joined segment may overlap and come in any order, so no reader relies on either: a row query takes the row groups of all segments from one heap by their best row, and the rest look at every row group by itself. Inside a row group the rows are cut into runs: one run per (service, name, `num1`), at most `max(255, rows / 8)`, each in (`ts`, `seq`) order. Readers must not assume any other row order. Tests write files with shuffled runs to check that.
   - The place of a row in (`ts`, `seq`) order is its rank. `ts`, `seq`, `trace_id`, `span_id` and `parent_id` are stored in rank order, all other columns in row order. One column holds the run of every rank, which is enough to go from one order to the other.
   - Above that many, there is a run per service. The number of a run takes one byte up to 256 runs and two above.
   - A column that follows from the runs is stored as one value per run: in the footer up to 1 KB, else in a chunk. The footer names the source of every derived column. A filter on such columns picks whole runs. Counts, sums and quantiles by them work on runs. A newest-first query walks the ranks from the end.
   - **Count table** (`seg/counts.blood`, `query/counts.blood`). The footer of a segment, and a batch in memory, holds the rows by (run key, minute) as a sparse table. It takes at most 1/40 of the bytes of the segment, or 1 KB. Above that it holds the rows per run key only, and above that nothing. It answers counts that filter on and group by service, name and severity, over all time or in buckets of whole minutes, without a look at the row groups. The minutes that the time range cuts are scanned as a query over that short range. The filter is decided once per run key by `olly.core.row_matches`.
7. **Chunk encodings** (`seg/cols.blood`, `seg/slots.blood`, `seg/times.blood`). The writer picks an encoding from byte counts and compresses once. Entry numbers of more than one byte are whole values when their order repeats, else byte planes. Two cases are made twice, because a wrong guess costs bytes: string columns between the clear cases of a dictionary and none, and columns of templates that few strings share. A part that did not shrink is tried again with padding (0.7 to 1.4 bytes per row). Row groups of a segment are encoded in parallel. Layout: a chunk is cut into parts that are compressed one by one (`seg/parts.blood`). Large parts hold 2048 values, so a fetch expands only the parts with its rows. A part is stored raw when zstd does not shrink it, and read without a copy. The parts lie in blocks of 4 KB or more, each with a checksum in the table of the parts. The checksum of a chunk in the footer covers that table. So a fetch reads and checks only the blocks it needs, and damage in any block still fails every read that uses it. A fetch reads small chunks that lie within 64 KB of each other at once, and of a large one only what it needs. `ts` is stored as whole seconds and the nanoseconds after them. A dictionary stores the rows of every entry.
   - IP addresses are bytes, IPv4 and IPv6 in one column with a kind per value. An address is stored as one only when its text comes back byte for byte. IPv6 with leading zeros keeps the number of digits of each group.
   - A parent id is stored as "the n-th earlier (or later) span of the same trace". A string column with one value per trace, such as a user id, is stored as one value per trace and a bitmap of the rows that have one.
   - `hi` of a string chunk is the length of its longest value. A row query proves with it that a page fits its memory budget without a look at the values.
8. **Body templates have two marks** (`core/split.blood`): 0xFF is a variable of one token, 0xFE is a span, which may hold any bytes. Bodies are valid UTF-8, so neither can occur. A token is a maximal run of token bytes (`olly.core.is_token_byte`). The byte of a template on each side of a mark is a separator. The first pass makes a variable of every token with an ASCII digit. The second pass (`seg/merge.blood`) joins templates that differ in words only, and makes a variable that never changes part of the template. It is left out when most bodies have a template of their own, where it finds next to nothing. The third pass (`seg/spans.blood`) makes spans, and only for templates with less than 16 rows: first of word runs and of everything after a line break, then also of quoted strings. Spans on all templates were measured in iterations 3 and 5 and make the standard corpus worse, because numbers and ids inside a span lose their compact form.
9. **Core duration summaries** (`core/sketch.blood`, `seg/durs.blood`, `query/durs.blood`, segment format version 7). Trace segments store a compressed `DurTable` blob keyed by `(service, name, num1, num2)` with exact `(count, sum, min, max)` and an `olly.core.Sketch` (logarithmic histogram buckets, <= 0.79% relative error). Tables past `MAX_DUR_KEYS` (2048) or `max(bytes / 50, 16 KiB)` are omitted. Duration aggregations filtering and grouping only on `(service, name, num1, num2)` (no time buckets, no `IdEq`) read the `DurTable` directly without scanning `C_DUR`; when a quantile is requested, a pre-pass identifies groups with total `<= 4096` across `DurTable` segments and scans only those rows via a targeted filter so small-group quantiles stay exact.
10. **Stream-direct body counts and `FORM_WORDS` counts** (`seg/slots.blood`, `seg/reader.blood`, `seg/pick.blood`, `seg/parts.blood`, `query/text.blood`, `query/filter.blood`). `FORM_WORDS` stores per-word counts `ints(k)` in a separate part before the index planes, and only rejects a stream when distinct values exceed `min(MAX_WORDS, len / MIN_REPEATS)` (removing the early `TRY_WORDS` bailout so medium-cardinality streams keep `FORM_WORDS`). `FORM_TEXT` probes raw entry bytes inside `Lazy` before decoding lengths (zero-copy), and `lazy_find` coalesces whole-part mixed ranges once into `z.raw`. `Segment.search_vars` and `Segment.count_streams` coalesce header and first-block filter reads via `filter_streams`, and `count_streams` runs a single-pass hybrid over `C_BODY_VARS`: direct streams (exclusive single slots of open `SEARCH` templates) are counted from `FORM_PREFIXED` prefixes or zero-copy `FORM_WORDS` dictionaries + per-word counts without reading index planes or `C_BODY_IDS`, while indirect streams read only index planes for matching `FORM_WORDS` streams and fetch `C_BODY_IDS` at most once at the end if an indirect stream matched (`StreamCount.WithIds`).
   - Every row group stores its bodies as templates. A template with less than 4 rows, or past 128 KB of templates in the row group, is dropped. The bodies of all dropped ones go to one template that is a single span, with a text stream of its own.
9. **Search on templates** (exact, `query/text.blood`):
   - Needle found inside a template's static text: every row of that template matches.
   - Needle is one run of token bytes: besides static hits, a row matches only if one of its variables holds the needle (as a whole token, for `Token`). Each stream of variables that can hold the needle is decoded once. Streams that cannot are skipped from their `kind`, and streams of text from a filter over their trigrams.
   - Needle has a separator byte: it lies inside one span, or the template says where it can touch static text. For that, read the needle along with the template. Separators must match exactly. A needle token must equal a static token or sit on a variable, and a span may hold whatever is left. The first and the last token may be a part of one. When nothing fits, a search of the variables decides the rows. When something fits, the rows that the search does not find are rebuilt, but only those where a variable holds the longest token of the needle that the static text lacks. To find the templates fast, take the token of the needle that a variable may hold in the fewest row groups. Outside those row groups, only templates with that token in their static text can match.
   - Case-insensitive: the same on ASCII-lowercased bytes. Regex: rebuild and match, except templates with no variables, which are decided once.
   - A count that only static text and the template of whole bodies decide adds the stored rows and the hits in that one stream. It reads no template ids.
   - **Body index** (`seg/textindex.blood`), a key index over every body. Keys are the tokens of a body and the trigrams of its tokens, in small letters. The flag of a key says that a variable holds it; without the flag only static text does. Every token inside a span counts as a variable. Plain hex variables have no trigrams, and those of up to 4 digits no key: the footer holds the length of the longest plain hex variable of each row group instead.
   - A search asks the body index before it opens anything else of a segment: whole tokens of the needle first, then the trigrams of its first and last token when those may be parts. The row groups that are left go through the filter tree with the same three-valued logic as the footer statistics, so `Not` and `Or` keep what they must.
   - **Template index** (same file): the templates of the segment and the rows of each template per row group. An aggregation with a search that leaves more than 4 row groups of a segment reads it. It drops row groups and answers counts that static text decides. Row queries, and searches that leave fewer, read the templates of the row groups they look at. The body index is not cached. Template indexes stay in memory up to 64 MB per signal, because without them a count that static text decides took four times as long.
10. **Key index** (`seg/keyindex.blood`): one structure that maps the hash of a key to the row groups of a segment that may hold it. A hash has 29 bits in every segment, so an absent key finds less than one wrong row group in 100M rows, and two indexes merge without the rows. The keys are cut into buckets of about 4 KB by their top bits. The footer holds the ends of the buckets. A lookup reads one bucket and checks its checksum. There is no cache. Trace ids use it: a batch in memory keeps the sorted hashes of its ids.
11. **Split by hour only when a flush spans more than one hour and files are ever deleted**, which is with a TTL or a disk ceiling. Otherwise a flush writes one segment per signal.
    - **Merging segments** (`store/compact.blood`). A tick that found nothing to flush merges neighbours in time of one signal. Results of up to 524,288 rows (an eighth of `Config.compact_rows`) are rewritten from at least 4 files, so small row groups become full ones. Larger results are joined (`seg/join.blood`): the chunks are copied as they are, and only the footer, the indexes, the templates and the count table are merged. A joined segment has at most 4,194,304 rows (`compact_rows`) and 256 row groups.
    - An input has at most half of the rows of the largest result. A join waits until its result has more than that half, so a flushed segment is joined once and never again. Two cases do not wait: a limit ends the run of files, or no rows are in memory. Then 4 files are enough. With a TTL the result spans at most an hour, so expired rows leave the disk within an hour. With a disk ceiling it takes at most a sixteenth of it.
    - The footer of the new file names the files it replaces, with the checksum of their footers. Its rename is the commit point. A start that finds both deletes the replaced ones. A merge starts only when no file waits to be deleted and no WAL file of an input's generation is left.
    - A segment that mixes expired and live rows stays until its newest row expires. Queries hide the expired rows by the cutoff, as in any segment.
    - A rewrite takes about 500 bytes of memory per row. A join takes 16 MB and a few times the size of the footers and the templates. Both count against the memory ceiling, and a merge starts only when it fits.
    - **Background work makes room for queries** (`seg/gate.blood`). Flushes and merges share one counter of workers. While a query runs, and for 100 ms after it, at most half of the cores encode in the background. A worker checks between two row groups. Without queries a flush uses all cores: when the queries end while it runs, its workers come back. They also come back when the rows that wait for a flush take more than a quarter of the memory ceiling, whatever queries run. The row groups of a file are written in order as they finish, so a flush does not hold the whole file. The HTTP workers are tasks of the same pool as the flush, so a request that arrives during a flush can wait for one row group. A query whose work is one unit, count tables, or an index lookup in at most 8 segments runs on the thread of its request.
12. **Fault injection**: use `std.sim.SimDisk` / `std.sys.SimFs` (power loss, torn writes, ENOSPC, EIO) for in-process crash tests. No custom `Fs` wrapper.
13. **Quantiles**: exact up to 4096 values per group, then a DDSketch-style log histogram (1% relative error). Sums are f64.
14. **Cut**: OTLP/gRPC, the metrics signal and profiles.
15. **Counts by time bucket** use a plain table of (group, bucket) when the query has at most 65,536 buckets (`query/grid.blood`). The HTTP API writes such a table to JSON without a value per group: each key and each bucket is formatted once. Results of many groups are written in pieces at the same time.
16. **Distinct counts** work on numbers when a column is stored as a prefix and numbers. The hash of a string that ends in a decimal number is made of the text before it and the number, so both ways agree.
