# Olly and ClickHouse, profile tuned: ccx23-100m-run3

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `olly-ccx23-100m-run3`, commit 56803a1, started 2026-12-31T23:05:22+0000.
- ClickHouse 26.12.13.5, profile `tuned`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `tuned-ccx23-100m-run3`, started 2026-12-31T23:09:50+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 725,116 | 121,323 | 5.98x | 4.673 | 33.502 | 14% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, tuned schema | 725,116 | 309,150 | 2.35x | 4.673 | 13.214 | 35% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,051,139 | 126,126 | 8.33x | 3.035 | 32.398 | 9% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, tuned schema | 1,051,139 | 530,616 | 1.98x | 3.035 | 8.528 | 36% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 4 s, ClickHouse 35 s. traces: Olly 3 s, ClickHouse 40 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,406 | 8,794 | 34.06 | 87.94 | 39% |
| logs and spans | 6,468 | 14,644 | 32.34 | 73.22 | 44% |
| spans | 3,061 | 5,850 | 30.61 | 58.5 | 52% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 32,748 MB. Without its secondary indexes ClickHouse uses 11,543 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.6 | 233.3 | 65x | pass |
| service_errors_newest_100 | cold | 12.7 | 223.8 | 18x | pass |
| service_30m_newest_100 | cold | 4.1 | 150.6 | 36x | pass |
| pod_newest_100 | cold | 6.4 | 228.8 | 36x | pass |
| rare_attribute_newest_100 | cold | 17.8 | 375.2 | 21x | pass |
| service_newest_100 | hot | 1.7 | 20.3 | 12x | pass |
| service_errors_newest_100 | hot | 6.0 | 26.6 | 4.42x | **FAIL** |
| service_30m_newest_100 | hot | 3.1 | 17.2 | 5.48x | **FAIL** |
| pod_newest_100 | hot | 2.9 | 20.2 | 6.92x | **FAIL** |
| rare_attribute_newest_100 | hot | 11.7 | 131.1 | 11x | pass |
| service_newest_100 | under load, common rate | 3.2 | 51.2 | 16x | pass |
| service_errors_newest_100 | under load, common rate | 14.0 | 59.0 | 4.21x | **FAIL** |
| service_30m_newest_100 | under load, common rate | 3.7 | 21.9 | 5.89x | **FAIL** |
| pod_newest_100 | under load, common rate | 10.3 | 139.8 | 14x | pass |
| rare_attribute_newest_100 | under load, common rate | 19.6 | 1,526.4 | 78x | pass |
| service_newest_100 | under load, half of own peak | 6.6 | 87.8 | 13x | pass |
| service_errors_newest_100 | under load, half of own peak | 16.0 | 96.1 | 6.01x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 6.9 | 43.1 | 6.22x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 11.9 | 146.4 | 12x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 62.5 | 2,756.1 | 44x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 10.4 | 283.5 | 27x | pass |
| rare_phrase | cold | 472.3 | 526.4 | 1.11x | **FAIL** |
| rare_token | cold | 327.8 | 542.4 | 1.65x | **FAIL** |
| request_id | cold | 294.8 | 239.4 | 0.81x | **FAIL** |
| count_common_substring | cold | 1,692.6 | 6,917.9 | 4.09x | pass |
| substring_in_token_newest_100 | hot | 2.6 | 65.9 | 25x | pass |
| rare_phrase | hot | 229.8 | 142.0 | 0.62x | **FAIL** |
| rare_token | hot | 64.7 | 154.3 | 2.39x | **FAIL** |
| request_id | hot | 50.1 | 31.9 | 0.64x | **FAIL** |
| count_common_substring | hot | 916.8 | 5,204.2 | 5.68x | pass |
| substring_in_token_newest_100 | under load, common rate | 4.0 | 93.5 | 23x | pass |
| rare_phrase | under load, common rate | 246.8 | 268.2 | 1.09x | **FAIL** |
| rare_token | under load, common rate | 104.6 | 349.1 | 3.34x | pass |
| request_id | under load, common rate | 69.2 | 70.8 | 1.02x | **FAIL** |
| count_common_substring | under load, common rate | 1,256.3 | 13,123.6 | 10x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 8.4 | 977.6 | 116x | pass |
| rare_phrase | under load, half of own peak | 497.5 | 994.1 | 2.00x | **FAIL** |
| rare_token | under load, half of own peak | 242.9 | 824.0 | 3.39x | pass |
| request_id | under load, half of own peak | 188.0 | 149.0 | 0.79x | **FAIL** |
| count_common_substring | under load, half of own peak | 1,948.7 | 32,684.4 | 17x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 31.7 | 183.2 | 5.78x | **FAIL** |
| trace_endpoint | cold | 29.0 | 239.2 | 8.25x | **FAIL** |
| spans_by_trace_id | hot | 4.1 | 17.5 | 4.25x | **FAIL** |
| trace_endpoint | hot | 4.4 | 24.3 | 5.52x | pass |
| spans_by_trace_id | under load, common rate | 9.4 | 44.7 | 4.74x | **FAIL** |
| trace_endpoint | under load, common rate | 10.8 | 99.5 | 9.24x | pass |
| spans_by_trace_id | under load, half of own peak | 15.3 | 51.3 | 3.35x | **FAIL** |
| trace_endpoint | under load, half of own peak | 26.2 | 113.6 | 4.34x | **FAIL** |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.8 | 205.3 | 115x | pass |
| count_by_service_minute_all | cold | 44.8 | 256.7 | 5.73x | pass |
| count_by_severity | cold | 7.1 | 212.8 | 30x | pass |
| span_duration_by_service | cold | 476.3 | 1,505.7 | 3.16x | pass |
| distinct_users_by_service | cold | 304.9 | 5,172.7 | 17x | pass |
| error_count_by_service | cold | 7.0 | 219.6 | 32x | pass |
| count_by_service_minute_1h | hot | 1.1 | 25.5 | 23x | pass |
| count_by_service_minute_all | hot | 23.6 | 55.3 | 2.35x | pass |
| count_by_severity | hot | 7.3 | 20.8 | 2.83x | pass |
| span_duration_by_service | hot | 247.1 | 1,008.7 | 4.08x | pass |
| distinct_users_by_service | hot | 112.6 | 4,473.0 | 40x | pass |
| error_count_by_service | hot | 7.1 | 17.4 | 2.43x | pass |
| count_by_service_minute_1h | under load, common rate | 1.5 | 128.3 | 85x | pass |
| count_by_service_minute_all | under load, common rate | 92.2 | 149.7 | 1.62x | pass |
| count_by_severity | under load, common rate | 28.9 | 57.5 | 1.99x | pass |
| span_duration_by_service | under load, common rate | 383.7 | 3,884.0 | 10x | pass |
| distinct_users_by_service | under load, common rate | 282.2 | 15,338.1 | 54x | pass |
| error_count_by_service | under load, common rate | 27.3 | 35.6 | 1.30x | pass |
| count_by_service_minute_1h | under load, half of own peak | 6.4 | 149.5 | 23x | pass |
| count_by_service_minute_all | under load, half of own peak | 158.3 | 159.4 | 1.01x | pass |
| count_by_severity | under load, half of own peak | 65.1 | 72.7 | 1.12x | pass |
| span_duration_by_service | under load, half of own peak | 611.1 | 5,986.6 | 9.80x | pass |
| distinct_users_by_service | under load, half of own peak | 445.5 | 25,891.6 | 58x | pass |
| error_count_by_service | under load, half of own peak | 75.2 | 57.9 | 0.77x | **FAIL** |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 726 | 4,315 | 629 | 3,659 | 17% |
| load_logs | 1,022 | 6,055 | 964 | 5,050 | 17% |
| cold | 794 | 871 | 260 | 802 | 91% |
| hot | 989 | 1,141 | 969 | 957 | 87% |
| under load, common rate | 1,436 | 2,015 | 1,365 | 1,542 | 71% |
| under load, half of own peak | 1,780 | 2,518 | 1,680 | 1,911 | 71% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 3.90x | 1.98x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 39% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 44% | - | - | pass |
| 3C recent triage | hot | 10x faster | 7.38x | 4.42x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 13x | 4.21x | 3 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 12x | 6.01x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 11x | 4.21x | 8 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 2.78x | 0.81x | 2 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 3.90x | 1.02x | 3 of 5 | **FAIL** |
| 3D full-text search | under load, half of own peak | 3x faster | 6.37x | 0.79x | 3 of 5 | **FAIL** |
| 3D full-text search | **all that count** | 3x faster | 4.10x | 0.79x | 8 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 4.84x | 4.25x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 6.62x | 4.74x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 3.81x | 3.35x | 0 of 2 | **FAIL** |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 4.96x | 3.35x | 2 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 6.24x | 2.35x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 7.62x | 1.30x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 4.75x | 0.77x | 5 of 6 | **FAIL** |
| 3F aggregation | **all that count** | at least 0.85x the speed | 6.09x | 0.77x | 17 of 18 | **FAIL** |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 71% | - | - | **FAIL** |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 71% | - | - | **FAIL** |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 32x | 18x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 2.66x | 0.62x | 2 of 5 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 6.91x | 5.78x | 0 of 2 | **FAIL** |
| 3F aggregation | cold | at least 0.85x the speed | 18x | 3.16x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 91% | - | - | **FAIL** |
| 3G memory | hot | at most 50% of the highest RSS | 87% | - | - | **FAIL** |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,000 | 68,050,000 | 582 | 100,000,000 | 168,050,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,986 | 77,601,742 | 664 | 100,000,000 | 177,601,742 | 100,000,000 |
| under load, half of own peak | Olly | 377,060 | 377,060 | 222,940,000 | 581 | 100,000,000 | 322,940,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 160,757 | 160,672 | 196,902,213 | 1,214 | 100,000,000 | 296,902,213 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 3.1 | 201.6 | 3.6 | 233.3 | 64x | - |
| service_errors_newest_100 | 10 | 10 | 5.0 | 200.6 | 12.7 | 223.8 | 40x | - |
| service_30m_newest_100 | 10 | 10 | 3.4 | 97.4 | 4.1 | 150.6 | 28x | - |
| pod_newest_100 | 10 | 10 | 5.1 | 196.7 | 6.4 | 228.8 | 38x | - |
| rare_attribute_newest_100 | 10 | 10 | 16.7 | 362.5 | 17.8 | 375.2 | 22x | - |
| substring_in_token_newest_100 | 10 | 10 | 9.5 | 252.1 | 10.4 | 283.5 | 27x | - |
| rare_phrase | 10 | 10 | 305.6 | 496.4 | 472.3 | 526.4 | 1.62x | - |
| rare_token | 10 | 10 | 319.6 | 519.3 | 327.8 | 542.4 | 1.62x | - |
| request_id | 10 | 10 | 276.1 | 218.0 | 294.8 | 239.4 | 0.79x | - |
| count_common_substring | 10 | 10 | 1,542.1 | 6,818.3 | 1,692.6 | 6,917.9 | 4.42x | - |
| spans_by_trace_id | 10 | 10 | 21.9 | 133.1 | 31.7 | 183.2 | 6.07x | - |
| trace_endpoint | 10 | 10 | 27.0 | 219.5 | 29.0 | 239.2 | 8.14x | - |
| count_by_service_minute_1h | 10 | 10 | 1.7 | 177.0 | 1.8 | 205.3 | 105x | - |
| count_by_service_minute_all | 10 | 10 | 40.0 | 223.8 | 44.8 | 256.7 | 5.59x | - |
| count_by_severity | 10 | 10 | 6.9 | 167.3 | 7.1 | 212.8 | 24x | - |
| span_duration_by_service | 10 | 10 | 461.6 | 1,439.5 | 476.3 | 1,505.7 | 3.12x | - |
| distinct_users_by_service | 10 | 10 | 298.8 | 5,142.3 | 304.9 | 5,172.7 | 17x | - |
| error_count_by_service | 10 | 10 | 6.8 | 194.6 | 7.0 | 219.6 | 29x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.1 | 16.6 | 1.7 | 20.3 | 15x | - |
| service_errors_newest_100 | 30 | 30 | 2.7 | 20.1 | 6.0 | 26.6 | 7.38x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 9.5 | 3.1 | 17.2 | 5.68x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 14.5 | 2.9 | 20.2 | 7.23x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.3 | 107.6 | 11.7 | 131.1 | 12x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.2 | 55.9 | 2.6 | 65.9 | 26x | - |
| rare_phrase | 30 | 30 | 63.2 | 131.5 | 229.8 | 142.0 | 2.08x | - |
| rare_token | 30 | 30 | 61.7 | 132.0 | 64.7 | 154.3 | 2.14x | - |
| request_id | 30 | 30 | 35.8 | 28.5 | 50.1 | 31.9 | 0.79x | - |
| count_common_substring | 30 | 30 | 784.5 | 5,052.7 | 916.8 | 5,204.2 | 6.44x | - |
| spans_by_trace_id | 30 | 30 | 3.5 | 15.9 | 4.1 | 17.5 | 4.60x | - |
| trace_endpoint | 30 | 30 | 3.7 | 21.1 | 4.4 | 24.3 | 5.63x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 19.5 | 1.1 | 25.5 | 20x | - |
| count_by_service_minute_all | 30 | 30 | 20.6 | 41.0 | 23.6 | 55.3 | 1.99x | - |
| count_by_severity | 30 | 30 | 6.3 | 16.6 | 7.3 | 20.8 | 2.62x | - |
| span_duration_by_service | 30 | 30 | 243.7 | 932.4 | 247.1 | 1,008.7 | 3.83x | - |
| distinct_users_by_service | 30 | 30 | 107.3 | 4,296.6 | 112.6 | 4,473.0 | 40x | - |
| error_count_by_service | 30 | 30 | 6.3 | 16.2 | 7.1 | 17.4 | 2.60x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.3 | 26.9 | 3.2 | 51.2 | 20x | - |
| service_errors_newest_100 | 30 | 30 | 2.2 | 32.5 | 14.0 | 59.0 | 15x | - |
| service_30m_newest_100 | 30 | 30 | 1.3 | 13.2 | 3.7 | 21.9 | 9.91x | - |
| pod_newest_100 | 30 | 30 | 2.2 | 20.3 | 10.3 | 139.8 | 9.07x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.5 | 143.4 | 19.6 | 1,526.4 | 12x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.5 | 65.5 | 4.0 | 93.5 | 27x | - |
| rare_phrase | 30 | 30 | 68.2 | 208.3 | 246.8 | 268.2 | 3.05x | - |
| rare_token | 30 | 30 | 68.1 | 223.7 | 104.6 | 349.1 | 3.28x | - |
| request_id | 30 | 30 | 38.0 | 37.3 | 69.2 | 70.8 | 0.98x | - |
| count_common_substring | 30 | 30 | 862.1 | 8,800.8 | 1,256.3 | 13,123.6 | 10x | - |
| spans_by_trace_id | 30 | 30 | 2.7 | 22.7 | 9.4 | 44.7 | 8.41x | - |
| trace_endpoint | 30 | 30 | 3.2 | 35.6 | 10.8 | 99.5 | 11x | - |
| count_by_service_minute_1h | 30 | 30 | 0.9 | 36.3 | 1.5 | 128.3 | 41x | - |
| count_by_service_minute_all | 30 | 30 | 25.0 | 67.5 | 92.2 | 149.7 | 2.70x | - |
| count_by_severity | 30 | 30 | 7.1 | 25.4 | 28.9 | 57.5 | 3.58x | - |
| span_duration_by_service | 30 | 30 | 269.1 | 1,800.6 | 383.7 | 3,884.0 | 6.69x | - |
| distinct_users_by_service | 30 | 30 | 118.0 | 8,633.8 | 282.2 | 15,338.1 | 73x | - |
| error_count_by_service | 30 | 30 | 7.7 | 20.1 | 27.3 | 35.6 | 2.62x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.6 | 39.7 | 6.6 | 87.8 | 25x | - |
| service_errors_newest_100 | 30 | 30 | 3.3 | 44.5 | 16.0 | 96.1 | 14x | - |
| service_30m_newest_100 | 30 | 30 | 1.5 | 14.8 | 6.9 | 43.1 | 9.75x | - |
| pod_newest_100 | 30 | 30 | 3.1 | 29.5 | 11.9 | 146.4 | 9.37x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.7 | 230.9 | 62.5 | 2,756.1 | 20x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.5 | 83.7 | 8.4 | 977.6 | 33x | - |
| rare_phrase | 30 | 30 | 107.9 | 259.4 | 497.5 | 994.1 | 2.40x | - |
| rare_token | 30 | 30 | 88.9 | 270.7 | 242.9 | 824.0 | 3.05x | - |
| request_id | 30 | 30 | 52.5 | 61.0 | 188.0 | 149.0 | 1.16x | - |
| count_common_substring | 30 | 30 | 1,509.4 | 15,445.3 | 1,948.7 | 32,684.4 | 10x | - |
| spans_by_trace_id | 30 | 30 | 5.0 | 30.5 | 15.3 | 51.3 | 6.14x | - |
| trace_endpoint | 30 | 30 | 8.6 | 74.6 | 26.2 | 113.6 | 8.69x | - |
| count_by_service_minute_1h | 30 | 30 | 1.4 | 63.8 | 6.4 | 149.5 | 46x | - |
| count_by_service_minute_all | 30 | 30 | 53.3 | 100.1 | 158.3 | 159.4 | 1.88x | - |
| count_by_severity | 30 | 30 | 14.5 | 30.0 | 65.1 | 72.7 | 2.07x | - |
| span_duration_by_service | 30 | 30 | 405.6 | 3,961.2 | 611.1 | 5,986.6 | 9.77x | - |
| distinct_users_by_service | 30 | 30 | 193.9 | 16,752.8 | 445.5 | 25,891.6 | 86x | - |
| error_count_by_service | 30 | 30 | 12.8 | 28.7 | 75.2 | 57.9 | 2.24x | - |
