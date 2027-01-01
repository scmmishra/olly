# Olly and ClickHouse: ccx23-100m-run3

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `olly-ccx23-100m-run3`, commit 56803a1, started 2026-12-31T23:05:22+0000.
- ClickHouse 26.12.13.5, profile `stock`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `stock-ccx23-100m-run3`, started 2026-12-31T23:34:11+0000.
- ClickHouse 26.12.13.5, profile `tuned`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `tuned-ccx23-100m-run3`, started 2026-12-31T23:09:50+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.

## 3C recent triage, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| service_newest_100 | cold | 3.1 | 177.4 | 201.6 | 3.6 | 203.4 | 233.3 |
| service_errors_newest_100 | cold | 5.0 | 173.3 | 200.6 | 12.7 | 201.5 | 223.8 |
| service_30m_newest_100 | cold | 3.4 | 125.2 | 97.4 | 4.1 | 172.3 | 150.6 |
| pod_newest_100 | cold | 5.1 | 166.0 | 196.7 | 6.4 | 204.3 | 228.8 |
| rare_attribute_newest_100 | cold | 16.7 | 337.3 | 362.5 | 17.8 | 385.0 | 375.2 |
| service_newest_100 | hot | 1.1 | 18.3 | 16.6 | 1.7 | 23.2 | 20.3 |
| service_errors_newest_100 | hot | 2.7 | 20.5 | 20.1 | 6.0 | 28.0 | 26.6 |
| service_30m_newest_100 | hot | 1.7 | 10.5 | 9.5 | 3.1 | 14.7 | 17.2 |
| pod_newest_100 | hot | 2.0 | 15.9 | 14.5 | 2.9 | 20.7 | 20.2 |
| rare_attribute_newest_100 | hot | 9.3 | 134.8 | 107.6 | 11.7 | 165.5 | 131.1 |
| service_newest_100 | under load, common rate | 1.3 | 36.9 | 26.9 | 3.2 | 86.3 | 51.2 |
| service_errors_newest_100 | under load, common rate | 2.2 | 45.8 | 32.5 | 14.0 | 96.0 | 59.0 |
| service_30m_newest_100 | under load, common rate | 1.3 | 16.3 | 13.2 | 3.7 | 29.0 | 21.9 |
| pod_newest_100 | under load, common rate | 2.2 | 30.2 | 20.3 | 10.3 | 135.6 | 139.8 |
| rare_attribute_newest_100 | under load, common rate | 11.5 | 268.9 | 143.4 | 19.6 | 3,599.5 | 1,526.4 |
| service_newest_100 | under load, half of own peak | 1.6 | 40.8 | 39.7 | 6.6 | 90.7 | 87.8 |
| service_errors_newest_100 | under load, half of own peak | 3.3 | 48.9 | 44.5 | 16.0 | 97.1 | 96.1 |
| service_30m_newest_100 | under load, half of own peak | 1.5 | 16.5 | 14.8 | 6.9 | 32.9 | 43.1 |
| pod_newest_100 | under load, half of own peak | 3.1 | 31.8 | 29.5 | 11.9 | 224.2 | 146.4 |
| rare_attribute_newest_100 | under load, half of own peak | 11.7 | 257.9 | 230.9 | 62.5 | 3,220.4 | 2,756.1 |

## 3D full-text search, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 9.5 | 263.8 | 252.1 | 10.4 | 286.7 | 283.5 |
| rare_phrase | cold | 305.6 | 487.5 | 496.4 | 472.3 | 520.2 | 526.4 |
| rare_token | cold | 319.6 | 509.9 | 519.3 | 327.8 | 543.3 | 542.4 |
| request_id | cold | 276.1 | 167.8 | 218.0 | 294.8 | 190.8 | 239.4 |
| count_common_substring | cold | 1,542.1 | 6,648.2 | 6,818.3 | 1,692.6 | 6,709.5 | 6,917.9 |
| substring_in_token_newest_100 | hot | 2.2 | 85.6 | 55.9 | 2.6 | 96.6 | 65.9 |
| rare_phrase | hot | 63.2 | 171.4 | 131.5 | 229.8 | 194.2 | 142.0 |
| rare_token | hot | 61.7 | 184.9 | 132.0 | 64.7 | 201.7 | 154.3 |
| request_id | hot | 35.8 | 29.3 | 28.5 | 50.1 | 34.8 | 31.9 |
| count_common_substring | hot | 784.5 | 5,083.8 | 5,052.7 | 916.8 | 5,245.2 | 5,204.2 |
| substring_in_token_newest_100 | under load, common rate | 2.5 | 109.0 | 65.5 | 4.0 | 1,092.3 | 93.5 |
| rare_phrase | under load, common rate | 68.2 | 317.4 | 208.3 | 246.8 | 887.8 | 268.2 |
| rare_token | under load, common rate | 68.1 | 340.9 | 223.7 | 104.6 | 802.9 | 349.1 |
| request_id | under load, common rate | 38.0 | 51.4 | 37.3 | 69.2 | 115.7 | 70.8 |
| count_common_substring | under load, common rate | 862.1 | 12,753.6 | 8,800.8 | 1,256.3 | 23,740.5 | 13,123.6 |
| substring_in_token_newest_100 | under load, half of own peak | 2.5 | 116.7 | 83.7 | 8.4 | 1,697.2 | 977.6 |
| rare_phrase | under load, half of own peak | 107.9 | 361.3 | 259.4 | 497.5 | 993.1 | 994.1 |
| rare_token | under load, half of own peak | 88.9 | 472.0 | 270.7 | 242.9 | 1,133.8 | 824.0 |
| request_id | under load, half of own peak | 52.5 | 62.2 | 61.0 | 188.0 | 141.3 | 149.0 |
| count_common_substring | under load, half of own peak | 1,509.4 | 16,059.4 | 15,445.3 | 1,948.7 | 29,675.6 | 32,684.4 |

## 3E trace lookup, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| spans_by_trace_id | cold | 21.9 | 199.9 | 133.1 | 31.7 | 223.4 | 183.2 |
| trace_endpoint | cold | 27.0 | 217.3 | 219.5 | 29.0 | 233.0 | 239.2 |
| spans_by_trace_id | hot | 3.5 | 31.8 | 15.9 | 4.1 | 35.7 | 17.5 |
| trace_endpoint | hot | 3.7 | 38.5 | 21.1 | 4.4 | 49.1 | 24.3 |
| spans_by_trace_id | under load, common rate | 2.7 | 81.6 | 22.7 | 9.4 | 180.5 | 44.7 |
| trace_endpoint | under load, common rate | 3.2 | 98.3 | 35.6 | 10.8 | 200.0 | 99.5 |
| spans_by_trace_id | under load, half of own peak | 5.0 | 94.1 | 30.5 | 15.3 | 215.5 | 51.3 |
| trace_endpoint | under load, half of own peak | 8.6 | 117.0 | 74.6 | 26.2 | 301.6 | 113.6 |

## 3F aggregation, ms

| query | state | Olly p50 | stock p50 | tuned p50 | Olly p95 | stock p95 | tuned p95 |
|---|---|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.7 | 179.3 | 177.0 | 1.8 | 204.2 | 205.3 |
| count_by_service_minute_all | cold | 40.0 | 1,383.9 | 223.8 | 44.8 | 1,406.3 | 256.7 |
| count_by_severity | cold | 6.9 | 955.3 | 167.3 | 7.1 | 1,011.0 | 212.8 |
| span_duration_by_service | cold | 461.6 | 1,236.4 | 1,439.5 | 476.3 | 1,301.3 | 1,505.7 |
| distinct_users_by_service | cold | 298.8 | 4,997.4 | 5,142.3 | 304.9 | 5,038.1 | 5,172.7 |
| error_count_by_service | cold | 6.8 | 727.6 | 194.6 | 7.0 | 757.3 | 219.6 |
| count_by_service_minute_1h | hot | 1.0 | 22.2 | 19.5 | 1.1 | 23.2 | 25.5 |
| count_by_service_minute_all | hot | 20.6 | 1,092.8 | 41.0 | 23.6 | 1,142.9 | 55.3 |
| count_by_severity | hot | 6.3 | 654.1 | 16.6 | 7.3 | 685.4 | 20.8 |
| span_duration_by_service | hot | 243.7 | 821.9 | 932.4 | 247.1 | 859.7 | 1,008.7 |
| distinct_users_by_service | hot | 107.3 | 4,120.5 | 4,296.6 | 112.6 | 4,306.1 | 4,473.0 |
| error_count_by_service | hot | 6.3 | 427.4 | 16.2 | 7.1 | 543.1 | 17.4 |
| count_by_service_minute_1h | under load, common rate | 0.9 | 51.1 | 36.3 | 1.5 | 165.6 | 128.3 |
| count_by_service_minute_all | under load, common rate | 25.0 | 2,716.9 | 67.5 | 92.2 | 5,838.8 | 149.7 |
| count_by_severity | under load, common rate | 7.1 | 2,003.9 | 25.4 | 28.9 | 3,822.9 | 57.5 |
| span_duration_by_service | under load, common rate | 269.1 | 1,837.6 | 1,800.6 | 383.7 | 4,461.0 | 3,884.0 |
| distinct_users_by_service | under load, common rate | 118.0 | 10,842.2 | 8,633.8 | 282.2 | 19,308.6 | 15,338.1 |
| error_count_by_service | under load, common rate | 7.7 | 1,104.7 | 20.1 | 27.3 | 2,746.8 | 35.6 |
| count_by_service_minute_1h | under load, half of own peak | 1.4 | 66.0 | 63.8 | 6.4 | 174.0 | 149.5 |
| count_by_service_minute_all | under load, half of own peak | 53.3 | 2,851.0 | 100.1 | 158.3 | 6,492.4 | 159.4 |
| count_by_severity | under load, half of own peak | 14.5 | 2,065.5 | 30.0 | 65.1 | 4,593.8 | 72.7 |
| span_duration_by_service | under load, half of own peak | 405.6 | 2,073.6 | 3,961.2 | 611.1 | 6,311.4 | 5,986.6 |
| distinct_users_by_service | under load, half of own peak | 193.9 | 12,429.8 | 16,752.8 | 445.5 | 31,498.2 | 25,891.6 |
| error_count_by_service | under load, half of own peak | 12.8 | 1,368.7 | 28.7 | 75.2 | 3,251.3 | 57.9 |

## Load, disk and memory

|  | Olly | ClickHouse stock | ClickHouse tuned |
|---|---|---|---|
| logs rows/s | 725,116 | 233,096 | 309,150 |
| spans rows/s | 1,051,139 | 238,472 | 530,616 |
| logs CPU us/row | 4.673 | 17.297 | 13.214 |
| spans CPU us/row | 3.035 | 16.795 | 8.528 |
| bytes per row | 32.34 | 96.52 | 73.22 |
| log bytes per row | 34.06 | 100.71 | 87.94 |
| span bytes per row | 30.61 | 92.34 | 58.5 |
| highest RSS MB, load_traces | 726 | 8,807 | 4,315 |
| highest RSS MB, load_logs | 1,022 | 7,640 | 6,055 |
| highest RSS MB, cold | 794 | 900 | 871 |
| highest RSS MB, hot | 989 | 1,135 | 1,141 |
| highest RSS MB, under load, common rate | 1,436 | 2,697 | 2,015 |
| highest RSS MB, under load, half of own peak | 1,780 | 3,080 | 2,518 |

ClickHouse loads by direct insert here. The collector path is in the comparison files.

## Gate 3

| item | state | target | stock: measured | stock: passed | stock: result | tuned: measured | tuned: passed | tuned: result |
|---|---|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 5.11x, lowest 3.11x | 4 of 4 | pass | 3.90x, lowest 1.98x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 34% | - | pass | 39% | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 34% | - | pass | 44% | - | pass |
| 3C recent triage | hot | 10x faster | 7.81x, lowest 4.66x | 2 of 5 | **FAIL** | 7.38x, lowest 4.42x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 20x, lowest 6.84x | 3 of 5 | **FAIL** | 13x, lowest 4.21x | 3 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 13x, lowest 4.75x | 3 of 5 | **FAIL** | 12x, lowest 6.01x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 13x, lowest 4.66x | 8 of 15 | **FAIL** | 11x, lowest 4.21x | 8 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 2.64x, lowest 0.65x | 2 of 5 | **FAIL** | 2.78x, lowest 0.81x | 2 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 12x, lowest 1.67x | 4 of 5 | **FAIL** | 3.90x, lowest 1.02x | 3 of 5 | **FAIL** |
| 3D full-text search | under load, half of own peak | 3x faster | 7.36x, lowest 0.75x | 3 of 5 | **FAIL** | 6.37x, lowest 0.79x | 3 of 5 | **FAIL** |
| 3D full-text search | **all that count** | 3x faster | 6.14x, lowest 0.65x | 9 of 15 | **FAIL** | 4.10x, lowest 0.79x | 8 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 9.84x, lowest 8.68x | 2 of 2 | pass | 4.84x, lowest 4.25x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 19x, lowest 19x | 2 of 2 | pass | 6.62x, lowest 4.74x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 13x, lowest 12x | 1 of 2 | **FAIL** | 3.81x, lowest 3.35x | 0 of 2 | **FAIL** |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 13x, lowest 8.68x | 5 of 6 | **FAIL** | 4.96x, lowest 3.35x | 2 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 31x, lowest 3.48x | 6 of 6 | pass | 6.24x, lowest 2.35x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 65x, lowest 12x | 6 of 6 | pass | 7.62x, lowest 1.30x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 37x, lowest 10x | 6 of 6 | pass | 4.75x, lowest 0.77x | 5 of 6 | **FAIL** |
| 3F aggregation | **all that count** | at least 0.85x the speed | 42x, lowest 3.48x | 18 of 18 | pass | 6.09x, lowest 0.77x | 17 of 18 | **FAIL** |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 53% | - | **FAIL** | 71% | - | **FAIL** |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 58% | - | **FAIL** | 71% | - | **FAIL** |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.
