# Olly and ClickHouse: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T22:29:23+0000.
- ClickHouse 26.12.13.5, profile `stock`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `stock-10m`, started 2026-12-31T22:47:27+0000.
- ClickHouse 26.12.13.5, profile `tuned`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `tuned-10m`, started 2026-12-31T22:33:57+0000.
- This test ran everything on one machine, one after the other.

## 3C recent triage, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| service_newest_100 | cold | 6.9 | 31.4 | 30.1 | 9.0 | 43.2 | 37.0 |
| service_errors_newest_100 | cold | 10.3 | 53.7 | 49.1 | 36.7 | 116.5 | 108.3 |
| service_30m_newest_100 | cold | 7.3 | 22.6 | 24.0 | 10.6 | 31.2 | 33.6 |
| pod_newest_100 | cold | 12.0 | 42.3 | 45.7 | 14.2 | 57.1 | 52.7 |
| rare_attribute_newest_100 | cold | 38.6 | 198.8 | 178.8 | 42.5 | 209.9 | 180.3 |
| service_newest_100 | hot | 1.0 | 11.3 | 10.1 | 1.7 | 29.0 | 19.0 |
| service_errors_newest_100 | hot | 2.1 | 19.6 | 21.4 | 7.5 | 51.3 | 48.5 |
| service_30m_newest_100 | hot | 1.7 | 10.3 | 10.0 | 3.3 | 16.8 | 23.5 |
| pod_newest_100 | hot | 2.0 | 18.1 | 17.1 | 3.3 | 30.3 | 23.5 |
| rare_attribute_newest_100 | hot | 9.5 | 127.8 | 101.0 | 10.6 | 162.7 | 115.3 |
| service_newest_100 | under load, common rate | 2.6 | 30.6 | 32.1 | 4.9 | 54.1 | 48.7 |
| service_errors_newest_100 | under load, common rate | 5.7 | 45.1 | 43.0 | 20.4 | 102.8 | 90.0 |
| service_30m_newest_100 | under load, common rate | 4.3 | 18.0 | 16.5 | 7.8 | 22.7 | 31.6 |
| pod_newest_100 | under load, common rate | 6.0 | 24.6 | 24.6 | 7.9 | 49.5 | 36.5 |
| rare_attribute_newest_100 | under load, common rate | 26.9 | 152.7 | 121.5 | 31.6 | 199.2 | 157.0 |
| service_newest_100 | under load, half of own peak | 2.6 | 17.1 | 18.3 | 9.4 | 25.4 | 45.5 |
| service_errors_newest_100 | under load, half of own peak | 10.2 | 32.2 | 68.6 | 50.3 | 125.6 | 148.6 |
| service_30m_newest_100 | under load, half of own peak | 2.2 | 17.7 | 17.6 | 5.9 | 31.2 | 26.7 |
| pod_newest_100 | under load, half of own peak | 4.8 | 27.9 | 31.0 | 16.4 | 136.9 | 251.0 |
| rare_attribute_newest_100 | under load, half of own peak | 19.9 | 184.8 | 171.8 | 90.4 | 345.0 | 1,082.2 |

## 3D full-text search, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 15.8 | 66.2 | 58.6 | 17.2 | 69.4 | 61.2 |
| rare_phrase | cold | 80.5 | 71.9 | 74.4 | 88.1 | 77.5 | 77.2 |
| rare_token | cold | 79.1 | 62.9 | 62.6 | 85.4 | 67.7 | 65.6 |
| request_id | cold | 75.1 | 37.7 | 32.0 | 79.5 | 38.7 | 38.3 |
| count_common_substring | cold | 261.8 | 694.5 | 708.1 | 285.8 | 722.4 | 725.2 |
| substring_in_token_newest_100 | hot | 2.0 | 28.4 | 24.0 | 2.2 | 44.8 | 35.6 |
| rare_phrase | hot | 5.7 | 25.1 | 23.4 | 19.1 | 26.4 | 24.6 |
| rare_token | hot | 6.1 | 21.4 | 18.5 | 6.8 | 24.8 | 19.6 |
| request_id | hot | 4.3 | 17.0 | 16.2 | 6.1 | 19.0 | 17.8 |
| count_common_substring | hot | 89.2 | 528.1 | 522.1 | 102.7 | 541.3 | 582.8 |
| substring_in_token_newest_100 | under load, common rate | 3.2 | 44.9 | 22.6 | 5.1 | 68.7 | 38.3 |
| rare_phrase | under load, common rate | 12.9 | 31.9 | 29.7 | 35.0 | 36.5 | 39.8 |
| rare_token | under load, common rate | 8.3 | 31.3 | 23.3 | 12.1 | 36.8 | 41.0 |
| request_id | under load, common rate | 4.7 | 19.9 | 19.5 | 6.4 | 22.6 | 41.0 |
| count_common_substring | under load, common rate | 97.3 | 1,003.1 | 936.6 | 111.0 | 1,107.7 | 1,081.2 |
| substring_in_token_newest_100 | under load, half of own peak | 3.4 | 51.2 | 129.1 | 9.6 | 266.9 | 433.5 |
| rare_phrase | under load, half of own peak | 24.4 | 43.2 | 45.4 | 140.6 | 90.9 | 116.4 |
| rare_token | under load, half of own peak | 10.2 | 40.7 | 39.7 | 58.1 | 76.0 | 85.9 |
| request_id | under load, half of own peak | 6.1 | 22.7 | 29.3 | 24.8 | 54.5 | 51.6 |
| count_common_substring | under load, half of own peak | 142.6 | 1,293.8 | 1,785.8 | 231.1 | 2,507.2 | 3,519.0 |

## 3E trace lookup, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.0 | 53.8 | 25.7 | 11.8 | 59.9 | 31.2 |
| trace_endpoint | cold | 15.2 | 54.6 | 34.6 | 17.3 | 67.1 | 36.7 |
| spans_by_trace_id | hot | 3.0 | 25.0 | 14.2 | 4.8 | 34.5 | 18.0 |
| trace_endpoint | hot | 3.0 | 28.0 | 18.0 | 4.1 | 35.7 | 22.3 |
| spans_by_trace_id | under load, common rate | 1.2 | 31.5 | 15.9 | 1.8 | 66.3 | 36.3 |
| trace_endpoint | under load, common rate | 1.3 | 45.3 | 23.7 | 2.4 | 61.1 | 37.9 |
| spans_by_trace_id | under load, half of own peak | 1.7 | 40.9 | 21.8 | 13.6 | 114.8 | 36.1 |
| trace_endpoint | under load, half of own peak | 2.7 | 57.1 | 30.1 | 9.5 | 127.0 | 70.7 |

## 3F aggregation, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.1 | 11.7 | 12.0 | 3.3 | 12.0 | 18.2 |
| count_by_service_minute_all | cold | 57.5 | 162.0 | 46.2 | 64.3 | 177.1 | 57.4 |
| count_by_severity | cold | 3.0 | 100.2 | 18.0 | 3.8 | 101.8 | 18.2 |
| span_duration_by_service | cold | 118.4 | 132.9 | 140.3 | 125.8 | 139.1 | 146.4 |
| distinct_users_by_service | cold | 123.4 | 535.8 | 527.3 | 131.9 | 548.5 | 534.9 |
| error_count_by_service | cold | 3.1 | 80.6 | 18.0 | 3.5 | 88.2 | 19.2 |
| count_by_service_minute_1h | hot | 1.0 | 8.7 | 8.1 | 1.2 | 10.0 | 8.7 |
| count_by_service_minute_all | hot | 14.2 | 132.3 | 32.9 | 16.5 | 149.1 | 38.3 |
| count_by_severity | hot | 1.0 | 71.4 | 10.6 | 1.1 | 84.6 | 11.1 |
| span_duration_by_service | hot | 27.9 | 91.0 | 94.4 | 29.0 | 95.1 | 97.5 |
| distinct_users_by_service | hot | 20.7 | 444.5 | 438.7 | 23.8 | 471.8 | 448.8 |
| error_count_by_service | hot | 0.9 | 53.3 | 10.6 | 1.0 | 66.0 | 11.3 |
| count_by_service_minute_1h | under load, common rate | 0.6 | 11.9 | 12.1 | 2.0 | 25.9 | 14.8 |
| count_by_service_minute_all | under load, common rate | 18.3 | 253.6 | 55.3 | 25.2 | 537.0 | 63.7 |
| count_by_severity | under load, common rate | 1.0 | 141.7 | 15.4 | 2.0 | 257.9 | 19.5 |
| span_duration_by_service | under load, common rate | 30.5 | 179.3 | 184.1 | 32.6 | 360.2 | 283.6 |
| distinct_users_by_service | under load, common rate | 23.6 | 907.1 | 683.3 | 26.1 | 1,385.9 | 837.1 |
| error_count_by_service | under load, common rate | 1.0 | 100.6 | 14.0 | 2.2 | 192.6 | 17.8 |
| count_by_service_minute_1h | under load, half of own peak | 0.9 | 13.0 | 13.4 | 7.0 | 26.1 | 21.9 |
| count_by_service_minute_all | under load, half of own peak | 26.7 | 324.2 | 58.6 | 86.3 | 664.4 | 121.2 |
| count_by_severity | under load, half of own peak | 2.0 | 257.7 | 19.2 | 10.2 | 381.2 | 46.1 |
| span_duration_by_service | under load, half of own peak | 38.3 | 302.7 | 351.1 | 112.2 | 503.3 | 513.6 |
| distinct_users_by_service | under load, half of own peak | 30.2 | 1,400.2 | 1,581.8 | 83.5 | 2,109.4 | 2,828.7 |
| error_count_by_service | under load, half of own peak | 1.3 | 109.0 | 18.7 | 9.4 | 199.5 | 56.1 |

## Load, disk and memory

|  | Olly | ClickHouse stock | ClickHouse tuned |
|---|---|---|---|
| logs rows/s | 747,802 | 335,736 | 427,302 |
| spans rows/s | 1,049,357 | 334,210 | 957,237 |
| logs CPU us/row | 4.591 | 12.523 | 10.035 |
| spans CPU us/row | 3.044 | 12.504 | 5.342 |
| bytes per row | 32.83 | 98.97 | 75.71 |
| log bytes per row | 34.58 | 105.94 | 92.81 |
| span bytes per row | 31.08 | 91.99 | 58.6 |
| highest RSS MB, load_traces | 567 | 8,939 | 4,142 |
| highest RSS MB, load_logs | 751 | 7,583 | 5,875 |
| highest RSS MB, cold | 103 | 807 | 779 |
| highest RSS MB, hot | 245 | 911 | 832 |
| highest RSS MB, under load, common rate | 588 | 1,934 | 1,487 |
| highest RSS MB, under load, half of own peak | 733 | 2,578 | 2,288 |

ClickHouse loads by direct insert here. The collector path is in the comparison files.

## Diagnostic, not a Gate 3 verdict

A verdict needs the tuned profile and at least 100M logs and 100M spans.

| item | state | target | stock: measured | stock: passed | stock: result | tuned: measured | tuned: passed | tuned: result |
|---|---|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.22x, lowest 2.23x | 4 of 4 | reached | 3.05x, lowest 1.10x | 3 of 4 | not reached |
| 3B disk | logs | at most 50% of ClickHouse | 33% | - | reached | 37% | - | reached |
| 3B disk | logs and spans | at most 50% of ClickHouse | 33% | - | reached | 43% | - | reached |
| 3C recent triage | hot | 10x faster | 9.61x, lowest 5.15x | 2 of 5 | not reached | 8.28x, lowest 6.50x | 2 of 5 | not reached |
| 3C recent triage | under load, common rate | 10x faster | 5.75x, lowest 2.89x | 1 of 5 | not reached | 5.26x, lowest 4.04x | 0 of 5 | not reached |
| 3C recent triage | under load, half of own peak | 10x faster | 4.09x, lowest 2.50x | 0 of 5 | not reached | 6.53x, lowest 2.95x | 2 of 5 | not reached |
| 3C recent triage | all that count | 10x faster | 6.09x, lowest 2.50x | 3 of 15 | not reached | 6.58x, lowest 2.95x | 4 of 15 | not reached |
| 3D full-text search | cold | 3x faster | 1.28x, lowest 0.49x | 1 of 5 | not reached | 1.24x, lowest 0.48x | 1 of 5 | not reached |
| 3D full-text search | under load, common rate | 3x faster | 4.32x, lowest 1.04x | 4 of 5 | not reached | 4.48x, lowest 1.14x | 4 of 5 | not reached |
| 3D full-text search | under load, half of own peak | 3x faster | 3.55x, lowest 0.65x | 2 of 5 | not reached | 4.46x, lowest 0.83x | 2 of 5 | not reached |
| 3D full-text search | all that count | 3x faster | 2.70x, lowest 0.49x | 7 of 15 | not reached | 2.91x, lowest 0.48x | 7 of 15 | not reached |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 7.91x, lowest 7.12x | 2 of 2 | reached | 4.52x, lowest 3.72x | 1 of 2 | not reached |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 31x, lowest 26x | 2 of 2 | reached | 18x, lowest 16x | 2 of 2 | reached |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 11x, lowest 8.44x | 2 of 2 | reached | 4.44x, lowest 2.66x | 1 of 2 | not reached |
| 3E trace lookup | all that count | 5x faster, and Olly below 20 ms | 14x, lowest 7.12x | 6 of 6 | reached | 7.13x, lowest 2.66x | 4 of 6 | not reached |
| 3F aggregation | hot | at least 0.85x the speed | 17x, lowest 3.28x | 6 of 6 | reached | 7.07x, lowest 2.33x | 6 of 6 | reached |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 35x, lowest 11x | 6 of 6 | reached | 8.63x, lowest 2.53x | 6 of 6 | reached |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 12x, lowest 3.71x | 6 of 6 | reached | 5.14x, lowest 1.40x | 6 of 6 | reached |
| 3F aggregation | all that count | at least 0.85x the speed | 19x, lowest 3.28x | 18 of 18 | reached | 6.79x, lowest 1.40x | 18 of 18 | reached |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 30% | - | reached | 40% | - | reached |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 28% | - | reached | 32% | - | reached |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.
