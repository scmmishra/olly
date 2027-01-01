# Olly and ClickHouse, profile tuned: ccx23-100m-iter5

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-iter5, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1. Result `olly-ccx23-100m-iter5`, commit 16c6b91, started 2027-01-01T14:53:32+0000.
- ClickHouse 26.12.13.5, profile `tuned`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `tuned-ccx23-100m-run3`, started 2026-12-31T23:09:50+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 701,707 | 121,323 | 5.78x | 4.961 | 33.502 | 15% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, tuned schema | 701,707 | 309,150 | 2.27x | 4.961 | 13.214 | 38% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,101,376 | 126,126 | 8.73x | 2.836 | 32.398 | 9% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, tuned schema | 1,101,376 | 530,616 | 2.08x | 2.836 | 8.528 | 33% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 12 s, ClickHouse 35 s. traces: Olly 3 s, ClickHouse 40 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,551 | 8,794 | 35.51 | 87.94 | 40% |
| logs and spans | 6,470 | 14,644 | 32.35 | 73.22 | 44% |
| spans | 2,918 | 5,850 | 29.18 | 58.5 | 50% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 32,748 MB. Without its secondary indexes ClickHouse uses 11,543 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.0 | 233.3 | 77x | pass |
| service_errors_newest_100 | cold | 10.4 | 223.8 | 21x | pass |
| service_30m_newest_100 | cold | 3.1 | 150.6 | 49x | pass |
| pod_newest_100 | cold | 5.1 | 228.8 | 44x | pass |
| rare_attribute_newest_100 | cold | 18.6 | 375.2 | 20x | pass |
| service_newest_100 | hot | 1.3 | 20.3 | 15x | pass |
| service_errors_newest_100 | hot | 4.7 | 26.6 | 5.63x | **FAIL** |
| service_30m_newest_100 | hot | 2.9 | 17.2 | 5.84x | **FAIL** |
| pod_newest_100 | hot | 2.4 | 20.2 | 8.30x | **FAIL** |
| rare_attribute_newest_100 | hot | 8.5 | 131.1 | 15x | pass |
| service_newest_100 | under load, common rate | 3.2 | 51.2 | 16x | pass |
| service_errors_newest_100 | under load, common rate | 5.8 | 59.0 | 10x | pass |
| service_30m_newest_100 | under load, common rate | 3.7 | 21.9 | 5.85x | **FAIL** |
| pod_newest_100 | under load, common rate | 6.2 | 139.8 | 22x | pass |
| rare_attribute_newest_100 | under load, common rate | 17.0 | 1,526.4 | 90x | pass |
| service_newest_100 | under load, half of own peak | 6.2 | 87.8 | 14x | pass |
| service_errors_newest_100 | under load, half of own peak | 14.1 | 96.1 | 6.81x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 4.2 | 43.1 | 10x | pass |
| pod_newest_100 | under load, half of own peak | 8.7 | 146.4 | 17x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 28.1 | 2,756.1 | 98x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 3.9 | 283.5 | 73x | pass |
| rare_phrase | cold | 69.3 | 526.4 | 7.60x | pass |
| rare_token | cold | 57.9 | 542.4 | 9.37x | pass |
| request_id | cold | 4.5 | 239.4 | 54x | pass |
| count_common_substring | cold | 1,357.9 | 6,917.9 | 5.09x | pass |
| substring_in_token_newest_100 | hot | 1.7 | 65.9 | 40x | pass |
| rare_phrase | hot | 37.7 | 142.0 | 3.77x | pass |
| rare_token | hot | 25.1 | 154.3 | 6.15x | pass |
| request_id | hot | 3.6 | 31.9 | 8.92x | pass |
| count_common_substring | hot | 825.6 | 5,204.2 | 6.30x | pass |
| substring_in_token_newest_100 | under load, common rate | 3.1 | 93.5 | 31x | pass |
| rare_phrase | under load, common rate | 65.2 | 268.2 | 4.11x | pass |
| rare_token | under load, common rate | 47.3 | 349.1 | 7.38x | pass |
| request_id | under load, common rate | 2.5 | 70.8 | 28x | pass |
| count_common_substring | under load, common rate | 983.0 | 13,123.6 | 13x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 6.2 | 977.6 | 157x | pass |
| rare_phrase | under load, half of own peak | 89.1 | 994.1 | 11x | pass |
| rare_token | under load, half of own peak | 66.5 | 824.0 | 12x | pass |
| request_id | under load, half of own peak | 3.9 | 149.0 | 39x | pass |
| count_common_substring | under load, half of own peak | 1,565.6 | 32,684.4 | 21x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 3.9 | 183.2 | 47x | pass |
| trace_endpoint | cold | 7.6 | 239.2 | 31x | pass |
| spans_by_trace_id | hot | 4.4 | 17.5 | 3.99x | **FAIL** |
| trace_endpoint | hot | 3.5 | 24.3 | 6.86x | pass |
| spans_by_trace_id | under load, common rate | 2.1 | 44.7 | 21x | pass |
| trace_endpoint | under load, common rate | 2.7 | 99.5 | 37x | pass |
| spans_by_trace_id | under load, half of own peak | 5.8 | 51.3 | 8.89x | pass |
| trace_endpoint | under load, half of own peak | 6.3 | 113.6 | 18x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.3 | 205.3 | 161x | pass |
| count_by_service_minute_all | cold | 22.4 | 256.7 | 11x | pass |
| count_by_severity | cold | 4.8 | 212.8 | 44x | pass |
| span_duration_by_service | cold | 470.2 | 1,505.7 | 3.20x | pass |
| distinct_users_by_service | cold | 302.6 | 5,172.7 | 17x | pass |
| error_count_by_service | cold | 1.0 | 219.6 | 210x | pass |
| count_by_service_minute_1h | hot | 0.9 | 25.5 | 29x | pass |
| count_by_service_minute_all | hot | 4.7 | 55.3 | 12x | pass |
| count_by_severity | hot | 0.5 | 20.8 | 40x | pass |
| span_duration_by_service | hot | 252.7 | 1,008.7 | 3.99x | pass |
| distinct_users_by_service | hot | 112.5 | 4,473.0 | 40x | pass |
| error_count_by_service | hot | 0.5 | 17.4 | 38x | pass |
| count_by_service_minute_1h | under load, common rate | 0.7 | 128.3 | 188x | pass |
| count_by_service_minute_all | under load, common rate | 9.4 | 149.7 | 16x | pass |
| count_by_severity | under load, common rate | 0.7 | 57.5 | 85x | pass |
| span_duration_by_service | under load, common rate | 379.6 | 3,884.0 | 10x | pass |
| distinct_users_by_service | under load, common rate | 161.7 | 15,338.1 | 95x | pass |
| error_count_by_service | under load, common rate | 0.6 | 35.6 | 60x | pass |
| count_by_service_minute_1h | under load, half of own peak | 3.3 | 149.5 | 45x | pass |
| count_by_service_minute_all | under load, half of own peak | 27.7 | 159.4 | 5.75x | pass |
| count_by_severity | under load, half of own peak | 4.7 | 72.7 | 15x | pass |
| span_duration_by_service | under load, half of own peak | 588.1 | 5,986.6 | 10x | pass |
| distinct_users_by_service | under load, half of own peak | 317.4 | 25,891.6 | 82x | pass |
| error_count_by_service | under load, half of own peak | 4.0 | 57.9 | 14x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 647 | 4,315 | 587 | 3,659 | 15% |
| load_logs | 1,019 | 6,055 | 947 | 5,050 | 17% |
| cold | 309 | 871 | 195 | 802 | 35% |
| hot | 413 | 1,141 | 407 | 957 | 36% |
| under load, common rate | 886 | 2,015 | 830 | 1,542 | 44% |
| under load, half of own peak | 1,217 | 2,518 | 1,093 | 1,911 | 48% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 3.93x | 2.08x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 40% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 44% | - | - | pass |
| 3C recent triage | hot | 10x faster | 9.15x | 5.63x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 18x | 5.85x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 18x | 6.81x | 4 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 14x | 5.63x | 10 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 17x | 5.09x | 5 of 5 | pass |
| 3D full-text search | under load, common rate | 3x faster | 13x | 4.11x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 28x | 11x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 18x | 4.11x | 15 of 15 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 5.23x | 3.99x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 28x | 21x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 13x | 8.89x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 12x | 3.99x | 5 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 21x | 3.99x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 49x | 10x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 19x | 5.75x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 27x | 3.99x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 44% | - | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 48% | - | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 37x | 20x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 8.77x | 3.77x | 5 of 5 | pass |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 38x | 31x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 31x | 3.20x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 35% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 36% | - | - | pass |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,000 | 67,995,000 | 581 | 100,000,000 | 167,995,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,986 | 77,601,742 | 664 | 100,000,000 | 177,601,742 | 100,000,000 |
| under load, half of own peak | Olly | 364,887 | 364,868 | 215,560,000 | 581 | 100,000,000 | 315,560,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 160,757 | 160,672 | 196,902,213 | 1,214 | 100,000,000 | 296,902,213 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.1 | 201.6 | 3.0 | 233.3 | 95x | - |
| service_errors_newest_100 | 10 | 10 | 4.2 | 200.6 | 10.4 | 223.8 | 48x | - |
| service_30m_newest_100 | 10 | 10 | 2.6 | 97.4 | 3.1 | 150.6 | 37x | - |
| pod_newest_100 | 10 | 10 | 4.2 | 196.7 | 5.1 | 228.8 | 47x | - |
| rare_attribute_newest_100 | 10 | 10 | 14.4 | 362.5 | 18.6 | 375.2 | 25x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.6 | 252.1 | 3.9 | 283.5 | 70x | - |
| rare_phrase | 10 | 10 | 59.6 | 496.4 | 69.3 | 526.4 | 8.33x | - |
| rare_token | 10 | 10 | 45.7 | 519.3 | 57.9 | 542.4 | 11x | - |
| request_id | 10 | 10 | 3.8 | 218.0 | 4.5 | 239.4 | 58x | - |
| count_common_substring | 10 | 10 | 1,160.5 | 6,818.3 | 1,357.9 | 6,917.9 | 5.88x | - |
| spans_by_trace_id | 10 | 10 | 3.7 | 133.1 | 3.9 | 183.2 | 36x | - |
| trace_endpoint | 10 | 10 | 4.1 | 219.5 | 7.6 | 239.2 | 54x | - |
| count_by_service_minute_1h | 10 | 10 | 1.2 | 177.0 | 1.3 | 205.3 | 146x | - |
| count_by_service_minute_all | 10 | 10 | 18.1 | 223.8 | 22.4 | 256.7 | 12x | - |
| count_by_severity | 10 | 10 | 1.0 | 167.3 | 4.8 | 212.8 | 174x | - |
| span_duration_by_service | 10 | 10 | 449.6 | 1,439.5 | 470.2 | 1,505.7 | 3.20x | - |
| distinct_users_by_service | 10 | 10 | 290.2 | 5,142.3 | 302.6 | 5,172.7 | 18x | - |
| error_count_by_service | 10 | 10 | 1.0 | 194.6 | 1.0 | 219.6 | 196x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 16.6 | 1.3 | 20.3 | 19x | - |
| service_errors_newest_100 | 30 | 30 | 1.9 | 20.1 | 4.7 | 26.6 | 11x | - |
| service_30m_newest_100 | 30 | 30 | 1.8 | 9.5 | 2.9 | 17.2 | 5.27x | - |
| pod_newest_100 | 30 | 30 | 1.6 | 14.5 | 2.4 | 20.2 | 8.89x | - |
| rare_attribute_newest_100 | 30 | 30 | 7.2 | 107.6 | 8.5 | 131.1 | 15x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.5 | 55.9 | 1.7 | 65.9 | 38x | - |
| rare_phrase | 30 | 30 | 30.4 | 131.5 | 37.7 | 142.0 | 4.33x | - |
| rare_token | 30 | 30 | 21.5 | 132.0 | 25.1 | 154.3 | 6.15x | - |
| request_id | 30 | 30 | 3.1 | 28.5 | 3.6 | 31.9 | 9.30x | - |
| count_common_substring | 30 | 30 | 659.2 | 5,052.7 | 825.6 | 5,204.2 | 7.66x | - |
| spans_by_trace_id | 30 | 30 | 3.2 | 15.9 | 4.4 | 17.5 | 4.96x | - |
| trace_endpoint | 30 | 30 | 3.1 | 21.1 | 3.5 | 24.3 | 6.90x | - |
| count_by_service_minute_1h | 30 | 30 | 0.7 | 19.5 | 0.9 | 25.5 | 28x | - |
| count_by_service_minute_all | 30 | 30 | 4.2 | 41.0 | 4.7 | 55.3 | 9.79x | - |
| count_by_severity | 30 | 30 | 0.4 | 16.6 | 0.5 | 20.8 | 42x | - |
| span_duration_by_service | 30 | 30 | 249.1 | 932.4 | 252.7 | 1,008.7 | 3.74x | - |
| distinct_users_by_service | 30 | 30 | 107.9 | 4,296.6 | 112.5 | 4,473.0 | 40x | - |
| error_count_by_service | 30 | 30 | 0.4 | 16.2 | 0.5 | 17.4 | 41x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.2 | 26.9 | 3.2 | 51.2 | 23x | - |
| service_errors_newest_100 | 30 | 30 | 1.7 | 32.5 | 5.8 | 59.0 | 19x | - |
| service_30m_newest_100 | 30 | 30 | 0.9 | 13.2 | 3.7 | 21.9 | 14x | - |
| pod_newest_100 | 30 | 30 | 1.8 | 20.3 | 6.2 | 139.8 | 11x | - |
| rare_attribute_newest_100 | 30 | 30 | 8.4 | 143.4 | 17.0 | 1,526.4 | 17x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.6 | 65.5 | 3.1 | 93.5 | 40x | - |
| rare_phrase | 30 | 30 | 31.1 | 208.3 | 65.2 | 268.2 | 6.69x | - |
| rare_token | 30 | 30 | 24.0 | 223.7 | 47.3 | 349.1 | 9.33x | - |
| request_id | 30 | 30 | 1.3 | 37.3 | 2.5 | 70.8 | 28x | - |
| count_common_substring | 30 | 30 | 723.2 | 8,800.8 | 983.0 | 13,123.6 | 12x | - |
| spans_by_trace_id | 30 | 30 | 1.3 | 22.7 | 2.1 | 44.7 | 18x | - |
| trace_endpoint | 30 | 30 | 1.4 | 35.6 | 2.7 | 99.5 | 26x | - |
| count_by_service_minute_1h | 30 | 30 | 0.5 | 36.3 | 0.7 | 128.3 | 80x | - |
| count_by_service_minute_all | 30 | 30 | 5.2 | 67.5 | 9.4 | 149.7 | 13x | - |
| count_by_severity | 30 | 30 | 0.4 | 25.4 | 0.7 | 57.5 | 58x | - |
| span_duration_by_service | 30 | 30 | 270.7 | 1,800.6 | 379.6 | 3,884.0 | 6.65x | - |
| distinct_users_by_service | 30 | 30 | 119.3 | 8,633.8 | 161.7 | 15,338.1 | 72x | - |
| error_count_by_service | 30 | 30 | 0.4 | 20.1 | 0.6 | 35.6 | 47x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.4 | 39.7 | 6.2 | 87.8 | 29x | - |
| service_errors_newest_100 | 30 | 30 | 2.3 | 44.5 | 14.1 | 96.1 | 19x | - |
| service_30m_newest_100 | 30 | 30 | 1.3 | 14.8 | 4.2 | 43.1 | 11x | - |
| pod_newest_100 | 30 | 30 | 2.1 | 29.5 | 8.7 | 146.4 | 14x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.4 | 230.9 | 28.1 | 2,756.1 | 25x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.8 | 83.7 | 6.2 | 977.6 | 46x | - |
| rare_phrase | 30 | 30 | 44.7 | 259.4 | 89.1 | 994.1 | 5.80x | - |
| rare_token | 30 | 30 | 31.3 | 270.7 | 66.5 | 824.0 | 8.64x | - |
| request_id | 30 | 30 | 1.6 | 61.0 | 3.9 | 149.0 | 38x | - |
| count_common_substring | 30 | 30 | 1,102.1 | 15,445.3 | 1,565.6 | 32,684.4 | 14x | - |
| spans_by_trace_id | 30 | 30 | 2.0 | 30.5 | 5.8 | 51.3 | 15x | - |
| trace_endpoint | 30 | 30 | 2.1 | 74.6 | 6.3 | 113.6 | 36x | - |
| count_by_service_minute_1h | 30 | 30 | 0.8 | 63.8 | 3.3 | 149.5 | 77x | - |
| count_by_service_minute_all | 30 | 30 | 10.1 | 100.1 | 27.7 | 159.4 | 9.94x | - |
| count_by_severity | 30 | 30 | 0.7 | 30.0 | 4.7 | 72.7 | 40x | - |
| span_duration_by_service | 30 | 30 | 496.4 | 3,961.2 | 588.1 | 5,986.6 | 7.98x | - |
| distinct_users_by_service | 30 | 30 | 237.5 | 16,752.8 | 317.4 | 25,891.6 | 71x | - |
| error_count_by_service | 30 | 30 | 0.6 | 28.7 | 4.0 | 57.9 | 45x | - |
