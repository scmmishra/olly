# Olly and ClickHouse: 10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1.

- Olly Engine ran on this VM: the VM that also ran ClickHouse. Result `olly-10m`, started 2026-12-31T18:11:43+0000.
- ClickHouse 26.12.13.5 ran on this VM: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `clickhouse-10m`, started 2026-12-31T18:12:30+0000.
- This test ran both engines on one machine, one after the other. The full run uses two machines.
- Both runs used the same start time, so the rows are identical.
- See README.md for the known differences in fairness.


## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.17x | 2.12x | 4 of 4 | pass |
| 3B disk | after the load | at most 50% of ClickHouse | 33% | - | - | pass |
| 3C recent triage | cold | 10x faster | 8.46x | 6.08x | 2 of 5 | **FAIL** |
| 3C recent triage | hot | 10x faster | 8.84x | 7.28x | 2 of 5 | **FAIL** |
| 3C recent triage | under load | 10x faster | 8.28x | 5.93x | 1 of 5 | **FAIL** |
| 3C recent triage | all states | 10x faster | 8.52x | 5.93x | 5 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 5.63x | 1.77x | 3 of 5 | **FAIL** |
| 3D full-text search | hot | 3x faster | 6.52x | 1.22x | 4 of 5 | **FAIL** |
| 3D full-text search | under load | 3x faster | 8.07x | 1.91x | 4 of 5 | **FAIL** |
| 3D full-text search | all states | 3x faster | 6.67x | 1.22x | 11 of 15 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 16x | 14x | 2 of 2 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 18x | 16x | 2 of 2 | pass |
| 3E trace lookup | under load | 5x faster, and Olly below 20 ms | 14x | 14x | 2 of 2 | pass |
| 3E trace lookup | all states | 5x faster, and Olly below 20 ms | 16x | 14x | 6 of 6 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 15x | 3.91x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 18x | 5.12x | 6 of 6 | pass |
| 3F aggregation | under load | at least 0.85x the speed | 25x | 7.03x | 6 of 6 | pass |
| 3F aggregation | all states | at least 0.85x the speed | 19x | 3.91x | 18 of 18 | pass |
| 3G memory | cold | at most 50% of the peak RSS | 23% | - | - | pass |
| 3G memory | hot | at most 50% of the peak RSS | 25% | - | - | pass |
| 3G memory | under load | at most 50% of the peak RSS | 30% | - | - | pass |

The rule is strict: every query must reach the target. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

## Background load

| engine | rows/s wanted | rows/s reached | rows added | seconds |
|---|---|---|---|---|
| Olly | 60,000 | 59,911 | 705,000 | 12 |
| ClickHouse | 60,000 | 61,204 | 2,800,863 | 46 |

## Rows held at the end of each phase

| phase | engine | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|---|
| cold | Olly | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| cold | ClickHouse | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | Olly | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | ClickHouse | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load | Olly | 10,705,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load | ClickHouse | 12,800,863 | 10,000,000 | 2,000,000 | 2,000,000 |

## Timeouts and errors

None.

## Every query, in ms

O is Olly and C is ClickHouse. Cold is the median of the rounds.

| query | cold O | cold C | hot p50 O | hot p50 C | hot p95 O | hot p95 C | load p50 O | load p50 C | load p95 O | load p95 C | cold C / O | hot p50 C / O | load p50 C / O |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 3.0 | 31.0 | 0.8 | 11.9 | 1.8 | 18.5 | 0.9 | 12.4 | 2.0 | 16.3 | 10x | 14x | 14x |
| service_errors_newest_100 | 12.8 | 77.9 | 2.4 | 20.9 | 6.6 | 48.1 | 2.5 | 19.7 | 8.3 | 49.1 | 6.08x | 8.56x | 7.82x |
| service_30m_newest_100 | 2.7 | 20.6 | 1.3 | 9.9 | 2.1 | 15.8 | 1.1 | 9.9 | 2.4 | 22.2 | 7.59x | 7.86x | 9.12x |
| pod_newest_100 | 2.2 | 16.7 | 1.8 | 16.2 | 2.9 | 21.9 | 1.8 | 16.0 | 2.9 | 21.0 | 7.62x | 9.01x | 8.86x |
| rare_attribute_newest_100 | 10.2 | 122.6 | 8.7 | 115.7 | 10.0 | 130.5 | 8.8 | 134.4 | 12.2 | 146.7 | 12x | 13x | 15x |
| substring_in_token_newest_100 | 3.5 | 22.5 | 1.7 | 21.6 | 1.8 | 26.4 | 1.8 | 32.0 | 3.9 | 43.2 | 6.44x | 12x | 18x |
| rare_phrase | 28.0 | 49.7 | 5.3 | 21.0 | 18.4 | 22.4 | 5.4 | 32.0 | 18.9 | 36.2 | 1.77x | 3.92x | 5.90x |
| rare_token | 9.0 | 35.9 | 5.3 | 21.5 | 5.8 | 22.5 | 5.5 | 22.6 | 7.8 | 29.5 | 4.00x | 4.05x | 4.14x |
| request_id | 5.0 | 333.0 | 4.0 | 265.4 | 5.6 | 280.1 | 4.1 | 280.2 | 5.6 | 435.0 | 67x | 66x | 69x |
| count_common_substring | 133.1 | 248.0 | 77.0 | 236.2 | 91.3 | 314.1 | 81.4 | 315.2 | 93.7 | 512.1 | 1.86x | 3.07x | 3.87x |
| spans_by_trace_id | 2.7 | 39.3 | 1.8 | 25.0 | 2.3 | 43.5 | 1.8 | 25.5 | 2.6 | 34.8 | 14x | 14x | 14x |
| trace_endpoint | 1.9 | 34.4 | 1.6 | 26.2 | 1.9 | 31.9 | 1.8 | 29.2 | 3.0 | 42.5 | 18x | 17x | 16x |
| count_by_service_minute_1h | 0.8 | 9.7 | 0.7 | 8.1 | 0.8 | 9.3 | 0.7 | 7.8 | 0.9 | 9.7 | 12x | 11x | 11x |
| count_by_service_minute_all | 25.9 | 124.7 | 13.1 | 123.7 | 16.9 | 130.9 | 16.1 | 137.4 | 19.2 | 185.8 | 4.82x | 9.41x | 8.52x |
| count_by_severity | 1.1 | 71.9 | 0.7 | 71.1 | 1.0 | 88.9 | 0.6 | 69.9 | 1.0 | 79.6 | 67x | 108x | 110x |
| span_duration_by_service | 10.6 | 41.5 | 5.9 | 31.0 | 6.5 | 33.3 | 5.8 | 52.7 | 8.3 | 58.3 | 3.91x | 5.24x | 9.06x |
| distinct_users_by_service | 31.6 | 474.0 | 20.6 | 429.5 | 23.0 | 435.4 | 20.5 | 585.4 | 22.6 | 773.7 | 15x | 21x | 29x |
| error_count_by_service | 0.9 | 50.0 | 0.6 | 49.9 | 1.1 | 52.0 | 0.6 | 81.5 | 0.9 | 92.9 | 57x | 84x | 133x |

## Every cold round, in ms

The first value is the first round. The first query after a start also pays the one-off costs of the start.

| query | Olly | ClickHouse |
|---|---|---|
| service_newest_100 | 1.3 / 3.0 / 3.1 | 29.5 / 31.0 / 31.3 |
| service_errors_newest_100 | 11.2 / 12.8 / 13.2 | 77.9 / 78.9 / 76.4 |
| service_30m_newest_100 | 3.2 / 2.7 / 1.9 | 21.2 / 20.6 / 20.1 |
| pod_newest_100 | 2.2 / 2.1 / 2.3 | 16.7 / 16.6 / 23.9 |
| rare_attribute_newest_100 | 10.2 / 10.2 / 10.5 | 122.6 / 119.7 / 126.8 |
| substring_in_token_newest_100 | 3.3 / 3.5 / 3.6 | 22.7 / 22.5 / 22.3 |
| rare_phrase | 25.0 / 28.0 / 28.8 | 51.8 / 49.7 / 46.2 |
| rare_token | 9.1 / 9.0 / 8.9 | 35.2 / 35.9 / 42.1 |
| request_id | 5.5 / 5.0 / 4.9 | 333.0 / 329.0 / 343.1 |
| count_common_substring | 135.7 / 133.1 / 130.9 | 248.0 / 242.1 / 250.2 |
| spans_by_trace_id | 2.7 / 2.6 / 2.8 | 40.0 / 39.3 / 39.1 |
| trace_endpoint | 1.9 / 2.1 / 1.9 | 36.7 / 32.4 / 34.4 |
| count_by_service_minute_1h | 1.1 / 0.8 / 0.8 | 9.7 / 9.2 / 9.7 |
| count_by_service_minute_all | 21.9 / 26.1 / 25.9 | 124.9 / 119.9 / 124.7 |
| count_by_severity | 1.1 / 1.0 / 1.1 | 73.2 / 69.7 / 71.9 |
| span_duration_by_service | 10.6 / 10.7 / 10.2 | 42.1 / 41.5 / 39.4 |
| distinct_users_by_service | 31.6 / 33.3 / 30.0 | 487.4 / 471.0 / 474.0 |
| error_count_by_service | 0.9 / 0.9 / 0.8 | 50.6 / 48.8 / 50.0 |

## Forms of the ClickHouse queries

Two queries have two reasonable forms in SQL. ClickHouse ran both. This comparison uses the faster one of each state.

| query | state | form | p50 ms | p95 ms | used |
|---|---|---|---|---|---|
| count_common_substring | cold | text index | 248.0 | - | yes |
| count_common_substring | cold | plain scan | 584.3 | - |  |
| count_common_substring | hot | text index | 236.2 | 314.1 | yes |
| count_common_substring | hot | plain scan | 446.7 | 455.6 |  |
| count_common_substring | under load | text index | 315.2 | 512.1 | yes |
| count_common_substring | under load | plain scan | 583.9 | 830.1 |  |
| substring_in_token_newest_100 | cold | scan from the newest row | 22.5 | - | yes |
| substring_in_token_newest_100 | cold | text index | 186.7 | - |  |
| substring_in_token_newest_100 | hot | scan from the newest row | 21.6 | 26.4 | yes |
| substring_in_token_newest_100 | hot | text index | 146.8 | 155.3 |  |
| substring_in_token_newest_100 | under load | scan from the newest row | 32.0 | 43.2 | yes |
| substring_in_token_newest_100 | under load | text index | 190.6 | 319.0 |  |

## Number of results

The mean number of results per query is equal for 54 of 54 pairs of query and state.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector | 739,953 | 146,774 | 5.04x | 4.628 | 28.64 | 16% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert | 739,953 | 348,551 | 2.12x | 4.628 | 12.192 | 38% | 1.2x rows/s | pass |
| traces | OTLP through the collector | 1,147,348 | 121,291 | 9.46x | 2.755 | 27.4 | 10% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert | 1,147,348 | 385,511 | 2.98x | 2.755 | 10.655 | 26% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

## 3B disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse | result |
|---|---|---|---|---|---|---|
| everything | 403 | 1,232 | 33.59 | 102.69 | 33% | pass |
| logs | 340 | 1,048 | 34.04 | 104.75 | 32% | pass |
| traces | 63 | 185 | 31.31 | 92.4 | 34% | pass |

Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses 734 MB.

## 3C recent triage

Target: 10x faster. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.0 | 31.0 | 10x | pass |
| service_errors_newest_100 | cold | 12.8 | 77.9 | 6.08x | **FAIL** |
| service_30m_newest_100 | cold | 2.7 | 20.6 | 7.59x | **FAIL** |
| pod_newest_100 | cold | 2.2 | 16.7 | 7.62x | **FAIL** |
| rare_attribute_newest_100 | cold | 10.2 | 122.6 | 12x | pass |
| service_newest_100 | hot | 1.8 | 18.5 | 10x | pass |
| service_errors_newest_100 | hot | 6.6 | 48.1 | 7.28x | **FAIL** |
| service_30m_newest_100 | hot | 2.1 | 15.8 | 7.50x | **FAIL** |
| pod_newest_100 | hot | 2.9 | 21.9 | 7.43x | **FAIL** |
| rare_attribute_newest_100 | hot | 10.0 | 130.5 | 13x | pass |
| service_newest_100 | under load | 2.0 | 16.3 | 8.21x | **FAIL** |
| service_errors_newest_100 | under load | 8.3 | 49.1 | 5.93x | **FAIL** |
| service_30m_newest_100 | under load | 2.4 | 22.2 | 9.13x | **FAIL** |
| pod_newest_100 | under load | 2.9 | 21.0 | 7.25x | **FAIL** |
| rare_attribute_newest_100 | under load | 12.2 | 146.7 | 12x | pass |

## 3D full-text search

Target: 3x faster. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 3.5 | 22.5 | 6.44x | pass |
| rare_phrase | cold | 28.0 | 49.7 | 1.77x | **FAIL** |
| rare_token | cold | 9.0 | 35.9 | 4.00x | pass |
| request_id | cold | 5.0 | 333.0 | 67x | pass |
| count_common_substring | cold | 133.1 | 248.0 | 1.86x | **FAIL** |
| substring_in_token_newest_100 | hot | 1.8 | 26.4 | 14x | pass |
| rare_phrase | hot | 18.4 | 22.4 | 1.22x | **FAIL** |
| rare_token | hot | 5.8 | 22.5 | 3.89x | pass |
| request_id | hot | 5.6 | 280.1 | 50x | pass |
| count_common_substring | hot | 91.3 | 314.1 | 3.44x | pass |
| substring_in_token_newest_100 | under load | 3.9 | 43.2 | 11x | pass |
| rare_phrase | under load | 18.9 | 36.2 | 1.91x | **FAIL** |
| rare_token | under load | 7.8 | 29.5 | 3.80x | pass |
| request_id | under load | 5.6 | 435.0 | 77x | pass |
| count_common_substring | under load | 93.7 | 512.1 | 5.46x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 2.7 | 39.3 | 14x | pass |
| trace_endpoint | cold | 1.9 | 34.4 | 18x | pass |
| spans_by_trace_id | hot | 2.3 | 43.5 | 19x | pass |
| trace_endpoint | hot | 1.9 | 31.9 | 16x | pass |
| spans_by_trace_id | under load | 2.6 | 34.8 | 14x | pass |
| trace_endpoint | under load | 3.0 | 42.5 | 14x | pass |

## 3F aggregation

Target: at least 0.85x the speed. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 0.8 | 9.7 | 12x | pass |
| count_by_service_minute_all | cold | 25.9 | 124.7 | 4.82x | pass |
| count_by_severity | cold | 1.1 | 71.9 | 67x | pass |
| span_duration_by_service | cold | 10.6 | 41.5 | 3.91x | pass |
| distinct_users_by_service | cold | 31.6 | 474.0 | 15x | pass |
| error_count_by_service | cold | 0.9 | 50.0 | 57x | pass |
| count_by_service_minute_1h | hot | 0.8 | 9.3 | 12x | pass |
| count_by_service_minute_all | hot | 16.9 | 130.9 | 7.73x | pass |
| count_by_severity | hot | 1.0 | 88.9 | 91x | pass |
| span_duration_by_service | hot | 6.5 | 33.3 | 5.12x | pass |
| distinct_users_by_service | hot | 23.0 | 435.4 | 19x | pass |
| error_count_by_service | hot | 1.1 | 52.0 | 47x | pass |
| count_by_service_minute_1h | under load | 0.9 | 9.7 | 11x | pass |
| count_by_service_minute_all | under load | 19.2 | 185.8 | 9.70x | pass |
| count_by_severity | under load | 1.0 | 79.6 | 81x | pass |
| span_duration_by_service | under load | 8.3 | 58.3 | 7.03x | pass |
| distinct_users_by_service | under load | 22.6 | 773.7 | 34x | pass |
| error_count_by_service | under load | 0.9 | 92.9 | 106x | pass |

## 3G memory

Target: peak RSS at most 50% of ClickHouse. The spec asks for it during ingest with queries, which is the state under load.

| phase | Olly peak RSS MB | ClickHouse peak RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, peak | result |
|---|---|---|---|---|---|---|
| load_traces | 466 | 8,182 | 271 | 5,854 | 6% | pass |
| load_logs | 743 | 7,376 | 692 | 5,731 | 10% | pass |
| cold | 181 | 787 | 149 | 764 | 23% | pass |
| hot | 224 | 887 | 176 | 818 | 25% | pass |
| under load | 442 | 1,470 | 420 | 1,253 | 30% | pass |
