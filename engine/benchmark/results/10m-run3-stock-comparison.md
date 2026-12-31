# Olly and ClickHouse, profile stock: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T21:06:48+0000.
- ClickHouse 26.12.13.5, profile `stock`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `stock-10m`, started 2026-12-31T20:45:50+0000.
- This test ran everything on one machine, one after the other.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema | 749,273 | 132,047 | 5.67x | 4.593 | 31.256 | 15% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, stock schema | 749,273 | 351,643 | 2.13x | 4.593 | 12.203 | 38% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema | 1,063,032 | 133,957 | 7.94x | 3.061 | 30.42 | 10% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, stock schema | 1,063,032 | 340,896 | 3.12x | 3.061 | 12.393 | 25% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 3 s, ClickHouse 7 s. traces: Olly 3 s, ClickHouse 6 s.

## 3B disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| everything | 657 | 1,980 | 32.84 | 98.98 | 33% |
| logs | 346 | 1,060 | 34.58 | 105.96 | 33% |
| traces | 311 | 920 | 31.08 | 92.01 | 34% |

Olly: its whole data folder. ClickHouse: the active parts of the data tables. Its whole data folder, with the system tables, holds 3,973 MB. Without its secondary indexes ClickHouse uses 1,276 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 7.9 | 71.4 | 9.07x | **FAIL** |
| service_errors_newest_100 | cold | 35.2 | 131.7 | 3.74x | **FAIL** |
| service_30m_newest_100 | cold | 8.7 | 87.7 | 10x | pass |
| pod_newest_100 | cold | 18.0 | 101.1 | 5.60x | **FAIL** |
| rare_attribute_newest_100 | cold | 43.3 | 214.0 | 4.94x | **FAIL** |
| service_newest_100 | hot | 2.1 | 16.9 | 8.08x | **FAIL** |
| service_errors_newest_100 | hot | 8.0 | 57.6 | 7.18x | **FAIL** |
| service_30m_newest_100 | hot | 3.3 | 15.3 | 4.67x | **FAIL** |
| pod_newest_100 | hot | 3.4 | 28.7 | 8.56x | **FAIL** |
| rare_attribute_newest_100 | hot | 11.1 | 141.5 | 13x | pass |
| service_newest_100 | under load, common rate | 2.5 | 31.3 | 13x | pass |
| service_errors_newest_100 | under load, common rate | 9.1 | 94.3 | 10x | pass |
| service_30m_newest_100 | under load, common rate | 2.8 | 28.9 | 10x | pass |
| pod_newest_100 | under load, common rate | 4.7 | 196.7 | 42x | pass |
| rare_attribute_newest_100 | under load, common rate | 14.4 | 808.4 | 56x | pass |
| service_newest_100 | under load, half of own peak | 5.4 | 44.3 | 8.23x | **FAIL** |
| service_errors_newest_100 | under load, half of own peak | 19.5 | 196.5 | 10x | pass |
| service_30m_newest_100 | under load, half of own peak | 7.1 | 38.8 | 5.49x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 14.3 | 173.0 | 12x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 59.4 | 1,106.4 | 19x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 16.7 | 83.8 | 5.03x | pass |
| rare_phrase | cold | 104.5 | 97.0 | 0.93x | **FAIL** |
| rare_token | cold | 94.7 | 103.4 | 1.09x | **FAIL** |
| request_id | cold | 77.2 | 68.6 | 0.89x | **FAIL** |
| count_common_substring | cold | 287.8 | 749.8 | 2.61x | **FAIL** |
| substring_in_token_newest_100 | hot | 2.0 | 35.5 | 18x | pass |
| rare_phrase | hot | 19.3 | 25.3 | 1.31x | **FAIL** |
| rare_token | hot | 7.0 | 25.1 | 3.59x | pass |
| request_id | hot | 6.3 | 19.3 | 3.07x | pass |
| count_common_substring | hot | 102.5 | 624.4 | 6.09x | pass |
| substring_in_token_newest_100 | under load, common rate | 3.5 | 269.9 | 77x | pass |
| rare_phrase | under load, common rate | 22.3 | 57.1 | 2.56x | **FAIL** |
| rare_token | under load, common rate | 10.3 | 53.4 | 5.19x | pass |
| request_id | under load, common rate | 8.5 | 35.1 | 4.12x | pass |
| count_common_substring | under load, common rate | 129.6 | 1,919.5 | 15x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 8.5 | 413.0 | 48x | pass |
| rare_phrase | under load, half of own peak | 71.6 | 120.6 | 1.68x | **FAIL** |
| rare_token | under load, half of own peak | 42.0 | 118.1 | 2.81x | **FAIL** |
| request_id | under load, half of own peak | 28.8 | 65.9 | 2.29x | **FAIL** |
| count_common_substring | under load, half of own peak | 296.7 | 4,575.4 | 15x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.4 | 88.3 | 7.77x | pass |
| trace_endpoint | cold | 17.2 | 102.4 | 5.97x | pass |
| spans_by_trace_id | hot | 3.6 | 32.5 | 8.99x | pass |
| trace_endpoint | hot | 3.6 | 43.1 | 12x | pass |
| spans_by_trace_id | under load, common rate | 4.2 | 68.9 | 17x | pass |
| trace_endpoint | under load, common rate | 4.3 | 119.3 | 28x | pass |
| spans_by_trace_id | under load, half of own peak | 6.5 | 131.8 | 20x | pass |
| trace_endpoint | under load, half of own peak | 9.0 | 150.1 | 17x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.5 | 49.4 | 14x | pass |
| count_by_service_minute_all | cold | 65.7 | 196.9 | 3.00x | pass |
| count_by_severity | cold | 3.2 | 132.5 | 42x | pass |
| span_duration_by_service | cold | 122.4 | 175.2 | 1.43x | pass |
| distinct_users_by_service | cold | 136.9 | 573.9 | 4.19x | pass |
| error_count_by_service | cold | 3.0 | 116.3 | 38x | pass |
| count_by_service_minute_1h | hot | 1.2 | 9.6 | 8.18x | pass |
| count_by_service_minute_all | hot | 17.9 | 135.2 | 7.55x | pass |
| count_by_severity | hot | 1.1 | 71.6 | 63x | pass |
| span_duration_by_service | hot | 28.7 | 93.7 | 3.27x | pass |
| distinct_users_by_service | hot | 25.6 | 493.6 | 19x | pass |
| error_count_by_service | hot | 1.0 | 65.9 | 64x | pass |
| count_by_service_minute_1h | under load, common rate | 1.3 | 24.5 | 19x | pass |
| count_by_service_minute_all | under load, common rate | 21.2 | 477.5 | 23x | pass |
| count_by_severity | under load, common rate | 2.1 | 196.2 | 95x | pass |
| span_duration_by_service | under load, common rate | 35.5 | 338.7 | 9.54x | pass |
| distinct_users_by_service | under load, common rate | 28.7 | 1,066.4 | 37x | pass |
| error_count_by_service | under load, common rate | 2.1 | 202.3 | 95x | pass |
| count_by_service_minute_1h | under load, half of own peak | 3.4 | 30.1 | 8.85x | pass |
| count_by_service_minute_all | under load, half of own peak | 94.8 | 826.2 | 8.71x | pass |
| count_by_severity | under load, half of own peak | 8.7 | 511.9 | 59x | pass |
| span_duration_by_service | under load, half of own peak | 138.8 | 606.8 | 4.37x | pass |
| distinct_users_by_service | under load, half of own peak | 105.2 | 2,699.4 | 26x | pass |
| error_count_by_service | under load, half of own peak | 7.1 | 340.0 | 48x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 595 | 8,786 | 491 | 6,735 | 7% |
| load_logs | 761 | 7,530 | 654 | 5,801 | 10% |
| cold | 101 | 846 | 36 | 786 | 12% |
| hot | 227 | 920 | 198 | 869 | 25% |
| under load, common rate | 827 | 1,950 | 756 | 1,606 | 42% |
| under load, half of own peak | 940 | 2,781 | 893 | 2,162 | 34% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.16x | 2.13x | 4 of 4 | pass |
| 3B disk | after the load | at most 50% of ClickHouse | 33% | - | - | pass |
| 3C recent triage | hot | 10x faster | 7.84x | 4.67x | 1 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 20x | 10x | 5 of 5 | pass |
| 3C recent triage | under load, half of own peak | 10x faster | 10x | 5.49x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 12x | 4.67x | 9 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 1.64x | 0.89x | 1 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 9.11x | 2.56x | 4 of 5 | **FAIL** |
| 3D full-text search | under load, half of own peak | 3x faster | 6.05x | 1.68x | 2 of 5 | **FAIL** |
| 3D full-text search | **all that count** | 3x faster | 4.48x | 0.89x | 7 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 10x | 8.99x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 21x | 17x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 18x | 17x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 16x | 8.99x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 16x | 3.27x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 33x | 9.54x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 17x | 4.37x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 21x | 3.27x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 42% | - | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 34% | - | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 6.24x | 3.74x | 1 of 5 | **FAIL** |
| 3D full-text search | hot | 3x faster | 4.36x | 1.31x | 4 of 5 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 6.81x | 5.97x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 8.58x | 1.43x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 12% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 25% | - | - | pass |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 114,947 | 14,955,000 | 120 | 24,955,000 | 10,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,970 | 15,101,711 | 120 | 25,101,711 | 10,000,000 |
| under load, half of own peak | Olly | 374,636 | 374,578 | 48,760,000 | 120 | 73,715,000 | 10,000,000 |
| under load, half of own peak | ClickHouse | 175,821 | 174,996 | 23,002,693 | 120 | 48,104,404 | 10,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. The p95 of the 5 cold samples is the worst one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 5 | 6.5 | 64.9 | 7.9 | 71.4 | 10x | - |
| service_errors_newest_100 | 5 | 5 | 12.0 | 87.4 | 35.2 | 131.7 | 7.31x | - |
| service_30m_newest_100 | 5 | 5 | 7.2 | 52.2 | 8.7 | 87.7 | 7.22x | - |
| pod_newest_100 | 5 | 5 | 14.5 | 85.0 | 18.0 | 101.1 | 5.88x | - |
| rare_attribute_newest_100 | 5 | 5 | 38.6 | 205.7 | 43.3 | 214.0 | 5.33x | - |
| substring_in_token_newest_100 | 5 | 5 | 14.6 | 81.6 | 16.7 | 83.8 | 5.60x | - |
| rare_phrase | 5 | 5 | 78.5 | 92.2 | 104.5 | 97.0 | 1.17x | - |
| rare_token | 5 | 5 | 88.7 | 90.6 | 94.7 | 103.4 | 1.02x | - |
| request_id | 5 | 5 | 67.8 | 63.6 | 77.2 | 68.6 | 0.94x | - |
| count_common_substring | 5 | 5 | 283.4 | 736.3 | 287.8 | 749.8 | 2.60x | - |
| spans_by_trace_id | 5 | 5 | 10.9 | 82.0 | 11.4 | 88.3 | 7.54x | - |
| trace_endpoint | 5 | 5 | 16.4 | 91.7 | 17.2 | 102.4 | 5.61x | - |
| count_by_service_minute_1h | 5 | 5 | 3.2 | 44.7 | 3.5 | 49.4 | 14x | - |
| count_by_service_minute_all | 5 | 5 | 55.5 | 193.4 | 65.7 | 196.9 | 3.48x | - |
| count_by_severity | 5 | 5 | 3.1 | 130.1 | 3.2 | 132.5 | 42x | - |
| span_duration_by_service | 5 | 5 | 118.1 | 168.6 | 122.4 | 175.2 | 1.43x | - |
| distinct_users_by_service | 5 | 5 | 115.4 | 564.3 | 136.9 | 573.9 | 4.89x | - |
| error_count_by_service | 5 | 5 | 2.9 | 112.0 | 3.0 | 116.3 | 39x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 11.5 | 2.1 | 16.9 | 12x | - |
| service_errors_newest_100 | 30 | 30 | 2.4 | 19.9 | 8.0 | 57.6 | 8.45x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 10.0 | 3.3 | 15.3 | 5.95x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 19.2 | 3.4 | 28.7 | 9.60x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.5 | 115.9 | 11.1 | 141.5 | 12x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.8 | 24.4 | 2.0 | 35.5 | 13x | - |
| rare_phrase | 30 | 30 | 5.7 | 19.7 | 19.3 | 25.3 | 3.43x | - |
| rare_token | 30 | 30 | 6.3 | 20.7 | 7.0 | 25.1 | 3.30x | - |
| request_id | 30 | 30 | 4.6 | 17.0 | 6.3 | 19.3 | 3.66x | - |
| count_common_substring | 30 | 30 | 88.8 | 529.4 | 102.5 | 624.4 | 5.96x | - |
| spans_by_trace_id | 30 | 30 | 3.0 | 26.2 | 3.6 | 32.5 | 8.64x | - |
| trace_endpoint | 30 | 30 | 3.0 | 28.5 | 3.6 | 43.1 | 9.65x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 8.7 | 1.2 | 9.6 | 8.64x | - |
| count_by_service_minute_all | 30 | 30 | 14.3 | 130.9 | 17.9 | 135.2 | 9.18x | - |
| count_by_severity | 30 | 30 | 1.0 | 70.9 | 1.1 | 71.6 | 73x | - |
| span_duration_by_service | 30 | 30 | 27.8 | 90.9 | 28.7 | 93.7 | 3.27x | - |
| distinct_users_by_service | 30 | 30 | 20.9 | 441.0 | 25.6 | 493.6 | 21x | - |
| error_count_by_service | 30 | 30 | 0.9 | 52.8 | 1.0 | 65.9 | 61x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 560 | 37 | 1.1 | 17.8 | 2.5 | 31.3 | 16x | - |
| service_errors_newest_100 | 560 | 37 | 2.9 | 31.8 | 9.1 | 94.3 | 11x | - |
| service_30m_newest_100 | 560 | 37 | 1.5 | 14.5 | 2.8 | 28.9 | 9.71x | - |
| pod_newest_100 | 560 | 37 | 2.3 | 29.4 | 4.7 | 196.7 | 13x | - |
| rare_attribute_newest_100 | 560 | 37 | 10.6 | 163.3 | 14.4 | 808.4 | 15x | - |
| substring_in_token_newest_100 | 559 | 37 | 1.9 | 32.9 | 3.5 | 269.9 | 17x | - |
| rare_phrase | 559 | 37 | 6.4 | 39.1 | 22.3 | 57.1 | 6.12x | - |
| rare_token | 559 | 37 | 6.9 | 38.3 | 10.3 | 53.4 | 5.54x | - |
| request_id | 559 | 37 | 4.5 | 25.1 | 8.5 | 35.1 | 5.55x | - |
| count_common_substring | 559 | 37 | 97.5 | 1,055.9 | 129.6 | 1,919.5 | 11x | - |
| spans_by_trace_id | 559 | 36 | 1.9 | 36.1 | 4.2 | 68.9 | 19x | - |
| trace_endpoint | 559 | 36 | 2.1 | 48.1 | 4.3 | 119.3 | 23x | - |
| count_by_service_minute_1h | 559 | 36 | 0.7 | 12.2 | 1.3 | 24.5 | 18x | - |
| count_by_service_minute_all | 559 | 36 | 15.8 | 252.6 | 21.2 | 477.5 | 16x | - |
| count_by_severity | 559 | 36 | 1.1 | 136.9 | 2.1 | 196.2 | 127x | - |
| span_duration_by_service | 559 | 36 | 30.2 | 177.4 | 35.5 | 338.7 | 5.88x | - |
| distinct_users_by_service | 559 | 36 | 23.2 | 880.2 | 28.7 | 1,066.4 | 38x | - |
| error_count_by_service | 559 | 36 | 1.0 | 102.2 | 2.1 | 202.3 | 101x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 335 | 19 | 1.5 | 23.1 | 5.4 | 44.3 | 15x | - |
| service_errors_newest_100 | 335 | 19 | 4.0 | 51.5 | 19.5 | 196.5 | 13x | - |
| service_30m_newest_100 | 335 | 19 | 1.9 | 20.8 | 7.1 | 38.8 | 11x | - |
| pod_newest_100 | 335 | 19 | 3.2 | 111.9 | 14.3 | 173.0 | 35x | - |
| rare_attribute_newest_100 | 335 | 19 | 13.7 | 487.8 | 59.4 | 1,106.4 | 36x | - |
| substring_in_token_newest_100 | 335 | 19 | 2.6 | 213.5 | 8.5 | 413.0 | 83x | - |
| rare_phrase | 335 | 19 | 9.2 | 57.7 | 71.6 | 120.6 | 6.25x | - |
| rare_token | 335 | 19 | 9.3 | 58.9 | 42.0 | 118.1 | 6.31x | - |
| request_id | 335 | 19 | 6.0 | 38.4 | 28.8 | 65.9 | 6.36x | - |
| count_common_substring | 335 | 19 | 127.0 | 2,260.4 | 296.7 | 4,575.4 | 18x | - |
| spans_by_trace_id | 335 | 19 | 2.1 | 44.7 | 6.5 | 131.8 | 21x | - |
| trace_endpoint | 335 | 19 | 2.3 | 74.2 | 9.0 | 150.1 | 33x | - |
| count_by_service_minute_1h | 335 | 19 | 0.9 | 14.2 | 3.4 | 30.1 | 16x | - |
| count_by_service_minute_all | 335 | 19 | 22.0 | 460.1 | 94.8 | 826.2 | 21x | - |
| count_by_severity | 335 | 18 | 1.6 | 271.1 | 8.7 | 511.9 | 174x | - |
| span_duration_by_service | 335 | 18 | 37.1 | 240.2 | 138.8 | 606.8 | 6.47x | - |
| distinct_users_by_service | 335 | 18 | 30.1 | 1,727.1 | 105.2 | 2,699.4 | 57x | - |
| error_count_by_service | 334 | 18 | 1.5 | 197.4 | 7.1 | 340.0 | 128x | - |
