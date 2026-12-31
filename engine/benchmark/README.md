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
echo $(( ($(date +%s) - 600 - 3 * 86400) * 1000000000 ))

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
| Cold | Before every single query: stop the server, drop the page cache, start the server, wait until it has loaded its tables. 5 samples per query. The p95 is the worst of them |
| Hot | 30 rounds. A round runs every query once |
| Under load, common rate | Rounds for 300 s, while logs arrive at the same rate in both engines |
| Under load, half of own peak | The same, at half of the engine's own direct insert rate. This is the rule of the spec |

- The logs that arrive under load are later than the time range of the queries. So every query reads the same rows in every state. The runners count the rows in the range after each state.
- A background load below 95% of the wanted rate is a problem, and `compare.py` then refuses to score.
- A query has 60 s. ClickHouse queries that do not stop by themselves are cancelled. A query that timed out 3 times in a state is not run again in that state, and its quantiles count as incomplete.
- Latency is the HTTP round trip with the whole answer read. Olly's includes the waits after a busy reply. Quantiles use the nearest rank.
- A query with fewer than 5 samples in a state is marked `(few)`.

**Memory.** RSS once per second, and `VmHWM`, the highest RSS that the kernel saw. `VmHWM` is set back at the start of each phase. The score uses `VmHWM`.

**Disk.** Olly: `du` of the data folder. ClickHouse: the active parts of the data tables. The report also shows `du` of the whole ClickHouse folder.

**Score.** `compare.py` judges the states that the spec names, at p95:

| Item | States that count |
|---|---|
| 3C triage, 3E trace lookup, 3F aggregation | hot, both states under load |
| 3D full-text search | cold, both states under load |
| 3G memory | both states under load |

An item passes when every query reaches the target in every state that counts. A query with a timeout or an error on either side does not pass. The other states are shown for information. `compare.py` refuses to score when the runs differ in corpus, start time, sizes, rounds or rates, when a phase or a query is missing, when a runner recorded a problem, or when the number of results of any run differs.

## The two profiles

Both profiles use the query settings of ClickHouse as they come, with a time limit of 60 s. The query cache is off, which is the default. The query condition cache is on, which is also the default. Both lower the log level to `information` and turn off `trace_log`, `text_log` and `processors_profile_log`. With the package's settings the server used more CPU, and a stop took minutes.

**`stock`** is the schema that the collector's ClickHouse exporter creates, unchanged. It has 8 text indexes on logs and 7 secondary indexes on spans.

**`tuned`** is `tuned-schema.sql`: one schema for the whole workload, without knowledge of the parameters of the queries. It keeps the sort key, the partitions, the codecs and the index settings of the exporter. The differences, measured with 10M logs and 10M spans:

| Difference | Why |
|---|---|
| The log attributes, resource attributes and scope attributes of logs are `JSON` columns, with one subcolumn per key | Olly also stores each key as a column. `distinct_users_by_service` went from 441 to 156 ms and `rare_attribute_newest_100` from 137 to 91 ms. These columns take 6.2 bytes per row less. It costs time when whole rows are returned: `rare_token` went from 21 to 38 ms |
| The attributes of spans stay `Map` | No query of the suite filters on them. As `JSON` they took 6 bytes per row less, but `spans_by_trace_id` went from 15 to 27 ms |
| A projection with counts by service, severity and minute on logs | Olly keeps such counts too. It takes 0.02 bytes per row. `count_by_severity` went from 71 to 9 ms and `count_by_service_minute_all` from 127 to 31 ms |
| No such projection on spans | The span query needs the average and the p99 of the duration. Counts do not help it |

Secondary indexes. The sizes are of the `stock` tables, in bytes per row:

| Index | Bytes per row | Kept | Queries that use it |
|---|---|---|---|
| logs `idx_lower_body` | 31.0 | yes | `rare_phrase`, `rare_token`, `request_id` |
| logs `idx_trace_id` | 2.2 | yes | `trace_endpoint` |
| logs `idx_log_attr_value`, `idx_log_attr_key` | 8.8, 1.6 | no | `rare_attribute_newest_100` with a `Map`: 138 ms with them, 146 ms without. The `JSON` subcolumn needs no index |
| logs `idx_res_attr_value`, `idx_res_attr_key` | 1.8, 0.5 | no | `pod_newest_100` with a `Map`: 16 ms with them, 25 ms without. 23 ms with `JSON` |
| logs `idx_scope_attr_value`, `idx_scope_attr_key` | 0, 0 | no | none. The columns are empty |
| spans `idx_trace_id` | 6.2 | yes | `spans_by_trace_id`, `trace_endpoint` |
| spans `idx_span_attr_items`, `idx_span_attr_key` | 13.7, 0.5 | no | none |
| spans `idx_res_attr_items`, `idx_res_attr_key` | 3.6, 0.5 | no | none |
| spans `idx_duration`, `idx_lower_span_name` | 0, 0 | no | none |
| the table `otel_traces_trace_id_ts` with its materialized view | 2.9 | no | none. The text index alone is faster (see below) |

The server settings are the same as for `stock`. `mlock_executable` stays on, as the package has it: the RSS after a start was 697 MB with it and 698 MB without, and the cold times did not change.

We did not try other codecs, sort keys or partitions. The trace and span ids are random, so their columns cannot get much smaller.

## The SQL of each query

Each query has one fixed form per profile. We chose it on 10M logs and 10M spans, with a warm page cache and the query condition cache off. Times are the median and the slowest of 6 parameter sets, in ms. The timings of single queries vary by several ms. **Bold** is the chosen form.

| Query | Form | stock | tuned |
|---|---|---|---|
| `pod_newest_100` | **stock: materialized column and `has(mapValues(...))`** | 16, 25 | - |
| | materialized column alone | 25, 34 | - |
| | `ResourceAttributes['...']` | 24, 34 | - |
| | **tuned: JSON path** | - | 23, 35 |
| `rare_attribute_newest_100` | **stock: `LogAttributes['...']`**, uses the key and value indexes | 138, 164 | - |
| | with `has(mapValues(...))` as well | 134, 161 | - |
| | without indexes | 146, 171 | - |
| | **tuned: JSON path** | - | 91, 127 |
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
| `spans_by_trace_id` | **text index on the trace id** | 13, 20 | 27, 36 with `JSON`, 15, 22 with `Map` |
| | lookup table, two subqueries | 19, 26 | - |
| | lookup table, one `WITH` tuple | 16, 22 | - |
| `count_by_service_minute_1h` | **rows** | 18, 22 | 19, 19 |
| | whole minutes from the projection | - | 22, 24 |
| `count_by_service_minute_all` | **stock: rows** | 127, 131 | 128, 130 |
| | **tuned: whole minutes from the projection, partial minutes from the rows** | - | 31, 33 |
| `count_by_severity` | the same two forms | 71, 72 | 9, 9 |
| `error_count_by_service` | the same two forms | 52, 54 | 9, 9 |
| `distinct_users_by_service` | **stock: `uniqCombinedIf` over the map** | 441, 444 | - |
| | `uniqIf` over the map | 457, 462 | - |
| | **tuned: `uniqCombined` of the JSON path** | - | 157, 166 |
| | `uniq` of the JSON path | - | 177, 182 |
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

`CORPUS=hard` keeps the services, the pods and the queries, and changes the rows: 2,480 message shapes instead of 62, opaque user ids of 22 letters and digits, 32-digit ids and 64-digit digests in bodies, JSON and multi-line bodies, half of the addresses IPv6, all 24 severities, more than 255 pairs of service and severity, and 5% of the rows up to 5 minutes late. It is meant to show how much the result depends on the data. Both ClickHouse profiles agree with Olly on it at 1M logs, but no full benchmark has run with it yet.

## Results at 10M logs and 10M spans

`results/10m-run3-summary.md` and the two `10m-run3-*-comparison.md` files. All three runs used one machine, one after the other. That run differs from the current scripts in two ways. The `tuned` profile had `mlock_executable` off. And a cold query ran as soon as ClickHouse answered, before it had loaded its tables, which made the cold times of ClickHouse higher.

## Known differences in fairness

In favour of Olly:

- The corpus is made by Olly's own tool. The standard corpus has few message shapes, which suits Olly's templates.
- Olly accepts OTLP itself. ClickHouse needs a collector for that, on the same 4 cores.
- We know Olly well. We tuned ClickHouse for a few hours, and an expert may do better. We did not try other sort keys.
- The projection serves whole minutes only through SQL that splits the range. A user has to write that SQL.

In favour of ClickHouse:

- The rows of a direct insert are in ClickHouse's own format before the measurement. Olly decodes OTLP during the measurement, and the load generator makes the rows on the same cores.
- Olly syncs its log to disk before it acknowledges a batch. ClickHouse does not sync an insert. `RUN_ARGS=--fsync` is meant to turn that on. We have not run it yet, so its cost is not known.
- The background rows of ClickHouse are ready-made files in inserts of about 100,000 rows. Olly gets OTLP batches of 5,000 rows, which `ollybench` makes during the queries.
- Three system log tables are off.
- The queries know that the inner words of a phrase are whole words, and use the index for them.

Neither:

- The latency of ClickHouse is measured by a Python client, that of Olly by a compiled one. A `SELECT 1` takes 0.8 ms with the Python client, server time included.
- No query reads rows that have just arrived. The states under load measure how much the ingest slows down queries on older rows.
- At half of the own peak, the engine with the faster ingest gets more background rows.
- The background load of ClickHouse repeats 60 s of generated logs with later timestamps. That of Olly does not repeat.
- Machines of one type can differ in speed.
- Distinct counts and the p99 are estimates in both engines. The equivalence check allows 4% and 2% between them.
