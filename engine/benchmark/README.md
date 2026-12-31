# ClickHouse against Olly Engine

This folder runs ClickHouse on the same generated data and the same 18 queries as Olly Engine. Then it compares the results against Gate 3 of `SPEC.md`. ClickHouse runs with two profiles: `stock` and `tuned`.

## Files

| File | What it does |
|---|---|
| `clickhouse_vm.sh` | Installs everything on a fresh Ubuntu machine and runs the ClickHouse benchmark |
| `olly_vm.sh` | The same for Olly Engine. It runs `bench/run.py` |
| `ch_run.py` | The ClickHouse benchmark. Writes `results/<name>.json`, `.md` and `.schema.sql` |
| `ch_queries.py` | The SQL of each query, one form per profile |
| `chlib.py` | HTTP, staging of the data, control of the server and the collector |
| `equivalence.py` | Checks that ClickHouse and Olly give the same answers |
| `compare.py` | Scores one Olly result against one or two ClickHouse results |
| `tuned-schema.sql` | The schema of the `tuned` profile |
| `clickhouse-config.xml` | Server settings of both profiles |
| `otel-collector.yaml` | The collector pipeline |

The rules that both engines share are in `bench/measure.py`: the states, the sampling, the quantiles, the reports.

## How to run

Run each engine and profile on a machine of its own, as root. `clickhouse_vm.sh` drops the ClickHouse databases `otel`, `otel_collector` and `stage`.

```sh
# Run this once, and use the same number on every machine
echo $(( ($(date +%s) / 86400 - 3) * 86400 * 1000000000 ))

export START_TS=<that number> LOG_ROWS=100000000 SPAN_ROWS=100000000 BACKGROUND_ROWS_PER_SEC=115000,half

NAME=olly-100m engine/benchmark/olly_vm.sh
CH_PROFILE=stock NAME=stock-100m engine/benchmark/clickhouse_vm.sh
CH_PROFILE=tuned NAME=tuned-100m engine/benchmark/clickhouse_vm.sh

# Anywhere, with the three JSON files
engine/benchmark/compare.py olly-100m.json --stock stock-100m.json --tuned tuned-100m.json --name 100m
```

The settings are listed at the top of both VM scripts. Results go to `$OLLY_WORK/results`.

Both scripts use the engine folder they lie in, if there is one. It does not need git. To test changes that are not pushed, copy `engine/` without `build/` to the machine. A script alone clones `OLLY_REF` from GitHub.

`EQUIVALENCE=1` checks the answers on 1M logs and 200k spans before the ClickHouse run. By hand, in `engine/`:

```sh
benchmark/equivalence.py --profile tuned --server build/olly --tool build/ollybench
```

## Method

**Data.** `ollybench` generates the rows from a seed. The same seed, sizes and `START_TS` give identical rows. `CORPUS=hard` selects rows that are more varied and compress less (see below).

**Load.** Spans first, then logs, as fast as the engine takes them.

- Olly gets OTLP/protobuf over HTTP, 5,000 rows per request, 8 connections. After each load the server is stopped, which flushes all rows, and started again. The CPU time of the flush and the merges counts for the load.
- ClickHouse gets Native files with LZ4 over HTTP, 500,000 rows per insert, 4 connections. These sizes were the fastest that we tried on 4 cores. Then the run waits until no merge has run for 10 seconds. It does not use `OPTIMIZE FINAL`.
- The collector path, for `stock` only: OTLP/protobuf to the OpenTelemetry Collector for at least 120 s per signal and at least 5% of the rows. The time runs from the first request until ClickHouse holds every row. The CPU is that of the collector and ClickHouse, with the merges after.

**How the Native files are made.** `ollybench` posts OTLP/JSON to ClickHouse, whose HTTP handler (`clickhouse-config.xml`) parses it into a staging table. Each time slice of that table becomes a file, in the column types of the profile. This is not measured.

**Queries.** The runner records the requests of `ollybench query` and turns them into SQL. So both engines get the same parameters. Each query draws its own parameters, and no two states share a parameter set.

| State | What happens |
|---|---|
| Cold | Before every single query: stop the server, drop the page cache, start the server, which answers only when its tables are loaded. 10 samples per query. The p95 is the worst of them |
| Hot | 5 rounds to warm up, then 30 measured rounds. A round runs every query once |
| Under load, common rate | 5 rounds to warm up, then 30 rounds while logs arrive at the same rate in both engines. Round `i` starts `i` x 20 s after the first one, or at once if the engine is late |
| Under load, half of own peak | The same, at 52% of the engine's own peak log rate, so that at least half is reached. This is the rule of the spec |

- Every engine runs the same rounds with the same parameters. `compare.py` refuses a state in which the rounds differ.
- The data end at midnight UTC, and the logs that arrive under load have the present time. So every query reads the same rows in every state. The later rows are in another day partition of ClickHouse, which never merges with the queried ones. Olly's segments usually cover at most an hour.
- Both phases under load start with exactly the loaded rows. Olly gets back a copy of its data folder. ClickHouse drops the later partitions. The runners check the row counts before and after.
- The rate is measured while the queries run. Below 95% of the common rate, or below 50% of the own peak, the runner records a problem, and `compare.py` refuses the run.
- A query has 60 s. A client waits 5 s longer. ClickHouse queries that do not stop by themselves are then cancelled. After 3 timeouts of a query in a state, both runners leave out its other rounds, and its quantiles count as incomplete. `/trace/{id}` of Olly has no time limit of its own, so there only the client's limit holds.
- Latency is the HTTP round trip with the whole answer read. Olly's includes the waits after a busy reply. Quantiles use the nearest rank.
- A query with fewer than 5 samples in a state is marked `(few)`.

**Memory.** RSS once per second, and `VmHWM`, the highest RSS that the kernel saw. `VmHWM` is set back at the start of each phase. The score uses `VmHWM`.

**Disk.** Olly: the segment files of a signal, and `du` of the data folder for both signals. ClickHouse: the active parts of the data tables. The report also shows `du` of the whole ClickHouse folder. It is measured before the background rows are prepared. The score uses the logs alone, and logs and spans together.

**Score.** `compare.py` judges the states that the spec names, at p95:

| Item | States that count |
|---|---|
| 3C triage, 3E trace lookup, 3F aggregation | hot, both states under load |
| 3D full-text search | cold, both states under load |
| 3G memory | both states under load |

An item passes when every query reaches the target in every state that counts. A query with a timeout or an error on either side does not pass. The other states are shown for information. `compare.py` refuses the runs when they differ in corpus, start time, sizes, rounds, rates or number of CPUs, when the two ClickHouse profiles differ in server settings or fsync, when a phase, a query or a round is missing, when a runner recorded a problem, or when the number of results of any round differs.

A verdict needs the `tuned` profile and at least 100M logs and 100M spans. Smaller runs give the same tables as a diagnostic, without a verdict.

## The two profiles

Both profiles use the query settings of ClickHouse as they come, with a time limit of 60 s. The query cache is off, which is the default. The query condition cache is on, which is also the default. It helps ClickHouse when a condition repeats. The server settings of both are those in `clickhouse-config.xml`, and `clickhouse_vm.sh` removes any other file next to it. They let the server answer only after its tables are loaded (`async_load_databases` off), lower the log level to `information` and turn off `trace_log`, `text_log` and `processors_profile_log`. With the package's settings the server used more CPU, and a stop took minutes.

**`stock`** is the schema that the collector's ClickHouse exporter creates, unchanged. It has 8 text indexes on logs and 7 secondary indexes on spans.

**`tuned`** is `tuned-schema.sql`: one schema for the whole workload, without knowledge of the parameters of the queries. It keeps the sort key of the logs, the partitions, the materialized columns and the codecs of the exporter. We loaded each variant with 10M logs and 10M spans. Times are medians of 7 hot runs in ms.

| Difference from `stock` | Kept | Measured |
|---|---|---|
| Binary ids: `FixedString(16)` and `FixedString(8)` instead of hex text. The span id of spans has no codec | yes | Part of 58.8 instead of 92.0 bytes per span. Olly stores binary ids too |
| Spans sorted by `(TraceId, Timestamp)`, without any index | yes | `spans_by_trace_id` 9 instead of 17 ms. 58.8 bytes per span |
| Spans in the exporter's order, with a projection of row offsets by `TraceId` | no | 21 ms, 72.9 bytes per span with `ZSTD(1)` |
| Spans in the exporter's order, with a bloom filter on `TraceId` | no | 20 ms |
| Bloom filter instead of a text index on the `TraceId` of logs | yes | 0.1 instead of 2.2 bytes per row. `trace_endpoint` 13 instead of 21 ms, together with the span order |
| Counts by service, severity and minute as a projection on logs | yes | 0.02 bytes per row. `count_by_severity` 11 instead of 72 ms, `count_by_service_minute_all` 36 instead of 136 ms. Olly keeps such counts too |
| `ZSTD(1)` instead of `ZSTD(3)` | no | 4% more bytes for logs and 9% for spans, and `rare_attribute_newest_100` took 125 instead of 102 ms |
| `set` index on `SeverityNumber` | no | No query got faster |
| Attributes as `JSON` columns | no | In an earlier version. Fewer bytes and a faster `distinct_users_by_service` (156 ms), but most queries that return rows were 1.4 to 2.5 times slower than `stock` |

Indexes of `stock` that `tuned` leaves out, in bytes per row:

| Index | Bytes per row | Why it is left out |
|---|---|---|
| logs `idx_log_attr_value`, `idx_log_attr_key` | 8.8, 1.6 | `rare_attribute_newest_100` took 138 ms with them and 146 ms without. A value that is on 1 of 1,000 rows is in most granules |
| logs `idx_res_attr_key`, `idx_scope_attr_key`, `idx_scope_attr_value` | 0.5, 0, 0 | No query uses them |
| spans `idx_trace_id` | 6.2 | The sort key does its work |
| spans `idx_span_attr_items`, `idx_span_attr_key`, `idx_res_attr_items`, `idx_res_attr_key` | 13.7, 0.5, 3.6, 0.5 | No query uses them |
| spans `idx_duration`, `idx_lower_span_name` | 0, 0 | No query uses them |
| the table `otel_traces_trace_id_ts` with its materialized view | 2.9 per span | The sort key does its work |

`tuned` keeps `idx_lower_body` (31.0 bytes per row) and `idx_res_attr_value` (1.8). Without the second one `pod_newest_100` took 27 instead of 15 ms. We did not evaluate cheaper indexes on the body. Turning `mlock_executable` off changed neither the RSS nor the cold times, so it stays on.

## The SQL of each query

Each query has one fixed form per profile. We chose it on 10M logs and 10M spans, with a warm page cache and the query condition cache off. Times are the median and the slowest of 6 parameter sets, in ms. The `tuned` column is from an earlier version of that profile, with `JSON` attributes on logs. It chose the same forms. The timings of single queries vary by several ms. **Bold** is the chosen form.

| Query | Form | stock | tuned |
|---|---|---|---|
| `pod_newest_100` | **materialized column and `has(mapValues(...))`** | 16, 25 | - |
| | materialized column alone | 25, 34 | - |
| | `ResourceAttributes['...']` | 24, 34 | - |
| `rare_attribute_newest_100` | **`LogAttributes['...']`** | 138, 164 | - |
| | with `has(mapValues(...))` as well | 134, 161 | - |
| | without indexes | 146, 171 | - |
| `substring_in_token_newest_100` | **`positionCaseInsensitive(Body, x) > 0`** | 27, 49 | 20, 22 |
| | `Body ILIKE` | 27, 44 | 20, 29 |
| | `lower(Body) LIKE`, by the text index | 177, 194 | 195, 210 |
| `rare_phrase` | **`hasAllTokens` with the inner words, and `position(Body, x) > 0`** | 27, 27 | 38, 39 |
| | `lower(Body) LIKE` and `Body LIKE` | 27, 37 | 39, 40 |
| | `hasPhrase` with the inner words, and `position` | 27, 27 | 39, 40 |
| `rare_token` | **`hasAllTokens` and `match` for the exact word** | 21, 22 | 38, 39 |
| `request_id` | **`hasAllTokens` and `match`** | 29, 34 | 40, 42 |
| | `hasToken` and `match` | 29, 33 | 38, 47 |
| | `lower(Body) LIKE` and `Body LIKE` | 338, 352 | 298, 308 |
| `count_common_substring` | **`positionCaseInsensitive(Body, x) > 0`** | 507, 540 | 513, 542 |
| | `lower(Body) LIKE`, by the text index | 254, 320 | 236, 282 |
| | `lower(Body) LIKE` without indexes | 487, 489 | 486, 489 |
| `spans_by_trace_id` | **condition on `TraceId`**, by the text index or the sort key | 13, 20 | 9, 11 in the final schema |
| | lookup table, two subqueries | 19, 26 | - |
| | lookup table, one `WITH` tuple | 16, 22 | - |
| `count_by_service_minute_1h` | **rows** | 18, 22 | 19, 19 |
| | whole minutes from the projection | - | 22, 24 |
| `count_by_service_minute_all` | **stock: rows** | 127, 131 | 128, 130 |
| | **tuned: whole minutes from the projection, partial minutes from the rows** | - | 31, 33 |
| `count_by_severity` | the same two forms | 71, 72 | 9, 9 |
| `error_count_by_service` | the same two forms | 52, 54 | 9, 9 |
| `distinct_users_by_service` | **`uniqCombinedIf` over the map** | 441, 444 | - |
| | `uniqIf` over the map | 457, 462 | - |
| `span_duration_by_service` | **`quantileBFloat16`** | 89, 91 | 89, 90 |
| | `quantileDD(0.01)` | 114, 118 | 113, 114 |
| | `quantileTDigest` | 141, 142 | 140, 140 |
| | `quantile` | 86, 88 | 86, 87 |

- **`count_common_substring` does not use the fastest form at 10M.** In two earlier runs at 100M logs, the text index needed more than 160 s for one of the four needles, and the scan always took about 4.4 s. So we fixed the scan.
- **Accuracy of the p99**, as the largest relative error per service and day: `quantileBFloat16` 0.73%, `quantileTDigest` 0.19%, `quantileDD(0.01)` 1.05%, `quantile` 5.5%. Olly may be 1% off.
- **`request_id`** is a search for a whole word in both engines, because an id is one. Before, it was a substring search. Olly could then use its token filter only because the id is as long as the longest hex word of the row group.
- **`trace_endpoint`** is one request in both engines. For ClickHouse it is a `UNION ALL` of the spans and the logs. Both halves carry the time range of the request. Bounds from the spans would lose logs that lie outside of them.
- The exact match of a word is needed because the index splits at `_`, and Olly does not.

## The hard corpus

`CORPUS=hard` keeps the services, the pods and the queries, and changes the rows: 2,480 message shapes instead of 62, opaque user ids of 22 letters and digits, 32-digit ids and 64-digit digests in bodies, JSON and multi-line bodies, half of the addresses IPv6, all 24 severities, more than 255 pairs of service and severity, and 5% of the rows up to 5 minutes late. It is a check of how much the result depends on the data.

## Results at 10M logs and 10M spans

`results/10m-run4-summary.md` and the two `10m-run4-*-comparison.md` files. This is a diagnostic: all three systems ran on one machine, one after the other, with 5 cold samples, and 10 rounds every 10 s under load. `tuned` was at least as fast as `stock` at the hot p95 on 15 of 18 queries, took 75.7 instead of 99.0 bytes per row, and loaded logs 1.3 times and spans 2.9 times as fast.

## Known differences in fairness

In favour of Olly:

- The corpus is made by Olly's own tool. The standard corpus has few message shapes, which suits Olly's templates.
- Olly accepts OTLP itself. ClickHouse needs a collector for that, on the same 4 cores.
- We know Olly well. We tuned ClickHouse for a few hours, and an expert may do better. We tried no other sort key for logs and no cheaper index on the body.
- The projection serves whole minutes only through SQL that splits the range. A user has to write that SQL.

In favour of ClickHouse:

- The rows of a direct insert are in ClickHouse's own format before the measurement. Olly decodes OTLP during the measurement, and the load generator makes the rows on the same cores.
- Olly syncs its log to disk before it acknowledges a batch. ClickHouse does not sync an insert. `RUN_ARGS=--fsync` turns that on, but we have not measured it.
- The background rows of ClickHouse are ready-made files in inserts of about 100,000 rows. Olly gets OTLP batches of 5,000 rows, which `ollybench` makes during the queries.
- Three system log tables are off.
- The spans of `tuned` are sorted by trace. That is ideal for the queries of this suite. A search for the recent spans of a service would have to read whole days.
- The queries know that the inner words of a phrase are whole words, and use the index for them.

Neither:

- The latency of ClickHouse is measured by a Python client, that of Olly by a compiled one. A `SELECT 1` takes 0.8 ms with the Python client, server time included.
- No query reads rows that have just arrived. The states under load measure how much the ingest slows down queries on older rows.
- At half of the own peak, the engine with the faster ingest gets more background rows.
- The background load of ClickHouse repeats 60 s of generated logs with later timestamps. That of Olly does not repeat.
- Machines of one type can differ in speed.
- Distinct counts and the p99 are estimates in both engines. The equivalence check allows 4% and 2% between them.
