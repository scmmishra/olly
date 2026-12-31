# Olly Engine against ClickHouse: 100M logs and 20M spans

Run on 2026-12-31. All result files are in `results/`. `README.md` says how to run it again.

## Result

Olly Engine was faster than ClickHouse on 17 of 18 hot queries and equal on the last. The geometric mean of the hot p50 ratios is 10.6x. Olly loaded the data 3.1x faster than a direct ClickHouse insert and used 34% of the disk.

Against Gate 3 of `SPEC.md`, with the strict rule that every query of an item must meet the target at p95:

| Item | Target | Measured | Result |
|---|---|---|---|
| 3A ingest | 2.5x the collector pipeline, 1.2x a direct insert | logs 5.4x and 3.1x, spans 7.1x and 3.1x | pass |
| 3B disk | at most 50% of ClickHouse | 34% (33.1 against 98.2 bytes per row) | pass |
| 3C recent triage | 10x faster p95 | 3.4x to 14x, geometric mean 7.0x | fail |
| 3D full-text search, cold | 3x faster p95 | 0.07x to 33x, geometric mean 1.7x | fail |
| 3E trace lookup | 5x faster p95, under 20 ms | 7.1x and 6.3x, 5.4 and 5.6 ms | pass |
| 3F aggregation | at least parity | 4.7x to 98x, geometric mean 29x | pass |
| 3G memory | at most 50% of ClickHouse's RSS | 48% hot, 12% during the load | pass on what was measured |

The spec asks for every read test both idle and under ingest. The under-ingest phase of ClickHouse was stopped early (see "What was left out"), so 3C to 3G are judged on idle numbers only.

## Setup

| | Olly Engine | ClickHouse |
|---|---|---|
| Machine | Hetzner CCX23, Helsinki | Hetzner CCX23, Helsinki |
| CPU and memory | 4 dedicated vCPUs (AMD EPYC-Milan), 15.2 GB | the same |
| Disk | 150 GB local | the same |
| OS | Ubuntu 24.04, Linux 6.8 | the same |
| Version | commit `2727efa`, built with Blood 0.0.28 | 26.12.13.5, collector 0.167.0 |

The two engines ran on two separate VMs of the same type. A small difference can come from the machines.

**Data.** 100,000,000 log lines and 20,000,000 spans over 3 days, made by `ollybench` with seed 1. Both runs used the same start time, so the rows are identical. A log line is 366 bytes as OTLP protobuf.

**ClickHouse schema.** The tables that the OpenTelemetry Collector's ClickHouse exporter creates, unchanged (`results/clickhouse-ccx23-100m.schema.sql`). That schema has 8 text indexes on the log table, one of them on `lower(Body)`. The server settings differ from the package in one way: the log level is lower and three system log tables are off (`clickhouse-config.xml`). This favours ClickHouse.

**Queries.** The 18 queries of `bench/queries.blood`. For ClickHouse, the exact requests of the Olly tool were recorded and turned into SQL (`chlib.py`). `equivalence.py` loaded 1M logs and 200k spans into both engines and compared every answer: all 18 agree (`results/equivalence.md`). In the 100M run the mean number of results per query is equal in both engines for all 18.

**Phases.** Load. Wait for merges or compaction. Measure the disk. Restart with the page cache dropped. Every query once (cold). Every query 30 times (hot). Every query 10 times while logs arrive at half the engine's own peak rate (under load). Latency is the HTTP round trip seen by the client.

## Ingest

| Signal | Olly rows/s | ClickHouse, direct insert | ClickHouse, through the collector | Olly CPU per row | ClickHouse CPU per row, direct |
|---|---|---|---|---|---|
| logs | 697,124 | 227,277 (3.1x) | 130,106 (5.4x) | 4.9 us | 17.6 us |
| spans | 984,244 | 314,902 (3.1x) | 138,235 (7.1x) | 3.2 us | 12.7 us |

- Olly takes OTLP protobuf itself. The load generator ran on the same 4 cores.
- The direct ClickHouse insert posts ready-made Native files with LZ4, 500,000 rows per insert on 4 connections. Making those files is not measured, which favours ClickHouse.
- The collector path loaded 5% of the rows (5M logs, 1M spans), because it is slow.
- Peak memory during the log load: Olly 0.9 GB, ClickHouse 7.6 GB.

## Disk

| | Olly | ClickHouse |
|---|---|---|
| Everything | 3,971 MB, 33.1 bytes per row | 11,783 MB, 98.2 bytes per row |
| Logs | 33.5 bytes per row | 99.5 bytes per row |
| Spans | 31.0 bytes per row | 91.9 bytes per row |

ClickHouse's secondary indexes are 4,733 MB of its total. Without them it uses 7,050 MB, and Olly's whole data folder, text index included, is 56% of that.

## Queries, hot

p50 and p95 in ms over 30 runs.

| Query | Olly p50 | ClickHouse p50 | Ratio | Olly p95 | ClickHouse p95 |
|---|---|---|---|---|---|
| `count_by_severity` | 6.0 | 619.0 | 104x | 6.6 | 648.7 |
| `error_count_by_service` | 5.4 | 409.1 | 76x | 6.6 | 441.2 |
| `request_id` | 36.0 | 1,730.9 | 48x | 49.5 | 1,782.5 |
| `count_by_service_minute_all` | 22.3 | 1,033.7 | 46x | 26.5 | 1,075.5 |
| `distinct_users_by_service` | 114.2 | 3,998.5 | 35x | 115.8 | 4,107.9 |
| `count_by_service_minute_1h` | 1.0 | 20.6 | 20x | 1.5 | 22.0 |
| `service_newest_100` | 1.1 | 18.1 | 17x | 1.8 | 20.5 |
| `rare_attribute_newest_100` | 9.8 | 145.2 | 15x | 11.6 | 158.9 |
| `pod_newest_100` | 2.1 | 17.5 | 8.3x | 3.2 | 24.9 |
| `spans_by_trace_id` | 3.7 | 30.9 | 8.3x | 5.4 | 38.4 |
| `service_errors_newest_100` | 2.7 | 19.9 | 7.3x | 6.5 | 26.5 |
| `trace_endpoint` | 4.8 | 29.6 | 6.1x | 5.6 | 35.1 |
| `service_30m_newest_100` | 1.9 | 9.3 | 4.8x | 4.1 | 13.6 |
| `span_duration_by_service` | 54.2 | 259.9 | 4.8x | 57.2 | 268.5 |
| `rare_phrase` | 69.0 | 169.0 | 2.4x | 241.0 | 194.9 |
| `rare_token` | 65.2 | 155.7 | 2.4x | 67.7 | 173.3 |
| `count_common_substring` | 887.0 | 2,102.1 | 2.4x | 1,010.2 | 4,200 (see below) |
| `substring_in_token_newest_100` | 27.3 | 25.1 | 0.9x | 36.2 | 45.5 |

**`count_common_substring` in ClickHouse.** The harness measured a p95 of 167,125 ms. That number is an artefact and is not used here. The query counts log lines whose body holds a common substring. For three of the four substrings the text index on `lower(Body)` answers in about 2.0 s. For `user` the index takes more than 160 s, with 637 CPU seconds for 856 MB read. With `SETTINGS use_skip_indexes=0` the same count is a plain scan and takes 4.2 s (`results/clickhouse-ccx23-100m.scan-check.txt`). An operator would pick the faster form per case, so the fair ClickHouse numbers are about 2.0 s typical and 4.2 s worst. Olly's are 0.9 s and 1.0 s.

## Queries, cold

One run per query, straight after a restart with the page cache dropped.

| Query | Olly ms | ClickHouse ms | Ratio |
|---|---|---|---|
| `count_by_severity` | 7.0 | 690.9 | 99x |
| `error_count_by_service` | 8.4 | 420.3 | 50x |
| `count_by_service_minute_all` | 29.1 | 1,003.0 | 34x |
| `request_id` | 62.3 | 2,083.0 | 33x |
| `count_by_service_minute_1h` | 1.3 | 21.2 | 17x |
| `distinct_users_by_service` | 387.6 | 4,456.9 | 11x |
| `service_newest_100` | 3.5 | 39.1 | 11x |
| `rare_attribute_newest_100` | 27.8 | 215.1 | 7.7x |
| `service_30m_newest_100` | 4.9 | 17.1 | 3.5x |
| `trace_endpoint` | 9.0 | 30.0 | 3.4x |
| `rare_phrase` | 99.5 | 329.4 | 3.3x |
| `pod_newest_100` | 7.3 | 22.3 | 3.1x |
| `spans_by_trace_id` | 12.5 | 35.5 | 2.8x |
| `rare_token` | 142.3 | 261.5 | 1.8x |
| `span_duration_by_service` | 182.7 | 324.1 | 1.8x |
| `service_errors_newest_100` | 25.9 | 37.8 | 1.5x |
| `count_common_substring` | 2,068.7 | 2,121.4 | 1.0x |
| `substring_in_token_newest_100` | 315.5 | 22.6 | 0.07x |

The geometric mean is 5.3x. A cold number is one run, so a single value can be off.

## Where Olly is weak

- **`substring_in_token_newest_100`, cold: ClickHouse is 14x faster** (23 ms against 316 ms). Hot, the two are equal. Olly pays a one-off cost on the first search after a start, most likely loading the text index. ClickHouse scans the newest rows and stops at 100 matches.
- **`rare_phrase` at p95: ClickHouse is faster** (195 ms against 241 ms). At p50 Olly is 2.4x faster.
- **Search grows faster than the data.** From 10M to 100M rows, `rare_token` went from 2.9 ms to 65 ms. It also returned 97 rows on average at 100M, so the token is no longer rare at this size.
- **`count_common_substring` takes 0.9 s hot and 2.1 s cold.** An exact count of a substring that occurs in the variable part of most rows needs those rows.
- **CPU per log row is 4.9 us on this VM**, against a target of 1.0 us from iteration 3.
- **Triage misses the 10x target on three of five queries**, at 3.4x to 7.7x.

## What was left out

**ClickHouse under ingest.** The phase was stopped after 97 of 180 runs. It was slow, and it is biased against ClickHouse: logs keep arriving while its slower queries run, so its table grows more. When it was stopped, ClickHouse held 227M logs. Olly's phase added 13.8M. The runs that had finished are in `results/clickhouse-ccx23-100m.under-load-partial.tsv`, as server-side times from ClickHouse's query log. They are not client round trips, and the tables differ in size, so read them as a rough guide only:

| Query | Olly p50 ms, client | ClickHouse median ms, server | Runs |
|---|---|---|---|
| `service_newest_100` | 0.7 | 21 | 10 |
| `service_errors_newest_100` | 3.5 | 30 | 10 |
| `service_30m_newest_100` | 3.4 | 10 | 10 |
| `pod_newest_100` | 4.7 | 21 | 10 |
| `rare_attribute_newest_100` | 7.9 | 280 | 10 |
| `substring_in_token_newest_100` | 0.7 | 408 | 10 |
| `rare_phrase` | 325.0 | 324 | 10 |
| `rare_token` | 98.6 | 407 | 10 |
| `request_id` | 65.6 | 3,380 | 10 |
| `count_common_substring` | 2,162.1 | 9,465 | 7 |

Trace lookups and aggregations under ingest were not measured for ClickHouse.

**Also not done:** more than one run of each engine, a run with both engines on one machine at 100M, the 24 hour soak of Gate 4, and a corpus of real logs. The generated corpus has 62 message shapes, which suits Olly's templates.

## Fairness, in short

In favour of ClickHouse: the direct insert gets ready-made Native files. Three system log tables are off. The slow form of one query was replaced by the faster one in this report. Its latency is measured by a Python client, which adds a part of a millisecond.

In favour of Olly: it accepts OTLP itself, while ClickHouse needs a collector for that path. The corpus is generated by Olly's own tool. The ClickHouse SQL was written by us and tuned only lightly.

`README.md` has the full list.

## How the engine got here

Hot p50 in ms on 10M logs and 2M spans, on the 8-core development Mac. The files are in `bench/results/`.

| | Baseline | Round 1 | Iteration 2 | Iteration 3 |
|---|---|---|---|---|
| Log ingest, rows/s | 492k | 930k | 1.25M | 1.55M |
| Bytes per row | 47.8 | 33.7 | 33.6 | 33.6 |
| Peak RSS during the log load, MB | 1,843 | 1,872 | 1,703 | 897 |
| `service_newest_100` | 2.7 | 4.0 | 0.7 | 0.7 |
| `spans_by_trace_id` | 3.7 | 14.4 | 1.8 | 0.9 |
| `rare_token` | 356 | 64.5 | 3.3 | 2.9 |
| `count_by_severity` | 21.7 | 8.0 | 0.7 | 0.7 |
| `count_by_service_minute_all` | 81.6 | 40.3 | 5.7 | 5.8 |
| `distinct_users_by_service` | 365 | 68.2 | 13.4 | 14.7 |
| `count_by_severity` under ingest | 30.4 | 36.9 | 15.0 | 1.3 |

- **Round 1:** smaller encodings, bounded query memory, a faster flush, two crash bugs fixed.
- **Iteration 2:** fetch by row, a text index, runs inside row groups, counts per time bucket in the footer.
- **Iteration 3:** columnar batches in memory, a flush that encodes once, WAL frames prepared before the lock, compaction.

## Commands

```sh
# Olly, on a fresh CCX23
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/main/engine/benchmark/olly_vm.sh -o olly_vm.sh
LOG_ROWS=100000000 SPAN_ROWS=20000000 NAME=olly-ccx23-100m bash olly_vm.sh

# ClickHouse, on another CCX23, with the start time of the Olly run
START_TS=1798460119000000000 NAME=clickhouse-ccx23-100m LOG_ROWS=100000000 SPAN_ROWS=20000000 engine/benchmark/clickhouse_vm.sh

# The comparison
engine/benchmark/compare.py results/olly-ccx23-100m.json results/clickhouse-ccx23-100m.json --name ccx23-100m
```

`results/ccx23-100m-comparison.md` is the output of `compare.py`. It still shows the 167 s artefact, because it reads the raw result file.

## Cost

Three CCX23 servers at 0.117 EUR per hour: a 20 minute smoke test, 2 hours 40 minutes for ClickHouse (harness development and the run) and 15 minutes for Olly. About 0.6 EUR in total if each started hour is billed. All servers are deleted.
