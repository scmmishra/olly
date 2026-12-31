# Olly and ClickHouse: ccx23-100m-run2

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1.

- Olly Engine ran on this VM: Hetzner CCX23 olly-engine, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `olly-ccx23-100m-run2`, started 2026-12-31T18:26:42+0000.
- ClickHouse 26.12.13.5 ran on this VM: Hetzner CCX23 olly-ch, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `clickhouse-ccx23-100m-run2`, started 2026-12-31T18:25:11+0000.
- These are two separate machines of the same type, so some of a small difference can come from the machines.
- Both runs used the same start time, so the rows are identical.
- See README.md for the known differences in fairness.


## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.27x | 2.95x | 4 of 4 | pass |
| 3B disk | after the load | at most 50% of ClickHouse | 34% | - | - | pass |
| 3C recent triage | cold | 10x faster | 3.54x | 1.47x | 0 of 5 | **FAIL** |
| 3C recent triage | hot | 10x faster | 5.97x | 2.91x | 1 of 5 | **FAIL** |
| 3C recent triage | under load | 10x faster | 5.55x | 3.87x | 1 of 5 | **FAIL** |
| 3C recent triage | all states | 10x faster | 4.90x | 1.47x | 2 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 3.96x | 0.81x | 2 of 5 | **FAIL** |
| 3D full-text search | hot | 3x faster | 6.39x | 0.74x | 3 of 5 | **FAIL** |
| 3D full-text search | under load | 3x faster | 12x | 1.89x | 3 of 5 | **FAIL** |
| 3D full-text search | all states | 3x faster | 6.71x | 0.74x | 8 of 15 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 3.74x | 3.05x | 0 of 2 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 6.50x | 5.42x | 2 of 2 | pass |
| 3E trace lookup | under load | 5x faster, and Olly below 20 ms | 29x | 26x | 2 of 2 | pass |
| 3E trace lookup | all states | 5x faster, and Olly below 20 ms | 8.85x | 3.05x | 4 of 6 | **FAIL** |
| 3F aggregation | cold | at least 0.85x the speed | 20x | 1.86x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 28x | 5.24x | 6 of 6 | pass |
| 3F aggregation | under load | at least 0.85x the speed | 99x | 22x | 6 of 6 | pass |
| 3F aggregation | all states | at least 0.85x the speed | 38x | 1.86x | 18 of 18 | pass |
| 3G memory | cold | at most 50% of the peak RSS | 88% | - | - | **FAIL** |
| 3G memory | hot | at most 50% of the peak RSS | 53% | - | - | **FAIL** |
| 3G memory | under load | at most 50% of the peak RSS | 46% | - | - | pass |

The rule is strict: every query must reach the target. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

## Background load

| engine | rows/s wanted | rows/s reached | rows added | seconds |
|---|---|---|---|---|
| Olly | 115,000 | 114,819 | 4,500,000 | 39 |
| ClickHouse | 115,000 | 114,986 | 113,801,701 | 990 |

## Rows held at the end of each phase

| phase | engine | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|---|
| cold | Olly | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| cold | ClickHouse | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| hot | Olly | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| hot | ClickHouse | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| under load | Olly | 104,500,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| under load | ClickHouse | 213,801,701 | 100,000,000 | 20,000,000 | 20,000,000 |

## Timeouts and errors

A query is stopped after 60 s. It counts with that time in the latencies.

| engine | query | form | state | runs | timeouts | other errors | wrong results | runs left out |
|---|---|---|---|---|---|---|---|---|
| ClickHouse | count_common_substring | text index | hot | 4 | 3 | 0 | 0 | 26 |
| ClickHouse | count_common_substring | text index | under load | 6 | 3 | 0 | 0 | 14 |

## Every query, in ms

O is Olly and C is ClickHouse. Cold is the median of the rounds.

| query | cold O | cold C | hot p50 O | hot p50 C | hot p95 O | hot p95 C | load p50 O | load p50 C | load p95 O | load p95 C | cold C / O | hot p50 C / O | load p50 C / O |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5.5 | 49.4 | 1.2 | 20.2 | 2.3 | 23.2 | 2.5 | 27.9 | 5.7 | 33.3 | 9.02x | 17x | 11x |
| service_errors_newest_100 | 32.9 | 48.4 | 2.9 | 23.3 | 6.7 | 31.0 | 3.1 | 30.4 | 9.2 | 35.4 | 1.47x | 7.92x | 9.84x |
| service_30m_newest_100 | 6.4 | 16.0 | 2.1 | 9.2 | 4.4 | 12.9 | 1.9 | 12.0 | 3.9 | 15.8 | 2.49x | 4.47x | 6.29x |
| pod_newest_100 | 7.2 | 19.5 | 2.4 | 13.5 | 3.7 | 17.0 | 2.6 | 15.9 | 3.6 | 18.4 | 2.73x | 5.72x | 6.13x |
| rare_attribute_newest_100 | 28.3 | 174.0 | 10.3 | 131.2 | 11.8 | 146.3 | 11.0 | 113.1 | 13.3 | 148.3 | 6.15x | 13x | 10x |
| substring_in_token_newest_100 | 5.2 | 64.6 | 1.5 | 59.7 | 1.9 | 66.7 | 1.5 | 52.8 | 1.8 | 70.4 | 13x | 39x | 34x |
| rare_phrase | 418.2 | 336.8 | 67.2 | 169.6 | 239.5 | 176.8 | 74.7 | 347.6 | 271.8 | 578.0 | 0.81x | 2.53x | 4.65x |
| rare_token | 137.9 | 289.3 | 65.0 | 176.8 | 83.3 | 184.7 | 70.5 | 291.2 | 174.2 | 329.6 | 2.10x | 2.72x | 4.13x |
| request_id | 52.6 | 2,343.8 | 35.4 | 1,934.2 | 49.3 | 2,017.4 | 36.6 | 3,820.1 | 50.7 | 5,765.0 | 45x | 55x | 104x |
| count_common_substring | 2,093.5 | 2,172.9 | 898.9 | 4,390.5 | 1,028.8 | 4,557.0 | 987.1 | 10,909.4 | 1,398.6 | 18,894.5 | 1.04x | 4.88x | 11x |
| spans_by_trace_id | 11.7 | 35.6 | 3.7 | 29.7 | 4.9 | 38.2 | 3.9 | 100.8 | 5.3 | 139.3 | 3.05x | 7.94x | 26x |
| trace_endpoint | 8.3 | 38.3 | 4.3 | 31.8 | 6.6 | 35.8 | 3.5 | 99.8 | 4.5 | 141.1 | 4.59x | 7.37x | 29x |
| count_by_service_minute_1h | 1.2 | 20.3 | 1.4 | 20.5 | 1.6 | 25.8 | 1.3 | 46.1 | 1.5 | 64.1 | 17x | 15x | 35x |
| count_by_service_minute_all | 38.5 | 1,110.8 | 28.1 | 1,031.8 | 32.2 | 1,099.5 | 29.7 | 3,990.9 | 33.0 | 5,769.6 | 29x | 37x | 134x |
| count_by_severity | 7.5 | 635.9 | 7.1 | 622.8 | 7.7 | 647.2 | 7.7 | 2,755.7 | 10.0 | 4,922.2 | 85x | 88x | 358x |
| span_duration_by_service | 173.8 | 324.0 | 55.7 | 259.0 | 57.0 | 298.5 | 61.3 | 861.4 | 63.4 | 1,384.9 | 1.86x | 4.65x | 14x |
| distinct_users_by_service | 277.6 | 4,463.2 | 118.9 | 4,050.3 | 121.8 | 4,292.4 | 131.0 | 9,701.0 | 249.8 | 19,065.4 | 16x | 34x | 74x |
| error_count_by_service | 7.5 | 415.8 | 6.9 | 407.7 | 8.3 | 481.1 | 7.4 | 851.0 | 9.4 | 1,484.2 | 55x | 59x | 115x |

## Every cold round, in ms

The first value is the first round. The first query after a start also pays the one-off costs of the start.

| query | Olly | ClickHouse |
|---|---|---|
| service_newest_100 | 2.9 / 5.5 / 6.2 | 50.8 / 49.4 / 45.7 |
| service_errors_newest_100 | 34.5 / 32.9 / 32.7 | 46.5 / 48.4 / 49.1 |
| service_30m_newest_100 | 6.4 / 6.7 / 5.6 | 16.3 / 15.8 / 16.0 |
| pod_newest_100 | 5.6 / 7.2 / 8.2 | 19.2 / 21.5 / 19.5 |
| rare_attribute_newest_100 | 20.8 / 28.3 / 28.3 | 174.0 / 180.2 / 173.2 |
| substring_in_token_newest_100 | 4.5 / 5.3 / 5.2 | 63.4 / 68.3 / 64.6 |
| rare_phrase | 398.1 / 427.0 / 418.2 | 347.5 / 336.8 / 329.6 |
| rare_token | 136.6 / 137.9 / 138.8 | 305.0 / 282.0 / 289.3 |
| request_id | 53.5 / 52.6 / 52.2 | 2,360.6 / 2,331.4 / 2,343.8 |
| count_common_substring | 2,093.5 / 2,080.2 / 2,132.4 | 2,172.9 / 2,210.1 / 2,163.1 |
| spans_by_trace_id | 11.6 / 12.7 / 11.7 | 37.3 / 35.6 / 32.9 |
| trace_endpoint | 7.7 / 8.7 / 8.3 | 38.3 / 39.0 / 36.7 |
| count_by_service_minute_1h | 1.5 / 1.2 / 1.2 | 20.7 / 20.3 / 20.2 |
| count_by_service_minute_all | 36.2 / 38.6 / 38.5 | 1,110.8 / 1,117.0 / 1,092.6 |
| count_by_severity | 8.5 / 7.4 / 7.5 | 624.6 / 635.9 / 640.9 |
| span_duration_by_service | 154.7 / 175.9 / 173.8 | 334.0 / 324.0 / 324.0 |
| distinct_users_by_service | 251.2 / 284.2 / 277.6 | 4,500.9 / 4,458.8 / 4,463.2 |
| error_count_by_service | 8.1 / 7.2 / 7.5 | 418.8 / 408.6 / 415.8 |

## Forms of the ClickHouse queries

Two queries have two reasonable forms in SQL. ClickHouse ran both. This comparison uses the faster one of each state.

| query | state | form | p50 ms | p95 ms | used |
|---|---|---|---|---|---|
| count_common_substring | cold | text index | 2,172.9 | - | yes |
| count_common_substring | cold | plain scan | 5,728.6 | - |  |
| count_common_substring | hot | text index | over 60 s | over 60 s |  |
| count_common_substring | hot | plain scan | 4,390.5 | 4,557.0 | yes |
| count_common_substring | under load | text index | 8,087.1 | over 60 s |  |
| count_common_substring | under load | plain scan | 10,909.4 | 18,894.5 | yes |
| substring_in_token_newest_100 | cold | scan from the newest row | 64.6 | - | yes |
| substring_in_token_newest_100 | cold | text index | 234.0 | - |  |
| substring_in_token_newest_100 | hot | scan from the newest row | 59.7 | 66.7 | yes |
| substring_in_token_newest_100 | hot | text index | 179.2 | 209.0 |  |
| substring_in_token_newest_100 | under load | scan from the newest row | 52.8 | 70.4 | yes |
| substring_in_token_newest_100 | under load | text index | 324.8 | 407.4 |  |

## Number of results

The mean number of results per query is equal for 54 of 54 pairs of query and state.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector | 713,085 | 137,197 | 5.20x | 4.712 | 30.252 | 16% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert | 713,085 | 241,517 | 2.95x | 4.712 | 16.588 | 28% | 1.2x rows/s | pass |
| traces | OTLP through the collector | 1,010,048 | 141,984 | 7.11x | 3.103 | 28.08 | 11% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert | 1,010,048 | 332,303 | 3.04x | 3.103 | 12.008 | 26% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

## 3B disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse | result |
|---|---|---|---|---|---|---|
| everything | 3,971 | 11,804 | 33.09 | 98.37 | 34% | pass |
| logs | 3,351 | 9,967 | 33.51 | 99.67 | 34% | pass |
| traces | 619 | 1,837 | 30.96 | 91.86 | 34% | pass |

Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses 7,051 MB.

## 3C recent triage

Target: 10x faster. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 5.5 | 49.4 | 9.02x | **FAIL** |
| service_errors_newest_100 | cold | 32.9 | 48.4 | 1.47x | **FAIL** |
| service_30m_newest_100 | cold | 6.4 | 16.0 | 2.49x | **FAIL** |
| pod_newest_100 | cold | 7.2 | 19.5 | 2.73x | **FAIL** |
| rare_attribute_newest_100 | cold | 28.3 | 174.0 | 6.15x | **FAIL** |
| service_newest_100 | hot | 2.3 | 23.2 | 9.95x | **FAIL** |
| service_errors_newest_100 | hot | 6.7 | 31.0 | 4.61x | **FAIL** |
| service_30m_newest_100 | hot | 4.4 | 12.9 | 2.91x | **FAIL** |
| pod_newest_100 | hot | 3.7 | 17.0 | 4.58x | **FAIL** |
| rare_attribute_newest_100 | hot | 11.8 | 146.3 | 12x | pass |
| service_newest_100 | under load | 5.7 | 33.3 | 5.87x | **FAIL** |
| service_errors_newest_100 | under load | 9.2 | 35.4 | 3.87x | **FAIL** |
| service_30m_newest_100 | under load | 3.9 | 15.8 | 4.04x | **FAIL** |
| pod_newest_100 | under load | 3.6 | 18.4 | 5.18x | **FAIL** |
| rare_attribute_newest_100 | under load | 13.3 | 148.3 | 11x | pass |

## 3D full-text search

Target: 3x faster. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 5.2 | 64.6 | 13x | pass |
| rare_phrase | cold | 418.2 | 336.8 | 0.81x | **FAIL** |
| rare_token | cold | 137.9 | 289.3 | 2.10x | **FAIL** |
| request_id | cold | 52.6 | 2,343.8 | 45x | pass |
| count_common_substring | cold | 2,093.5 | 2,172.9 | 1.04x | **FAIL** |
| substring_in_token_newest_100 | hot | 1.9 | 66.7 | 36x | pass |
| rare_phrase | hot | 239.5 | 176.8 | 0.74x | **FAIL** |
| rare_token | hot | 83.3 | 184.7 | 2.22x | **FAIL** |
| request_id | hot | 49.3 | 2,017.4 | 41x | pass |
| count_common_substring | hot | 1,028.8 | 4,557.0 | 4.43x | pass |
| substring_in_token_newest_100 | under load | 1.8 | 70.4 | 39x | pass |
| rare_phrase | under load | 271.8 | 578.0 | 2.13x | **FAIL** |
| rare_token | under load | 174.2 | 329.6 | 1.89x | **FAIL** |
| request_id | under load | 50.7 | 5,765.0 | 114x | pass |
| count_common_substring | under load | 1,398.6 | 18,894.5 | 14x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.7 | 35.6 | 3.05x | **FAIL** |
| trace_endpoint | cold | 8.3 | 38.3 | 4.59x | **FAIL** |
| spans_by_trace_id | hot | 4.9 | 38.2 | 7.78x | pass |
| trace_endpoint | hot | 6.6 | 35.8 | 5.42x | pass |
| spans_by_trace_id | under load | 5.3 | 139.3 | 26x | pass |
| trace_endpoint | under load | 4.5 | 141.1 | 31x | pass |

## 3F aggregation

Target: at least 0.85x the speed. Cold is the median of the rounds. Hot and under load are the p95.

| query | state | Olly ms | ClickHouse ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.2 | 20.3 | 17x | pass |
| count_by_service_minute_all | cold | 38.5 | 1,110.8 | 29x | pass |
| count_by_severity | cold | 7.5 | 635.9 | 85x | pass |
| span_duration_by_service | cold | 173.8 | 324.0 | 1.86x | pass |
| distinct_users_by_service | cold | 277.6 | 4,463.2 | 16x | pass |
| error_count_by_service | cold | 7.5 | 415.8 | 55x | pass |
| count_by_service_minute_1h | hot | 1.6 | 25.8 | 16x | pass |
| count_by_service_minute_all | hot | 32.2 | 1,099.5 | 34x | pass |
| count_by_severity | hot | 7.7 | 647.2 | 84x | pass |
| span_duration_by_service | hot | 57.0 | 298.5 | 5.24x | pass |
| distinct_users_by_service | hot | 121.8 | 4,292.4 | 35x | pass |
| error_count_by_service | hot | 8.3 | 481.1 | 58x | pass |
| count_by_service_minute_1h | under load | 1.5 | 64.1 | 41x | pass |
| count_by_service_minute_all | under load | 33.0 | 5,769.6 | 175x | pass |
| count_by_severity | under load | 10.0 | 4,922.2 | 493x | pass |
| span_duration_by_service | under load | 63.4 | 1,384.9 | 22x | pass |
| distinct_users_by_service | under load | 249.8 | 19,065.4 | 76x | pass |
| error_count_by_service | under load | 9.4 | 1,484.2 | 158x | pass |

## 3G memory

Target: peak RSS at most 50% of ClickHouse. The spec asks for it during ingest with queries, which is the state under load.

| phase | Olly peak RSS MB | ClickHouse peak RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, peak | result |
|---|---|---|---|---|---|---|
| load_traces | 598 | 8,668 | 531 | 6,668 | 7% | pass |
| load_logs | 973 | 7,611 | 902 | 6,321 | 13% | pass |
| cold | 818 | 925 | 682 | 863 | 88% | **FAIL** |
| hot | 885 | 1,664 | 844 | 1,183 | 53% | **FAIL** |
| under load | 1,303 | 2,816 | 1,241 | 2,098 | 46% | pass |
