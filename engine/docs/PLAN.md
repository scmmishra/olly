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

Footer (compressed, checksummed), kept in memory per open segment: for each row group the row count, min and max `ts`, and for each chunk its offset, length, encoding and a small statistic. For numeric columns the statistic is min and max. For low-cardinality string columns it is a 64-bit fingerprint (one bit per hash of each distinct value), which lets `service = X` skip a row group without reading it.

Per segment, one index blob with a bloom filter of trace ids per row group (about 16 bits per distinct id). It is loaded on first use and cached.

## 4. Read path

A query names a signal, a time range, a filter tree, and either a row request (order by ts, limit, cursor) or an aggregation.

- **Sources:** active memtable, frozen memtables, segments whose `ts` range overlaps.
- **Segments:** prune row groups by time, then by footer statistics. Evaluate the filter per row group into a selection bitmap, column at a time. Decode only the columns the filter and the output need.
- **Memtable:** evaluate the filter row by row over `RowBuf`. Chunks give time pruning.
- **ts DESC LIMIT N:** visit sources newest first and keep a top-N heap on (`ts`, `seq`). Stop when no remaining source can hold a newer row than the heap's last entry. The cursor is the (`ts`, `seq`) of the last row returned.
- **Substring search on body:** check each template in the dictionary. If the needle is inside the static text, every row with that template matches and no variable data is read. If the template has no variables, no row matches. Otherwise rebuild the candidate rows and search them. For a needle that is a single token, search the variables blob of the row group first and skip the group on no hit.
- **Trace lookup:** probe the per-segment trace bloom filters, then read only the row groups that hit.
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

1. **WAL entry = an encoded `RowBuf`**, not the raw request. Entry: length, crc32, signal, `base_seq`, key list, offsets, data. A zero-length entry is invalid (a zero-filled tail must not pass the checksum).
2. **Durable before visible.** One writer task takes pending batches, writes them, syncs with `SyncMode.Stable`, then appends them to the memtable in WAL order, then acknowledges. `seq` is assigned by the writer and stored in the WAL.
3. **Memtable = a list of immutable `RowBuf` batches** behind shared handles. Nothing a reader holds is ever reallocated. Small batches may be merged into one `RowBuf` before they are added.
4. **Generations.** `wal/<G as 16 hex digits>.wal`. The next WAL file is created and the directory synced before the old one is deleted, so the highest `G` is always on disk. A flush writes every signal's segments for `G`, syncs, renames, syncs the directory, then deletes `wal/G.wal`. Only the highest `G` may have a torn tail. At startup each WAL file is replayed into a frozen memtable and flushed; ingest goes to a fresh `G`.
5. **Segments stay readable while deleted.** A segment object holds its open file. Retention removes it from the list and unlinks the file. A running query keeps its handle.
6. **Row groups of 16384 rows** (constant `RG_ROWS`). Row groups of one segment have non-overlapping `ts` ranges in ascending order. Inside a row group the rows are cut into runs: one run per (service, name, `num1`), at most 255, each in (`ts`, `seq`) order. Readers must not assume any other row order. Tests write files with shuffled runs to check that.
   - The place of a row in (`ts`, `seq`) order is its rank. `ts`, `seq`, `trace_id`, `span_id` and `parent_id` are stored in rank order, all other columns in row order. One column holds the run of every rank, which is enough to go from one order to the other.
   - A column that follows from the runs is stored as one value per run, in the footer. A filter on such columns picks whole runs. Counts, sums and quantiles by them work on runs. A newest-first query walks the ranks from the end.
   - The footer also counts the rows of every run in every minute. Counts per minute, or per any multiple of it, need no other read.
7. **Chunk encodings** (`seg/cols.blood`, `seg/slots.blood`, `seg/times.blood`): a chunk is cut into parts that are compressed one by one (`seg/parts.blood`). Large parts hold 2048 values, so a fetch expands only the parts with its rows. A part is stored raw when zstd does not shrink it. The checksum covers the whole chunk. `ts` is stored as whole seconds and the nanoseconds after them. A dictionary stores the rows of every entry.
8. **Body template marker is byte 0xFF.** Bodies are valid UTF-8, so 0xFF cannot occur. A token is a maximal run of token bytes (`olly.core.is_token_byte`). A variable is always a whole token, with or without a digit. The first pass makes a variable of every token with an ASCII digit. The second pass (`seg/merge.blood`) joins templates that differ in words only, and makes a variable that never changes part of the template. A row group with too many templates falls back to raw strings.
9. **Search on templates** (exact, `query/text.blood`):
   - Needle found inside a template's static text: every row of that template matches.
   - Needle is one run of token bytes: besides static hits, a row matches only if one of its variables contains the needle (or equals it, for `Token`). Each stream of variables that can hold the needle is decoded once, and streams that cannot are skipped from their `kind`.
   - Needle has a separator byte: read the needle along with the template. Separators must match exactly. A needle token must equal a static token or sit on a variable. The first and the last token may be a part of one. Rows of the templates where this fits are rebuilt and searched.
   - Case-insensitive: the same on ASCII-lowercased bytes. Regex: rebuild and match, except templates with no variables, which are decided once.
   - The text index (`seg/textindex.blood`, one blob per segment, cached up to 512 MB per signal) holds the templates of the segment, the rows of each template per row group, and two Bloom filters per row group over the variables. It drops row groups before any column is read, and answers a count that static text decides without reading a row group. A filter only proves that nothing matches.
10. **Trace bloom filter**: per row group, hashed straight from the id bytes (two u64 halves, double hashing). All blooms of a segment live in one blob, loaded on first use.
11. **Split by hour only when a flush spans more than one hour.**
12. **Fault injection**: use `std.sim.SimDisk` / `std.sys.SimFs` (power loss, torn writes, ENOSPC, EIO) for in-process crash tests. No custom `Fs` wrapper.
13. **Quantiles**: exact up to 4096 values per group, then a DDSketch-style log histogram (1% relative error). Sums are f64.
14. **Cut**: OTLP/gRPC, the metrics signal and profiles.
15. **Counts by time bucket** use a plain table of (group, bucket) when the query has at most 65,536 buckets (`query/grid.blood`). Results of many groups are written as JSON in pieces at the same time.
16. **Distinct counts** work on numbers when a column is stored as a prefix and numbers. The hash of a string that ends in a decimal number is made of the text before it and the number, so both ways agree.
