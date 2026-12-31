# Olly and ClickHouse: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T21:06:48+0000.
- ClickHouse 26.12.13.5, profile `stock`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `stock-10m`, started 2026-12-31T20:45:50+0000.
- ClickHouse 26.12.13.5, profile `tuned`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `tuned-10m`, started 2026-12-31T20:30:05+0000.
- This test ran everything on one machine, one after the other.

## 3C recent triage, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| service_newest_100 | cold | 6.5 | 64.9 | 173.0 | 7.9 | 71.4 | 179.0 |
| service_errors_newest_100 | cold | 12.0 | 87.4 | 195.6 | 35.2 | 131.7 | 294.2 |
| service_30m_newest_100 | cold | 7.2 | 52.2 | 160.0 | 8.7 | 87.7 | 173.7 |
| pod_newest_100 | cold | 14.5 | 85.0 | 181.5 | 18.0 | 101.1 | 207.9 |
| rare_attribute_newest_100 | cold | 38.6 | 205.7 | 283.5 | 43.3 | 214.0 | 295.5 |
| service_newest_100 | hot | 0.9 | 11.5 | 15.1 | 2.1 | 16.9 | 25.2 |
| service_errors_newest_100 | hot | 2.4 | 19.9 | 29.9 | 8.0 | 57.6 | 87.2 |
| service_30m_newest_100 | hot | 1.7 | 10.0 | 21.6 | 3.3 | 15.3 | 38.9 |
| pod_newest_100 | hot | 2.0 | 19.2 | 24.8 | 3.4 | 28.7 | 41.0 |
| rare_attribute_newest_100 | hot | 9.5 | 115.9 | 86.0 | 11.1 | 141.5 | 105.5 |
| service_newest_100 | under load, common rate | 1.1 | 17.8 | 23.5 | 2.5 | 31.3 | 41.6 |
| service_errors_newest_100 | under load, common rate | 2.9 | 31.8 | 43.2 | 9.1 | 94.3 | 113.1 |
| service_30m_newest_100 | under load, common rate | 1.5 | 14.5 | 25.3 | 2.8 | 28.9 | 43.8 |
| pod_newest_100 | under load, common rate | 2.3 | 29.4 | 34.9 | 4.7 | 196.7 | 116.1 |
| rare_attribute_newest_100 | under load, common rate | 10.6 | 163.3 | 124.4 | 14.4 | 808.4 | 219.9 |
| service_newest_100 | under load, half of own peak | 1.5 | 23.1 | 41.2 | 5.4 | 44.3 | 93.1 |
| service_errors_newest_100 | under load, half of own peak | 4.0 | 51.5 | 96.8 | 19.5 | 196.5 | 267.7 |
| service_30m_newest_100 | under load, half of own peak | 1.9 | 20.8 | 36.8 | 7.1 | 38.8 | 69.6 |
| pod_newest_100 | under load, half of own peak | 3.2 | 111.9 | 93.0 | 14.3 | 173.0 | 216.1 |
| rare_attribute_newest_100 | under load, half of own peak | 13.7 | 487.8 | 319.4 | 59.4 | 1,106.4 | 608.6 |

## 3D full-text search, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 14.6 | 81.6 | 167.3 | 16.7 | 83.8 | 184.3 |
| rare_phrase | cold | 78.5 | 92.2 | 283.9 | 104.5 | 97.0 | 299.9 |
| rare_token | cold | 88.7 | 90.6 | 294.8 | 94.7 | 103.4 | 299.4 |
| request_id | cold | 67.8 | 63.6 | 177.5 | 77.2 | 68.6 | 182.5 |
| count_common_substring | cold | 283.4 | 736.3 | 815.5 | 287.8 | 749.8 | 824.0 |
| substring_in_token_newest_100 | hot | 1.8 | 24.4 | 21.2 | 2.0 | 35.5 | 24.7 |
| rare_phrase | hot | 5.7 | 19.7 | 40.5 | 19.3 | 25.3 | 45.2 |
| rare_token | hot | 6.3 | 20.7 | 39.7 | 7.0 | 25.1 | 41.2 |
| request_id | hot | 4.6 | 17.0 | 30.2 | 6.3 | 19.3 | 41.6 |
| count_common_substring | hot | 88.8 | 529.4 | 533.7 | 102.5 | 624.4 | 620.7 |
| substring_in_token_newest_100 | under load, common rate | 1.9 | 32.9 | 30.0 | 3.5 | 269.9 | 124.1 |
| rare_phrase | under load, common rate | 6.4 | 39.1 | 59.8 | 22.3 | 57.1 | 88.3 |
| rare_token | under load, common rate | 6.9 | 38.3 | 54.5 | 10.3 | 53.4 | 87.1 |
| request_id | under load, common rate | 4.5 | 25.1 | 30.7 | 8.5 | 35.1 | 44.3 |
| count_common_substring | under load, common rate | 97.5 | 1,055.9 | 946.2 | 129.6 | 1,919.5 | 1,922.9 |
| substring_in_token_newest_100 | under load, half of own peak | 2.6 | 213.5 | 202.0 | 8.5 | 413.0 | 626.7 |
| rare_phrase | under load, half of own peak | 9.2 | 57.7 | 97.1 | 71.6 | 120.6 | 263.7 |
| rare_token | under load, half of own peak | 9.3 | 58.9 | 96.3 | 42.0 | 118.1 | 284.0 |
| request_id | under load, half of own peak | 6.0 | 38.4 | 50.7 | 28.8 | 65.9 | 114.7 |
| count_common_substring | under load, half of own peak | 127.0 | 2,260.4 | 2,363.7 | 296.7 | 4,575.4 | 4,725.7 |

## 3E trace lookup, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| spans_by_trace_id | cold | 10.9 | 82.0 | 162.8 | 11.4 | 88.3 | 173.5 |
| trace_endpoint | cold | 16.4 | 91.7 | 181.9 | 17.2 | 102.4 | 195.6 |
| spans_by_trace_id | hot | 3.0 | 26.2 | 27.5 | 3.6 | 32.5 | 35.8 |
| trace_endpoint | hot | 3.0 | 28.5 | 32.3 | 3.6 | 43.1 | 48.8 |
| spans_by_trace_id | under load, common rate | 1.9 | 36.1 | 30.8 | 4.2 | 68.9 | 54.7 |
| trace_endpoint | under load, common rate | 2.1 | 48.1 | 45.4 | 4.3 | 119.3 | 78.0 |
| spans_by_trace_id | under load, half of own peak | 2.1 | 44.7 | 56.8 | 6.5 | 131.8 | 131.7 |
| trace_endpoint | under load, half of own peak | 2.3 | 74.2 | 107.3 | 9.0 | 150.1 | 161.0 |

## 3F aggregation, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.2 | 44.7 | 108.6 | 3.5 | 49.4 | 119.7 |
| count_by_service_minute_all | cold | 55.5 | 193.4 | 143.4 | 65.7 | 196.9 | 157.1 |
| count_by_severity | cold | 3.1 | 130.1 | 118.3 | 3.2 | 132.5 | 140.4 |
| span_duration_by_service | cold | 118.1 | 168.6 | 239.0 | 122.4 | 175.2 | 241.7 |
| distinct_users_by_service | cold | 115.4 | 564.3 | 300.4 | 136.9 | 573.9 | 309.5 |
| error_count_by_service | cold | 2.9 | 112.0 | 120.3 | 3.0 | 116.3 | 123.4 |
| count_by_service_minute_1h | hot | 1.0 | 8.7 | 8.8 | 1.2 | 9.6 | 9.0 |
| count_by_service_minute_all | hot | 14.3 | 130.9 | 33.1 | 17.9 | 135.2 | 38.0 |
| count_by_severity | hot | 1.0 | 70.9 | 10.7 | 1.1 | 71.6 | 11.9 |
| span_duration_by_service | hot | 27.8 | 90.9 | 90.0 | 28.7 | 93.7 | 93.3 |
| distinct_users_by_service | hot | 20.9 | 441.0 | 157.6 | 25.6 | 493.6 | 162.4 |
| error_count_by_service | hot | 0.9 | 52.8 | 10.7 | 1.0 | 65.9 | 11.7 |
| count_by_service_minute_1h | under load, common rate | 0.7 | 12.2 | 12.3 | 1.3 | 24.5 | 15.7 |
| count_by_service_minute_all | under load, common rate | 15.8 | 252.6 | 53.7 | 21.2 | 477.5 | 77.5 |
| count_by_severity | under load, common rate | 1.1 | 136.9 | 15.5 | 2.1 | 196.2 | 23.3 |
| span_duration_by_service | under load, common rate | 30.2 | 177.4 | 171.2 | 35.5 | 338.7 | 341.3 |
| distinct_users_by_service | under load, common rate | 23.2 | 880.2 | 257.6 | 28.7 | 1,066.4 | 581.2 |
| error_count_by_service | under load, common rate | 1.0 | 102.2 | 15.8 | 2.1 | 202.3 | 21.1 |
| count_by_service_minute_1h | under load, half of own peak | 0.9 | 14.2 | 20.7 | 3.4 | 30.1 | 30.5 |
| count_by_service_minute_all | under load, half of own peak | 22.0 | 460.1 | 79.5 | 94.8 | 826.2 | 137.1 |
| count_by_severity | under load, half of own peak | 1.6 | 271.1 | 23.5 | 8.7 | 511.9 | 50.7 |
| span_duration_by_service | under load, half of own peak | 37.1 | 240.2 | 380.6 | 138.8 | 606.8 | 683.2 |
| distinct_users_by_service | under load, half of own peak | 30.1 | 1,727.1 | 774.4 | 105.2 | 2,699.4 | 1,718.9 |
| error_count_by_service | under load, half of own peak | 1.5 | 197.4 | 40.7 | 7.1 | 340.0 | 59.5 |

## Load, disk and memory

|  | Olly | ClickHouse stock | ClickHouse tuned |
|---|---|---|---|
| logs rows/s | 749,273 | 351,643 | 437,118 |
| spans rows/s | 1,063,032 | 340,896 | 829,064 |
| logs CPU us/row | 4.593 | 12.203 | 9.654 |
| spans CPU us/row | 3.061 | 12.393 | 5.711 |
| bytes per row | 32.84 | 98.98 | 78.84 |
| log bytes per row | 34.58 | 105.96 | 86.81 |
| span bytes per row | 31.08 | 92.01 | 70.87 |
| highest RSS MB, load_traces | 595 | 8,786 | 4,371 |
| highest RSS MB, load_logs | 761 | 7,530 | 5,948 |
| highest RSS MB, cold | 101 | 846 | 861 |
| highest RSS MB, hot | 227 | 920 | 1,047 |
| highest RSS MB, under load, common rate | 827 | 1,950 | 2,032 |
| highest RSS MB, under load, half of own peak | 940 | 2,781 | 3,042 |

ClickHouse loads by direct insert here. The collector path is in the comparison files.

## Gate 3

| item | state | target | stock: measured | stock: passed | stock: result | tuned: measured | tuned: passed | tuned: result |
|---|---|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.16x, lowest 2.13x | 4 of 4 | pass | 3.15x, lowest 1.28x | 4 of 4 | pass |
| 3B disk | after the load | at most 50% of ClickHouse | 33% | - | pass | 42% | - | pass |
| 3C recent triage | hot | 10x faster | 7.84x, lowest 4.67x | 1 of 5 | **FAIL** | 11x, lowest 9.54x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 20x, lowest 10x | 5 of 5 | pass | 16x, lowest 12x | 5 of 5 | pass |
| 3C recent triage | under load, half of own peak | 10x faster | 10x, lowest 5.49x | 3 of 5 | **FAIL** | 13x, lowest 9.85x | 4 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 12x, lowest 4.67x | 9 of 15 | **FAIL** | 13x, lowest 9.54x | 13 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 1.64x, lowest 0.89x | 1 of 5 | **FAIL** | 3.68x, lowest 2.36x | 2 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 9.11x, lowest 2.56x | 4 of 5 | **FAIL** | 9.83x, lowest 3.96x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 6.05x, lowest 1.68x | 2 of 5 | **FAIL** | 10x, lowest 3.68x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 4.48x, lowest 0.89x | 7 of 15 | **FAIL** | 7.20x, lowest 2.36x | 12 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 10x, lowest 8.99x | 2 of 2 | pass | 12x, lowest 9.90x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 21x, lowest 17x | 2 of 2 | pass | 15x, lowest 13x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 18x, lowest 17x | 2 of 2 | pass | 19x, lowest 18x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 16x, lowest 8.99x | 6 of 6 | pass | 15x, lowest 9.90x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 16x, lowest 3.27x | 6 of 6 | pass | 5.86x, lowest 2.12x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 33x, lowest 9.54x | 6 of 6 | pass | 9.98x, lowest 3.65x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 17x, lowest 4.37x | 6 of 6 | pass | 6.09x, lowest 1.45x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 21x, lowest 3.27x | 18 of 18 | pass | 7.09x, lowest 1.45x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 42% | - | pass | 41% | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 34% | - | pass | 31% | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.
