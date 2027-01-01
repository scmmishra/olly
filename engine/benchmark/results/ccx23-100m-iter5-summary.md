# Olly and ClickHouse: ccx23-100m-iter5

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-iter5, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1. Result `olly-ccx23-100m-iter5`, commit 16c6b91, started 2027-01-01T14:53:32+0000.
- ClickHouse 26.12.13.5, profile `stock`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `stock-ccx23-100m-run3`, started 2026-12-31T23:34:11+0000.
- ClickHouse 26.12.13.5, profile `tuned`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `tuned-ccx23-100m-run3`, started 2026-12-31T23:09:50+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.

## 3C recent triage, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| service_newest_100 | cold | 2.1 | 177.4 | 201.6 | 3.0 | 203.4 | 233.3 |
| service_errors_newest_100 | cold | 4.2 | 173.3 | 200.6 | 10.4 | 201.5 | 223.8 |
| service_30m_newest_100 | cold | 2.6 | 125.2 | 97.4 | 3.1 | 172.3 | 150.6 |
| pod_newest_100 | cold | 4.2 | 166.0 | 196.7 | 5.1 | 204.3 | 228.8 |
| rare_attribute_newest_100 | cold | 14.4 | 337.3 | 362.5 | 18.6 | 385.0 | 375.2 |
| service_newest_100 | hot | 0.9 | 18.3 | 16.6 | 1.3 | 23.2 | 20.3 |
| service_errors_newest_100 | hot | 1.9 | 20.5 | 20.1 | 4.7 | 28.0 | 26.6 |
| service_30m_newest_100 | hot | 1.8 | 10.5 | 9.5 | 2.9 | 14.7 | 17.2 |
| pod_newest_100 | hot | 1.6 | 15.9 | 14.5 | 2.4 | 20.7 | 20.2 |
| rare_attribute_newest_100 | hot | 7.2 | 134.8 | 107.6 | 8.5 | 165.5 | 131.1 |
| service_newest_100 | under load, common rate | 1.2 | 36.9 | 26.9 | 3.2 | 86.3 | 51.2 |
| service_errors_newest_100 | under load, common rate | 1.7 | 45.8 | 32.5 | 5.8 | 96.0 | 59.0 |
| service_30m_newest_100 | under load, common rate | 0.9 | 16.3 | 13.2 | 3.7 | 29.0 | 21.9 |
| pod_newest_100 | under load, common rate | 1.8 | 30.2 | 20.3 | 6.2 | 135.6 | 139.8 |
| rare_attribute_newest_100 | under load, common rate | 8.4 | 268.9 | 143.4 | 17.0 | 3,599.5 | 1,526.4 |
| service_newest_100 | under load, half of own peak | 1.4 | 40.8 | 39.7 | 6.2 | 90.7 | 87.8 |
| service_errors_newest_100 | under load, half of own peak | 2.3 | 48.9 | 44.5 | 14.1 | 97.1 | 96.1 |
| service_30m_newest_100 | under load, half of own peak | 1.3 | 16.5 | 14.8 | 4.2 | 32.9 | 43.1 |
| pod_newest_100 | under load, half of own peak | 2.1 | 31.8 | 29.5 | 8.7 | 224.2 | 146.4 |
| rare_attribute_newest_100 | under load, half of own peak | 9.4 | 257.9 | 230.9 | 28.1 | 3,220.4 | 2,756.1 |

## 3D full-text search, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 3.6 | 263.8 | 252.1 | 3.9 | 286.7 | 283.5 |
| rare_phrase | cold | 59.6 | 487.5 | 496.4 | 69.3 | 520.2 | 526.4 |
| rare_token | cold | 45.7 | 509.9 | 519.3 | 57.9 | 543.3 | 542.4 |
| request_id | cold | 3.8 | 167.8 | 218.0 | 4.5 | 190.8 | 239.4 |
| count_common_substring | cold | 1,160.5 | 6,648.2 | 6,818.3 | 1,357.9 | 6,709.5 | 6,917.9 |
| substring_in_token_newest_100 | hot | 1.5 | 85.6 | 55.9 | 1.7 | 96.6 | 65.9 |
| rare_phrase | hot | 30.4 | 171.4 | 131.5 | 37.7 | 194.2 | 142.0 |
| rare_token | hot | 21.5 | 184.9 | 132.0 | 25.1 | 201.7 | 154.3 |
| request_id | hot | 3.1 | 29.3 | 28.5 | 3.6 | 34.8 | 31.9 |
| count_common_substring | hot | 659.2 | 5,083.8 | 5,052.7 | 825.6 | 5,245.2 | 5,204.2 |
| substring_in_token_newest_100 | under load, common rate | 1.6 | 109.0 | 65.5 | 3.1 | 1,092.3 | 93.5 |
| rare_phrase | under load, common rate | 31.1 | 317.4 | 208.3 | 65.2 | 887.8 | 268.2 |
| rare_token | under load, common rate | 24.0 | 340.9 | 223.7 | 47.3 | 802.9 | 349.1 |
| request_id | under load, common rate | 1.3 | 51.4 | 37.3 | 2.5 | 115.7 | 70.8 |
| count_common_substring | under load, common rate | 723.2 | 12,753.6 | 8,800.8 | 983.0 | 23,740.5 | 13,123.6 |
| substring_in_token_newest_100 | under load, half of own peak | 1.8 | 116.7 | 83.7 | 6.2 | 1,697.2 | 977.6 |
| rare_phrase | under load, half of own peak | 44.7 | 361.3 | 259.4 | 89.1 | 993.1 | 994.1 |
| rare_token | under load, half of own peak | 31.3 | 472.0 | 270.7 | 66.5 | 1,133.8 | 824.0 |
| request_id | under load, half of own peak | 1.6 | 62.2 | 61.0 | 3.9 | 141.3 | 149.0 |
| count_common_substring | under load, half of own peak | 1,102.1 | 16,059.4 | 15,445.3 | 1,565.6 | 29,675.6 | 32,684.4 |

## 3E trace lookup, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| spans_by_trace_id | cold | 3.7 | 199.9 | 133.1 | 3.9 | 223.4 | 183.2 |
| trace_endpoint | cold | 4.1 | 217.3 | 219.5 | 7.6 | 233.0 | 239.2 |
| spans_by_trace_id | hot | 3.2 | 31.8 | 15.9 | 4.4 | 35.7 | 17.5 |
| trace_endpoint | hot | 3.1 | 38.5 | 21.1 | 3.5 | 49.1 | 24.3 |
| spans_by_trace_id | under load, common rate | 1.3 | 81.6 | 22.7 | 2.1 | 180.5 | 44.7 |
| trace_endpoint | under load, common rate | 1.4 | 98.3 | 35.6 | 2.7 | 200.0 | 99.5 |
| spans_by_trace_id | under load, half of own peak | 2.0 | 94.1 | 30.5 | 5.8 | 215.5 | 51.3 |
| trace_endpoint | under load, half of own peak | 2.1 | 117.0 | 74.6 | 6.3 | 301.6 | 113.6 |

## 3F aggregation, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.2 | 179.3 | 177.0 | 1.3 | 204.2 | 205.3 |
| count_by_service_minute_all | cold | 18.1 | 1,383.9 | 223.8 | 22.4 | 1,406.3 | 256.7 |
| count_by_severity | cold | 1.0 | 955.3 | 167.3 | 4.8 | 1,011.0 | 212.8 |
| span_duration_by_service | cold | 449.6 | 1,236.4 | 1,439.5 | 470.2 | 1,301.3 | 1,505.7 |
| distinct_users_by_service | cold | 290.2 | 4,997.4 | 5,142.3 | 302.6 | 5,038.1 | 5,172.7 |
| error_count_by_service | cold | 1.0 | 727.6 | 194.6 | 1.0 | 757.3 | 219.6 |
| count_by_service_minute_1h | hot | 0.7 | 22.2 | 19.5 | 0.9 | 23.2 | 25.5 |
| count_by_service_minute_all | hot | 4.2 | 1,092.8 | 41.0 | 4.7 | 1,142.9 | 55.3 |
| count_by_severity | hot | 0.4 | 654.1 | 16.6 | 0.5 | 685.4 | 20.8 |
| span_duration_by_service | hot | 249.1 | 821.9 | 932.4 | 252.7 | 859.7 | 1,008.7 |
| distinct_users_by_service | hot | 107.9 | 4,120.5 | 4,296.6 | 112.5 | 4,306.1 | 4,473.0 |
| error_count_by_service | hot | 0.4 | 427.4 | 16.2 | 0.5 | 543.1 | 17.4 |
| count_by_service_minute_1h | under load, common rate | 0.5 | 51.1 | 36.3 | 0.7 | 165.6 | 128.3 |
| count_by_service_minute_all | under load, common rate | 5.2 | 2,716.9 | 67.5 | 9.4 | 5,838.8 | 149.7 |
| count_by_severity | under load, common rate | 0.4 | 2,003.9 | 25.4 | 0.7 | 3,822.9 | 57.5 |
| span_duration_by_service | under load, common rate | 270.7 | 1,837.6 | 1,800.6 | 379.6 | 4,461.0 | 3,884.0 |
| distinct_users_by_service | under load, common rate | 119.3 | 10,842.2 | 8,633.8 | 161.7 | 19,308.6 | 15,338.1 |
| error_count_by_service | under load, common rate | 0.4 | 1,104.7 | 20.1 | 0.6 | 2,746.8 | 35.6 |
| count_by_service_minute_1h | under load, half of own peak | 0.8 | 66.0 | 63.8 | 3.3 | 174.0 | 149.5 |
| count_by_service_minute_all | under load, half of own peak | 10.1 | 2,851.0 | 100.1 | 27.7 | 6,492.4 | 159.4 |
| count_by_severity | under load, half of own peak | 0.7 | 2,065.5 | 30.0 | 4.7 | 4,593.8 | 72.7 |
| span_duration_by_service | under load, half of own peak | 496.4 | 2,073.6 | 3,961.2 | 588.1 | 6,311.4 | 5,986.6 |
| distinct_users_by_service | under load, half of own peak | 237.5 | 12,429.8 | 16,752.8 | 317.4 | 31,498.2 | 25,891.6 |
| error_count_by_service | under load, half of own peak | 0.6 | 1,368.7 | 28.7 | 4.0 | 3,251.3 | 57.9 |

## Load, disk and memory

|  | Olly | ClickHouse stock | ClickHouse tuned |
|---|---|---|---|
| logs rows/s | 701,707 | 233,096 | 309,150 |
| spans rows/s | 1,101,376 | 238,472 | 530,616 |
| logs CPU us/row | 4.961 | 17.297 | 13.214 |
| spans CPU us/row | 2.836 | 16.795 | 8.528 |
| bytes per row | 32.35 | 96.52 | 73.22 |
| log bytes per row | 35.51 | 100.71 | 87.94 |
| span bytes per row | 29.18 | 92.34 | 58.5 |
| highest RSS MB, load_traces | 647 | 8,807 | 4,315 |
| highest RSS MB, load_logs | 1,019 | 7,640 | 6,055 |
| highest RSS MB, cold | 309 | 900 | 871 |
| highest RSS MB, hot | 413 | 1,135 | 1,141 |
| highest RSS MB, under load, common rate | 886 | 2,697 | 2,015 |
| highest RSS MB, under load, half of own peak | 1,217 | 3,080 | 2,518 |

ClickHouse loads by direct insert here. The collector path is in the comparison files.

## Gate 3

| item | state | target | stock: measured | stock: passed | stock: result | tuned: measured | tuned: passed | tuned: result |
|---|---|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 5.15x, lowest 3.01x | 4 of 4 | pass | 3.93x, lowest 2.08x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 35% | - | pass | 40% | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 34% | - | pass | 44% | - | pass |
| 3C recent triage | hot | 10x faster | 9.68x, lowest 4.98x | 2 of 5 | **FAIL** | 9.15x, lowest 5.63x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 28x, lowest 7.76x | 4 of 5 | **FAIL** | 18x, lowest 5.85x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 19x, lowest 6.88x | 3 of 5 | **FAIL** | 18x, lowest 6.81x | 4 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 17x, lowest 4.98x | 9 of 15 | **FAIL** | 14x, lowest 5.63x | 10 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 16x, lowest 4.94x | 5 of 5 | pass | 17x, lowest 5.09x | 5 of 5 | pass |
| 3D full-text search | under load, common rate | 3x faster | 39x, lowest 14x | 5 of 5 | pass | 13x, lowest 4.11x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 32x, lowest 11x | 5 of 5 | pass | 28x, lowest 11x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 27x, lowest 4.94x | 15 of 15 | pass | 18x, lowest 4.11x | 15 of 15 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 11x, lowest 8.15x | 2 of 2 | pass | 5.23x, lowest 3.99x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 79x, lowest 73x | 2 of 2 | pass | 28x, lowest 21x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 42x, lowest 37x | 2 of 2 | pass | 13x, lowest 8.89x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 33x, lowest 8.15x | 6 of 6 | pass | 12x, lowest 3.99x | 5 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 104x, lowest 3.40x | 6 of 6 | pass | 21x, lowest 3.99x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 420x, lowest 12x | 6 of 6 | pass | 49x, lowest 10x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 147x, lowest 11x | 6 of 6 | pass | 19x, lowest 5.75x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 186x, lowest 3.40x | 18 of 18 | pass | 27x, lowest 3.99x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 33% | - | pass | 44% | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 40% | - | pass | 48% | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.
