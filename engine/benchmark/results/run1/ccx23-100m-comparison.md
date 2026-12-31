# Olly and ClickHouse: ccx23-100m

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1.

- Olly Engine ran on this VM: Hetzner CCX23 olly-engine, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `olly-ccx23-100m`, started 2026-12-31T12:25:19+0000.
- ClickHouse 26.12.13.5 ran on this VM: Hetzner CCX23 olly-ch, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `clickhouse-ccx23-100m`, started 2026-12-31T12:29:19+0000.
- These are two separate machines of the same type, so some of a small difference can come from the machines.
- Both runs used the same start time, so the rows are identical.
- Under load, each engine takes half of its own measured peak insert rate, so the background rates differ.
- See README.md for the known differences in fairness.

## Gate 3

| item | target | measured | result |
|---|---|---|---|
| 3A ingest | 2.5x the collector path (or 40% of its CPU) and 1.2x direct insert | 5.36x, 3.07x, 7.12x, 3.13x | pass |
| 3B disk | at most 50% | 34% | pass |
| 3C recent triage | 10x faster p95, every query and state | geometric mean 6.99x, lowest 3.35x | **FAIL** |
| 3D full-text search | 3x faster p95, every query and state | geometric mean 1.72x, lowest 0.07x | **FAIL** |
| 3E trace lookup | 5x faster p95 and below 20 ms, every query and state | geometric mean 6.64x, lowest 6.25x | pass |
| 3F aggregation | 0.85x p95 or better, every query and state | geometric mean 29x, lowest 4.70x | pass |

## 3A. Ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector | 697,124 | 130,106 | 5.36x | 4.854 | 31.428 | 15% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert | 697,124 | 227,277 | 3.07x | 4.854 | 17.585 | 28% | 1.2x rows/s | pass |
| traces | OTLP through the collector | 984,244 | 138,235 | 7.12x | 3.196 | 29.66 | 11% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert | 984,244 | 314,902 | 3.13x | 3.196 | 12.713 | 25% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the 4 cores.

## 3B. Disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse | result |
|---|---|---|---|---|---|---|
| everything | 3,971 | 11,783 | 33.09 | 98.19 | 34% | pass |
| logs | 3,351 | 9,946 | 33.51 | 99.46 | 34% | pass |
| traces | 619 | 1,837 | 30.97 | 91.87 | 34% | pass |

Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses 7,050 MB.

## 3C. Recent triage

Target: p95 at least 10x faster.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | hot | 1.8 | 20.5 | 12x | pass |
| service_errors_newest_100 | hot | 6.5 | 26.5 | 4.10x | **FAIL** |
| service_30m_newest_100 | hot | 4.1 | 13.6 | 3.35x | **FAIL** |
| pod_newest_100 | hot | 3.2 | 24.9 | 7.70x | **FAIL** |
| rare_attribute_newest_100 | hot | 11.6 | 158.9 | 14x | pass |

2 of 5 rows pass. Geometric mean of the ratios: 6.99x, lowest 3.35x. The item passes when every row passes.

## 3D. Full-text search

Target: p95 at least 3x faster, on uncached data and under load. Cold is one run per query. The hot times are in the last table.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 315.5 | 22.6 | 0.07x | **FAIL** |
| rare_phrase | cold | 99.5 | 329.4 | 3.31x | pass |
| rare_token | cold | 142.3 | 261.5 | 1.84x | **FAIL** |
| request_id | cold | 62.3 | 2,083.0 | 33x | pass |
| count_common_substring | cold | 2,068.7 | 2,121.4 | 1.03x | **FAIL** |

2 of 5 rows pass. Geometric mean of the ratios: 1.72x, lowest 0.07x. The item passes when every row passes.

## 3E. Trace lookup

Target: p95 at least 5x faster, and Olly below 20 ms.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | hot | 5.4 | 38.4 | 7.05x | pass |
| trace_endpoint | hot | 5.6 | 35.1 | 6.25x | pass |

2 of 2 rows pass. Geometric mean of the ratios: 6.64x, lowest 6.25x. The item passes when every row passes.

## 3F. Aggregation

Target: at least 0.85x the speed of ClickHouse at p95. Faster than the 1.2x of the spec also passes.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | hot | 1.5 | 22.0 | 14x | pass |
| count_by_service_minute_all | hot | 26.5 | 1,075.5 | 41x | pass |
| count_by_severity | hot | 6.6 | 648.7 | 98x | pass |
| span_duration_by_service | hot | 57.2 | 268.5 | 4.70x | pass |
| distinct_users_by_service | hot | 115.8 | 4,107.9 | 35x | pass |
| error_count_by_service | hot | 6.6 | 441.2 | 67x | pass |

6 of 6 rows pass. Geometric mean of the ratios: 29x, lowest 4.70x. The item passes when every row passes.

## 3G. Memory

Target: peak RSS during ingest with queries (`under_load`) at most 50% of ClickHouse.

| phase | Olly peak RSS MB | ClickHouse peak RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, peak |
|---|---|---|---|---|---|
| load_traces | 591 | 8,787 | 531 | 6,794 | 7% |
| load_logs | 912 | 7,625 | 872 | 6,438 | 12% |
| cold | 828 | 899 | 703 | 847 | 92% |
| hot | 941 | 1,963 | 906 | 1,581 | 48% |

## Every query, in ms

O is Olly and C is ClickHouse. The mean number of results of the hot runs is a check that both engines answered the same question.

| query | cold O | cold C | hot p50 O | hot p50 C | hot p95 O | hot p95 C | load p50 O | load p50 C | load p95 O | load p95 C | hot p50, C / O | results O | results C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 3.5 | 39.1 | 1.1 | 18.1 | 1.8 | 20.5 | 0.7 | - | 3.8 | - | 16.7x | 100.0 | 100.0 |
| service_errors_newest_100 | 25.9 | 37.8 | 2.7 | 19.9 | 6.5 | 26.5 | 3.5 | - | 8.5 | - | 7.3x | 100.0 | 100.0 |
| service_30m_newest_100 | 4.9 | 17.1 | 1.9 | 9.3 | 4.1 | 13.6 | 3.4 | - | 12.1 | - | 4.8x | 100.0 | 100.0 |
| pod_newest_100 | 7.3 | 22.3 | 2.1 | 17.5 | 3.2 | 24.9 | 4.7 | - | 7.7 | - | 8.3x | 100.0 | 100.0 |
| rare_attribute_newest_100 | 27.8 | 215.1 | 9.8 | 145.2 | 11.6 | 158.9 | 7.9 | - | 9.9 | - | 14.8x | 100.0 | 100.0 |
| substring_in_token_newest_100 | 315.5 | 22.6 | 27.3 | 25.1 | 36.2 | 45.5 | 0.7 | - | 1.3 | - | 0.9x | 100.0 | 100.0 |
| rare_phrase | 99.5 | 329.4 | 69.0 | 169.0 | 241.0 | 194.9 | 325.0 | - | 469.6 | - | 2.4x | 100.0 | 100.0 |
| rare_token | 142.3 | 261.5 | 65.2 | 155.7 | 67.7 | 173.3 | 98.6 | - | 288.4 | - | 2.4x | 97.0 | 97.0 |
| request_id | 62.3 | 2,083.0 | 36.0 | 1,730.9 | 49.5 | 1,782.5 | 65.6 | - | 214.5 | - | 48.1x | 1.0 | 1.0 |
| count_common_substring | 2,068.7 | 2,121.4 | 887.0 | 2,102.1 | 1,010.2 | 167,125.2 | 2,162.1 | - | 2,515.8 | - | 2.4x | 1.0 | 1.0 |
| spans_by_trace_id | 12.5 | 35.5 | 3.7 | 30.9 | 5.4 | 38.4 | 4.1 | - | 5.0 | - | 8.3x | 7.6 | 7.6 |
| trace_endpoint | 9.0 | 30.0 | 4.8 | 29.6 | 5.6 | 35.1 | 3.7 | - | 4.7 | - | 6.1x | 18.6 | 18.6 |
| count_by_service_minute_1h | 1.3 | 21.2 | 1.0 | 20.6 | 1.5 | 22.0 | 1.2 | - | 1.6 | - | 19.7x | 1,219.1 | 1,219.1 |
| count_by_service_minute_all | 29.1 | 1,003.0 | 22.3 | 1,033.7 | 26.5 | 1,075.5 | 38.1 | - | 142.0 | - | 46.4x | 86,413.9 | 86,413.9 |
| count_by_severity | 7.0 | 690.9 | 6.0 | 619.0 | 6.6 | 648.7 | 9.9 | - | 11.1 | - | 104.0x | 4.0 | 4.0 |
| span_duration_by_service | 182.7 | 324.1 | 54.2 | 259.9 | 57.2 | 268.5 | 74.0 | - | 248.1 | - | 4.8x | 17.0 | 17.0 |
| distinct_users_by_service | 387.6 | 4,456.9 | 114.2 | 3,998.5 | 115.8 | 4,107.9 | 194.3 | - | 452.5 | - | 35.0x | 20.0 | 20.0 |
| error_count_by_service | 8.4 | 420.3 | 5.4 | 409.1 | 6.6 | 441.2 | 11.4 | - | 14.1 | - | 76.3x | 10.0 | 10.0 |

Queries left out:

- service_newest_100, under load: ClickHouse has no valid answer
- service_errors_newest_100, under load: ClickHouse has no valid answer
- service_30m_newest_100, under load: ClickHouse has no valid answer
- pod_newest_100, under load: ClickHouse has no valid answer
- rare_attribute_newest_100, under load: ClickHouse has no valid answer
- substring_in_token_newest_100, under load: ClickHouse has no valid answer
- rare_phrase, under load: ClickHouse has no valid answer
- rare_token, under load: ClickHouse has no valid answer
- request_id, under load: ClickHouse has no valid answer
- count_common_substring, under load: ClickHouse has no valid answer
- spans_by_trace_id, under load: ClickHouse has no valid answer
- trace_endpoint, under load: ClickHouse has no valid answer
- count_by_service_minute_1h, under load: ClickHouse has no valid answer
- count_by_service_minute_all, under load: ClickHouse has no valid answer
- count_by_severity, under load: ClickHouse has no valid answer
- span_duration_by_service, under load: ClickHouse has no valid answer
- distinct_users_by_service, under load: ClickHouse has no valid answer
- error_count_by_service, under load: ClickHouse has no valid answer
