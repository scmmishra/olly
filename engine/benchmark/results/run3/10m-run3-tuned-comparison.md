# Olly and ClickHouse, profile tuned: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T21:06:48+0000.
- ClickHouse 26.12.13.5, profile `tuned`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `tuned-10m`, started 2026-12-31T20:30:05+0000.
- This test ran everything on one machine, one after the other.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema | 749,273 | 132,047 | 5.67x | 4.593 | 31.256 | 15% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, tuned schema | 749,273 | 437,118 | 1.71x | 4.593 | 9.654 | 48% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema | 1,063,032 | 133,957 | 7.94x | 3.061 | 30.42 | 10% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, tuned schema | 1,063,032 | 829,064 | 1.28x | 3.061 | 5.711 | 54% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 3 s, ClickHouse 3 s. traces: Olly 3 s, ClickHouse 5 s.

## 3B disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| everything | 657 | 1,577 | 32.84 | 78.84 | 42% |
| logs | 346 | 868 | 34.58 | 86.81 | 40% |
| traces | 311 | 709 | 31.08 | 70.87 | 44% |

Olly: its whole data folder. ClickHouse: the active parts of the data tables. Its whole data folder, with the system tables, holds 3,262 MB. Without its secondary indexes ClickHouse uses 1,181 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 7.9 | 179.0 | 23x | pass |
| service_errors_newest_100 | cold | 35.2 | 294.2 | 8.35x | **FAIL** |
| service_30m_newest_100 | cold | 8.7 | 173.7 | 20x | pass |
| pod_newest_100 | cold | 18.0 | 207.9 | 12x | pass |
| rare_attribute_newest_100 | cold | 43.3 | 295.5 | 6.83x | **FAIL** |
| service_newest_100 | hot | 2.1 | 25.2 | 12x | pass |
| service_errors_newest_100 | hot | 8.0 | 87.2 | 11x | pass |
| service_30m_newest_100 | hot | 3.3 | 38.9 | 12x | pass |
| pod_newest_100 | hot | 3.4 | 41.0 | 12x | pass |
| rare_attribute_newest_100 | hot | 11.1 | 105.5 | 9.54x | **FAIL** |
| service_newest_100 | under load, common rate | 2.5 | 41.6 | 17x | pass |
| service_errors_newest_100 | under load, common rate | 9.1 | 113.1 | 12x | pass |
| service_30m_newest_100 | under load, common rate | 2.8 | 43.8 | 15x | pass |
| pod_newest_100 | under load, common rate | 4.7 | 116.1 | 25x | pass |
| rare_attribute_newest_100 | under load, common rate | 14.4 | 219.9 | 15x | pass |
| service_newest_100 | under load, half of own peak | 5.4 | 93.1 | 17x | pass |
| service_errors_newest_100 | under load, half of own peak | 19.5 | 267.7 | 14x | pass |
| service_30m_newest_100 | under load, half of own peak | 7.1 | 69.6 | 9.85x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 14.3 | 216.1 | 15x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 59.4 | 608.6 | 10x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 16.7 | 184.3 | 11x | pass |
| rare_phrase | cold | 104.5 | 299.9 | 2.87x | **FAIL** |
| rare_token | cold | 94.7 | 299.4 | 3.16x | pass |
| request_id | cold | 77.2 | 182.5 | 2.36x | **FAIL** |
| count_common_substring | cold | 287.8 | 824.0 | 2.86x | **FAIL** |
| substring_in_token_newest_100 | hot | 2.0 | 24.7 | 12x | pass |
| rare_phrase | hot | 19.3 | 45.2 | 2.34x | **FAIL** |
| rare_token | hot | 7.0 | 41.2 | 5.89x | pass |
| request_id | hot | 6.3 | 41.6 | 6.61x | pass |
| count_common_substring | hot | 102.5 | 620.7 | 6.06x | pass |
| substring_in_token_newest_100 | under load, common rate | 3.5 | 124.1 | 35x | pass |
| rare_phrase | under load, common rate | 22.3 | 88.3 | 3.96x | pass |
| rare_token | under load, common rate | 10.3 | 87.1 | 8.48x | pass |
| request_id | under load, common rate | 8.5 | 44.3 | 5.20x | pass |
| count_common_substring | under load, common rate | 129.6 | 1,922.9 | 15x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 8.5 | 626.7 | 73x | pass |
| rare_phrase | under load, half of own peak | 71.6 | 263.7 | 3.68x | pass |
| rare_token | under load, half of own peak | 42.0 | 284.0 | 6.76x | pass |
| request_id | under load, half of own peak | 28.8 | 114.7 | 3.98x | pass |
| count_common_substring | under load, half of own peak | 296.7 | 4,725.7 | 16x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.4 | 173.5 | 15x | pass |
| trace_endpoint | cold | 17.2 | 195.6 | 11x | pass |
| spans_by_trace_id | hot | 3.6 | 35.8 | 9.90x | pass |
| trace_endpoint | hot | 3.6 | 48.8 | 13x | pass |
| spans_by_trace_id | under load, common rate | 4.2 | 54.7 | 13x | pass |
| trace_endpoint | under load, common rate | 4.3 | 78.0 | 18x | pass |
| spans_by_trace_id | under load, half of own peak | 6.5 | 131.7 | 20x | pass |
| trace_endpoint | under load, half of own peak | 9.0 | 161.0 | 18x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.5 | 119.7 | 34x | pass |
| count_by_service_minute_all | cold | 65.7 | 157.1 | 2.39x | pass |
| count_by_severity | cold | 3.2 | 140.4 | 44x | pass |
| span_duration_by_service | cold | 122.4 | 241.7 | 1.97x | pass |
| distinct_users_by_service | cold | 136.9 | 309.5 | 2.26x | pass |
| error_count_by_service | cold | 3.0 | 123.4 | 41x | pass |
| count_by_service_minute_1h | hot | 1.2 | 9.0 | 7.69x | pass |
| count_by_service_minute_all | hot | 17.9 | 38.0 | 2.12x | pass |
| count_by_severity | hot | 1.1 | 11.9 | 10x | pass |
| span_duration_by_service | hot | 28.7 | 93.3 | 3.25x | pass |
| distinct_users_by_service | hot | 25.6 | 162.4 | 6.36x | pass |
| error_count_by_service | hot | 1.0 | 11.7 | 11x | pass |
| count_by_service_minute_1h | under load, common rate | 1.3 | 15.7 | 12x | pass |
| count_by_service_minute_all | under load, common rate | 21.2 | 77.5 | 3.65x | pass |
| count_by_severity | under load, common rate | 2.1 | 23.3 | 11x | pass |
| span_duration_by_service | under load, common rate | 35.5 | 341.3 | 9.61x | pass |
| distinct_users_by_service | under load, common rate | 28.7 | 581.2 | 20x | pass |
| error_count_by_service | under load, common rate | 2.1 | 21.1 | 9.93x | pass |
| count_by_service_minute_1h | under load, half of own peak | 3.4 | 30.5 | 8.97x | pass |
| count_by_service_minute_all | under load, half of own peak | 94.8 | 137.1 | 1.45x | pass |
| count_by_severity | under load, half of own peak | 8.7 | 50.7 | 5.85x | pass |
| span_duration_by_service | under load, half of own peak | 138.8 | 683.2 | 4.92x | pass |
| distinct_users_by_service | under load, half of own peak | 105.2 | 1,718.9 | 16x | pass |
| error_count_by_service | under load, half of own peak | 7.1 | 59.5 | 8.38x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 595 | 4,371 | 491 | 3,650 | 14% |
| load_logs | 761 | 5,948 | 654 | 4,496 | 13% |
| cold | 101 | 861 | 36 | 768 | 12% |
| hot | 227 | 1,047 | 198 | 972 | 22% |
| under load, common rate | 827 | 2,032 | 756 | 1,556 | 41% |
| under load, half of own peak | 940 | 3,042 | 893 | 2,210 | 31% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 3.15x | 1.28x | 4 of 4 | pass |
| 3B disk | after the load | at most 50% of ClickHouse | 42% | - | - | pass |
| 3C recent triage | hot | 10x faster | 11x | 9.54x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 16x | 12x | 5 of 5 | pass |
| 3C recent triage | under load, half of own peak | 10x faster | 13x | 9.85x | 4 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 13x | 9.54x | 13 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 3.68x | 2.36x | 2 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 9.83x | 3.96x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 10x | 3.68x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 7.20x | 2.36x | 12 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 12x | 9.90x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 15x | 13x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 19x | 18x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 15x | 9.90x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 5.86x | 2.12x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 9.98x | 3.65x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 6.09x | 1.45x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 7.09x | 1.45x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 41% | - | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 31% | - | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 12x | 6.83x | 3 of 5 | **FAIL** |
| 3D full-text search | hot | 3x faster | 5.86x | 2.34x | 4 of 5 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 13x | 11x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 9.30x | 1.97x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 12% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 22% | - | - | pass |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 114,947 | 14,955,000 | 120 | 24,955,000 | 10,000,000 |
| under load, common rate | ClickHouse | 115,000 | 115,194 | 15,101,711 | 121 | 25,101,711 | 10,000,000 |
| under load, half of own peak | Olly | 374,636 | 374,578 | 48,760,000 | 120 | 73,715,000 | 10,000,000 |
| under load, half of own peak | ClickHouse | 218,559 | 217,330 | 28,703,141 | 121 | 53,804,852 | 10,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. The p95 of the 5 cold samples is the worst one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 5 | 6.5 | 173.0 | 7.9 | 179.0 | 27x | - |
| service_errors_newest_100 | 5 | 5 | 12.0 | 195.6 | 35.2 | 294.2 | 16x | - |
| service_30m_newest_100 | 5 | 5 | 7.2 | 160.0 | 8.7 | 173.7 | 22x | - |
| pod_newest_100 | 5 | 5 | 14.5 | 181.5 | 18.0 | 207.9 | 13x | - |
| rare_attribute_newest_100 | 5 | 5 | 38.6 | 283.5 | 43.3 | 295.5 | 7.34x | - |
| substring_in_token_newest_100 | 5 | 5 | 14.6 | 167.3 | 16.7 | 184.3 | 11x | - |
| rare_phrase | 5 | 5 | 78.5 | 283.9 | 104.5 | 299.9 | 3.62x | - |
| rare_token | 5 | 5 | 88.7 | 294.8 | 94.7 | 299.4 | 3.32x | - |
| request_id | 5 | 5 | 67.8 | 177.5 | 77.2 | 182.5 | 2.62x | - |
| count_common_substring | 5 | 5 | 283.4 | 815.5 | 287.8 | 824.0 | 2.88x | - |
| spans_by_trace_id | 5 | 5 | 10.9 | 162.8 | 11.4 | 173.5 | 15x | - |
| trace_endpoint | 5 | 5 | 16.4 | 181.9 | 17.2 | 195.6 | 11x | - |
| count_by_service_minute_1h | 5 | 5 | 3.2 | 108.6 | 3.5 | 119.7 | 34x | - |
| count_by_service_minute_all | 5 | 5 | 55.5 | 143.4 | 65.7 | 157.1 | 2.58x | - |
| count_by_severity | 5 | 5 | 3.1 | 118.3 | 3.2 | 140.4 | 39x | - |
| span_duration_by_service | 5 | 5 | 118.1 | 239.0 | 122.4 | 241.7 | 2.02x | - |
| distinct_users_by_service | 5 | 5 | 115.4 | 300.4 | 136.9 | 309.5 | 2.60x | - |
| error_count_by_service | 5 | 5 | 2.9 | 120.3 | 3.0 | 123.4 | 42x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 15.1 | 2.1 | 25.2 | 16x | - |
| service_errors_newest_100 | 30 | 30 | 2.4 | 29.9 | 8.0 | 87.2 | 13x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 21.6 | 3.3 | 38.9 | 13x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 24.8 | 3.4 | 41.0 | 12x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.5 | 86.0 | 11.1 | 105.5 | 9.03x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.8 | 21.2 | 2.0 | 24.7 | 12x | - |
| rare_phrase | 30 | 30 | 5.7 | 40.5 | 19.3 | 45.2 | 7.07x | - |
| rare_token | 30 | 30 | 6.3 | 39.7 | 7.0 | 41.2 | 6.31x | - |
| request_id | 30 | 30 | 4.6 | 30.2 | 6.3 | 41.6 | 6.49x | - |
| count_common_substring | 30 | 30 | 88.8 | 533.7 | 102.5 | 620.7 | 6.01x | - |
| spans_by_trace_id | 30 | 30 | 3.0 | 27.5 | 3.6 | 35.8 | 9.07x | - |
| trace_endpoint | 30 | 30 | 3.0 | 32.3 | 3.6 | 48.8 | 11x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 8.8 | 1.2 | 9.0 | 8.71x | - |
| count_by_service_minute_all | 30 | 30 | 14.3 | 33.1 | 17.9 | 38.0 | 2.32x | - |
| count_by_severity | 30 | 30 | 1.0 | 10.7 | 1.1 | 11.9 | 11x | - |
| span_duration_by_service | 30 | 30 | 27.8 | 90.0 | 28.7 | 93.3 | 3.23x | - |
| distinct_users_by_service | 30 | 30 | 20.9 | 157.6 | 25.6 | 162.4 | 7.55x | - |
| error_count_by_service | 30 | 30 | 0.9 | 10.7 | 1.0 | 11.7 | 12x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 560 | 57 | 1.1 | 23.5 | 2.5 | 41.6 | 22x | - |
| service_errors_newest_100 | 560 | 57 | 2.9 | 43.2 | 9.1 | 113.1 | 15x | - |
| service_30m_newest_100 | 560 | 57 | 1.5 | 25.3 | 2.8 | 43.8 | 17x | - |
| pod_newest_100 | 560 | 57 | 2.3 | 34.9 | 4.7 | 116.1 | 15x | - |
| rare_attribute_newest_100 | 560 | 57 | 10.6 | 124.4 | 14.4 | 219.9 | 12x | - |
| substring_in_token_newest_100 | 559 | 57 | 1.9 | 30.0 | 3.5 | 124.1 | 15x | - |
| rare_phrase | 559 | 57 | 6.4 | 59.8 | 22.3 | 88.3 | 9.35x | - |
| rare_token | 559 | 57 | 6.9 | 54.5 | 10.3 | 87.1 | 7.87x | - |
| request_id | 559 | 57 | 4.5 | 30.7 | 8.5 | 44.3 | 6.78x | - |
| count_common_substring | 559 | 57 | 97.5 | 946.2 | 129.6 | 1,922.9 | 9.71x | - |
| spans_by_trace_id | 559 | 56 | 1.9 | 30.8 | 4.2 | 54.7 | 16x | - |
| trace_endpoint | 559 | 56 | 2.1 | 45.4 | 4.3 | 78.0 | 22x | - |
| count_by_service_minute_1h | 559 | 56 | 0.7 | 12.3 | 1.3 | 15.7 | 18x | - |
| count_by_service_minute_all | 559 | 56 | 15.8 | 53.7 | 21.2 | 77.5 | 3.40x | - |
| count_by_severity | 559 | 56 | 1.1 | 15.5 | 2.1 | 23.3 | 14x | - |
| span_duration_by_service | 559 | 56 | 30.2 | 171.2 | 35.5 | 341.3 | 5.67x | - |
| distinct_users_by_service | 559 | 56 | 23.2 | 257.6 | 28.7 | 581.2 | 11x | - |
| error_count_by_service | 559 | 56 | 1.0 | 15.8 | 2.1 | 21.1 | 16x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 335 | 22 | 1.5 | 41.2 | 5.4 | 93.1 | 27x | - |
| service_errors_newest_100 | 335 | 22 | 4.0 | 96.8 | 19.5 | 267.7 | 24x | - |
| service_30m_newest_100 | 335 | 22 | 1.9 | 36.8 | 7.1 | 69.6 | 20x | - |
| pod_newest_100 | 335 | 22 | 3.2 | 93.0 | 14.3 | 216.1 | 29x | - |
| rare_attribute_newest_100 | 335 | 22 | 13.7 | 319.4 | 59.4 | 608.6 | 23x | - |
| substring_in_token_newest_100 | 335 | 22 | 2.6 | 202.0 | 8.5 | 626.7 | 79x | - |
| rare_phrase | 335 | 22 | 9.2 | 97.1 | 71.6 | 263.7 | 11x | - |
| rare_token | 335 | 22 | 9.3 | 96.3 | 42.0 | 284.0 | 10x | - |
| request_id | 335 | 22 | 6.0 | 50.7 | 28.8 | 114.7 | 8.41x | - |
| count_common_substring | 335 | 22 | 127.0 | 2,363.7 | 296.7 | 4,725.7 | 19x | - |
| spans_by_trace_id | 335 | 21 | 2.1 | 56.8 | 6.5 | 131.7 | 27x | - |
| trace_endpoint | 335 | 21 | 2.3 | 107.3 | 9.0 | 161.0 | 47x | - |
| count_by_service_minute_1h | 335 | 21 | 0.9 | 20.7 | 3.4 | 30.5 | 24x | - |
| count_by_service_minute_all | 335 | 21 | 22.0 | 79.5 | 94.8 | 137.1 | 3.62x | - |
| count_by_severity | 335 | 21 | 1.6 | 23.5 | 8.7 | 50.7 | 15x | - |
| span_duration_by_service | 335 | 21 | 37.1 | 380.6 | 138.8 | 683.2 | 10x | - |
| distinct_users_by_service | 335 | 21 | 30.1 | 774.4 | 105.2 | 1,718.9 | 26x | - |
| error_count_by_service | 334 | 21 | 1.5 | 40.7 | 7.1 | 59.5 | 26x | - |
