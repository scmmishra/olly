# Olly and ClickHouse, profile tuned: ccx23-100m-iter4

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-iter4, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1. Result `olly-ccx23-100m-iter4`, commit f4f20b9, started 2027-01-01T09:32:09+0000.
- ClickHouse 26.12.13.5, profile `tuned`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `tuned-ccx23-100m-run3`, started 2026-12-31T23:09:50+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 722,142 | 121,323 | 5.95x | 4.805 | 33.502 | 14% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, tuned schema | 722,142 | 309,150 | 2.34x | 4.805 | 13.214 | 36% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,032,990 | 126,126 | 8.19x | 3.098 | 32.398 | 10% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, tuned schema | 1,032,990 | 530,616 | 1.95x | 3.098 | 8.528 | 36% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 13 s, ClickHouse 35 s. traces: Olly 3 s, ClickHouse 40 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,566 | 8,794 | 35.66 | 87.94 | 41% |
| logs and spans | 6,635 | 14,644 | 33.17 | 73.22 | 45% |
| spans | 3,069 | 5,850 | 30.69 | 58.5 | 52% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 32,748 MB. Without its secondary indexes ClickHouse uses 11,543 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.8 | 233.3 | 62x | pass |
| service_errors_newest_100 | cold | 14.5 | 223.8 | 15x | pass |
| service_30m_newest_100 | cold | 4.6 | 150.6 | 33x | pass |
| pod_newest_100 | cold | 6.2 | 228.8 | 37x | pass |
| rare_attribute_newest_100 | cold | 17.7 | 375.2 | 21x | pass |
| service_newest_100 | hot | 1.6 | 20.3 | 13x | pass |
| service_errors_newest_100 | hot | 6.2 | 26.6 | 4.28x | **FAIL** |
| service_30m_newest_100 | hot | 3.6 | 17.2 | 4.84x | **FAIL** |
| pod_newest_100 | hot | 2.8 | 20.2 | 7.22x | **FAIL** |
| rare_attribute_newest_100 | hot | 9.6 | 131.1 | 14x | pass |
| service_newest_100 | under load, common rate | 4.7 | 51.2 | 11x | pass |
| service_errors_newest_100 | under load, common rate | 9.6 | 59.0 | 6.17x | **FAIL** |
| service_30m_newest_100 | under load, common rate | 3.9 | 21.9 | 5.64x | **FAIL** |
| pod_newest_100 | under load, common rate | 4.3 | 139.8 | 33x | pass |
| rare_attribute_newest_100 | under load, common rate | 16.6 | 1,526.4 | 92x | pass |
| service_newest_100 | under load, half of own peak | 8.0 | 87.8 | 11x | pass |
| service_errors_newest_100 | under load, half of own peak | 25.3 | 96.1 | 3.80x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 5.4 | 43.1 | 8.02x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 12.3 | 146.4 | 12x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 30.5 | 2,756.1 | 90x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 4.6 | 283.5 | 61x | pass |
| rare_phrase | cold | 66.4 | 526.4 | 7.93x | pass |
| rare_token | cold | 82.2 | 542.4 | 6.60x | pass |
| request_id | cold | 5.4 | 239.4 | 45x | pass |
| count_common_substring | cold | 1,569.2 | 6,917.9 | 4.41x | pass |
| substring_in_token_newest_100 | hot | 2.1 | 65.9 | 31x | pass |
| rare_phrase | hot | 39.1 | 142.0 | 3.64x | pass |
| rare_token | hot | 36.2 | 154.3 | 4.27x | pass |
| request_id | hot | 3.3 | 31.9 | 9.59x | pass |
| count_common_substring | hot | 945.4 | 5,204.2 | 5.50x | pass |
| substring_in_token_newest_100 | under load, common rate | 2.6 | 93.5 | 36x | pass |
| rare_phrase | under load, common rate | 63.4 | 268.2 | 4.23x | pass |
| rare_token | under load, common rate | 60.7 | 349.1 | 5.75x | pass |
| request_id | under load, common rate | 2.3 | 70.8 | 30x | pass |
| count_common_substring | under load, common rate | 1,154.3 | 13,123.6 | 11x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 3.6 | 977.6 | 273x | pass |
| rare_phrase | under load, half of own peak | 90.2 | 994.1 | 11x | pass |
| rare_token | under load, half of own peak | 105.7 | 824.0 | 7.80x | pass |
| request_id | under load, half of own peak | 4.8 | 149.0 | 31x | pass |
| count_common_substring | under load, half of own peak | 2,024.5 | 32,684.4 | 16x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 4.8 | 183.2 | 38x | pass |
| trace_endpoint | cold | 5.9 | 239.2 | 40x | pass |
| spans_by_trace_id | hot | 3.6 | 17.5 | 4.83x | **FAIL** |
| trace_endpoint | hot | 3.4 | 24.3 | 7.06x | pass |
| spans_by_trace_id | under load, common rate | 3.7 | 44.7 | 12x | pass |
| trace_endpoint | under load, common rate | 2.2 | 99.5 | 46x | pass |
| spans_by_trace_id | under load, half of own peak | 4.9 | 51.3 | 10x | pass |
| trace_endpoint | under load, half of own peak | 8.0 | 113.6 | 14x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.6 | 205.3 | 128x | pass |
| count_by_service_minute_all | cold | 23.1 | 256.7 | 11x | pass |
| count_by_severity | cold | 1.3 | 212.8 | 169x | pass |
| span_duration_by_service | cold | 504.8 | 1,505.7 | 2.98x | pass |
| distinct_users_by_service | cold | 308.2 | 5,172.7 | 17x | pass |
| error_count_by_service | cold | 1.3 | 219.6 | 173x | pass |
| count_by_service_minute_1h | hot | 0.8 | 25.5 | 33x | pass |
| count_by_service_minute_all | hot | 4.5 | 55.3 | 12x | pass |
| count_by_severity | hot | 0.5 | 20.8 | 44x | pass |
| span_duration_by_service | hot | 245.8 | 1,008.7 | 4.10x | pass |
| distinct_users_by_service | hot | 107.2 | 4,473.0 | 42x | pass |
| error_count_by_service | hot | 0.5 | 17.4 | 38x | pass |
| count_by_service_minute_1h | under load, common rate | 2.0 | 128.3 | 63x | pass |
| count_by_service_minute_all | under load, common rate | 9.3 | 149.7 | 16x | pass |
| count_by_severity | under load, common rate | 0.6 | 57.5 | 97x | pass |
| span_duration_by_service | under load, common rate | 368.5 | 3,884.0 | 11x | pass |
| distinct_users_by_service | under load, common rate | 205.9 | 15,338.1 | 74x | pass |
| error_count_by_service | under load, common rate | 0.9 | 35.6 | 39x | pass |
| count_by_service_minute_1h | under load, half of own peak | 5.1 | 149.5 | 29x | pass |
| count_by_service_minute_all | under load, half of own peak | 28.9 | 159.4 | 5.52x | pass |
| count_by_severity | under load, half of own peak | 5.1 | 72.7 | 14x | pass |
| span_duration_by_service | under load, half of own peak | 538.3 | 5,986.6 | 11x | pass |
| distinct_users_by_service | under load, half of own peak | 291.7 | 25,891.6 | 89x | pass |
| error_count_by_service | under load, half of own peak | 3.4 | 57.9 | 17x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 719 | 4,315 | 635 | 3,659 | 17% |
| load_logs | 995 | 6,055 | 932 | 5,050 | 16% |
| cold | 420 | 871 | 200 | 802 | 48% |
| hot | 687 | 1,141 | 672 | 957 | 60% |
| under load, common rate | 1,185 | 2,015 | 1,093 | 1,542 | 59% |
| under load, half of own peak | 1,438 | 2,518 | 1,302 | 1,911 | 57% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 3.86x | 1.95x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 41% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 45% | - | - | pass |
| 3C recent triage | hot | 10x faster | 7.68x | 4.28x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 16x | 5.64x | 3 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 13x | 3.80x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 12x | 3.80x | 8 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 14x | 4.41x | 5 of 5 | pass |
| 3D full-text search | under load, common rate | 3x faster | 12x | 4.23x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 26x | 7.80x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 17x | 4.23x | 15 of 15 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 5.84x | 4.83x | 1 of 2 | **FAIL** |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 23x | 12x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 12x | 10x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 12x | 4.83x | 5 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 22x | 4.10x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 38x | 11x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 18x | 5.52x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 25x | 4.10x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 59% | - | - | **FAIL** |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 57% | - | - | **FAIL** |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 30x | 15x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 7.61x | 3.64x | 5 of 5 | pass |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 39x | 38x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 36x | 2.98x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 48% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 60% | - | - | **FAIL** |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 114,997 | 68,015,000 | 581 | 100,000,000 | 168,015,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,986 | 77,601,742 | 664 | 100,000,000 | 177,601,742 | 100,000,000 |
| under load, half of own peak | Olly | 375,513 | 375,502 | 221,930,000 | 581 | 100,000,000 | 321,930,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 160,757 | 160,672 | 196,902,213 | 1,214 | 100,000,000 | 296,902,213 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.7 | 201.6 | 3.8 | 233.3 | 75x | - |
| service_errors_newest_100 | 10 | 10 | 5.3 | 200.6 | 14.5 | 223.8 | 38x | - |
| service_30m_newest_100 | 10 | 10 | 3.4 | 97.4 | 4.6 | 150.6 | 29x | - |
| pod_newest_100 | 10 | 10 | 4.8 | 196.7 | 6.2 | 228.8 | 41x | - |
| rare_attribute_newest_100 | 10 | 10 | 15.8 | 362.5 | 17.7 | 375.2 | 23x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.8 | 252.1 | 4.6 | 283.5 | 66x | - |
| rare_phrase | 10 | 10 | 64.9 | 496.4 | 66.4 | 526.4 | 7.65x | - |
| rare_token | 10 | 10 | 59.0 | 519.3 | 82.2 | 542.4 | 8.80x | - |
| request_id | 10 | 10 | 4.7 | 218.0 | 5.4 | 239.4 | 47x | - |
| count_common_substring | 10 | 10 | 1,392.0 | 6,818.3 | 1,569.2 | 6,917.9 | 4.90x | - |
| spans_by_trace_id | 10 | 10 | 4.1 | 133.1 | 4.8 | 183.2 | 33x | - |
| trace_endpoint | 10 | 10 | 4.4 | 219.5 | 5.9 | 239.2 | 50x | - |
| count_by_service_minute_1h | 10 | 10 | 1.4 | 177.0 | 1.6 | 205.3 | 125x | - |
| count_by_service_minute_all | 10 | 10 | 17.8 | 223.8 | 23.1 | 256.7 | 13x | - |
| count_by_severity | 10 | 10 | 1.1 | 167.3 | 1.3 | 212.8 | 148x | - |
| span_duration_by_service | 10 | 10 | 449.4 | 1,439.5 | 504.8 | 1,505.7 | 3.20x | - |
| distinct_users_by_service | 10 | 10 | 294.5 | 5,142.3 | 308.2 | 5,172.7 | 17x | - |
| error_count_by_service | 10 | 10 | 1.2 | 194.6 | 1.3 | 219.6 | 162x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 16.6 | 1.6 | 20.3 | 18x | - |
| service_errors_newest_100 | 30 | 30 | 2.4 | 20.1 | 6.2 | 26.6 | 8.50x | - |
| service_30m_newest_100 | 30 | 30 | 1.6 | 9.5 | 3.6 | 17.2 | 5.75x | - |
| pod_newest_100 | 30 | 30 | 1.8 | 14.5 | 2.8 | 20.2 | 8.13x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.0 | 107.6 | 9.6 | 131.1 | 12x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.6 | 55.9 | 2.1 | 65.9 | 36x | - |
| rare_phrase | 30 | 30 | 33.9 | 131.5 | 39.1 | 142.0 | 3.88x | - |
| rare_token | 30 | 30 | 34.2 | 132.0 | 36.2 | 154.3 | 3.86x | - |
| request_id | 30 | 30 | 2.8 | 28.5 | 3.3 | 31.9 | 9.99x | - |
| count_common_substring | 30 | 30 | 821.4 | 5,052.7 | 945.4 | 5,204.2 | 6.15x | - |
| spans_by_trace_id | 30 | 30 | 3.2 | 15.9 | 3.6 | 17.5 | 4.97x | - |
| trace_endpoint | 30 | 30 | 3.0 | 21.1 | 3.4 | 24.3 | 7.03x | - |
| count_by_service_minute_1h | 30 | 30 | 0.7 | 19.5 | 0.8 | 25.5 | 28x | - |
| count_by_service_minute_all | 30 | 30 | 4.0 | 41.0 | 4.5 | 55.3 | 10x | - |
| count_by_severity | 30 | 30 | 0.4 | 16.6 | 0.5 | 20.8 | 42x | - |
| span_duration_by_service | 30 | 30 | 240.4 | 932.4 | 245.8 | 1,008.7 | 3.88x | - |
| distinct_users_by_service | 30 | 30 | 103.2 | 4,296.6 | 107.2 | 4,473.0 | 42x | - |
| error_count_by_service | 30 | 30 | 0.4 | 16.2 | 0.5 | 17.4 | 41x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.3 | 26.9 | 4.7 | 51.2 | 20x | - |
| service_errors_newest_100 | 30 | 30 | 2.7 | 32.5 | 9.6 | 59.0 | 12x | - |
| service_30m_newest_100 | 30 | 30 | 1.2 | 13.2 | 3.9 | 21.9 | 11x | - |
| pod_newest_100 | 30 | 30 | 2.2 | 20.3 | 4.3 | 139.8 | 9.40x | - |
| rare_attribute_newest_100 | 30 | 30 | 10.2 | 143.4 | 16.6 | 1,526.4 | 14x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.9 | 65.5 | 2.6 | 93.5 | 35x | - |
| rare_phrase | 30 | 30 | 36.5 | 208.3 | 63.4 | 268.2 | 5.70x | - |
| rare_token | 30 | 30 | 38.1 | 223.7 | 60.7 | 349.1 | 5.87x | - |
| request_id | 30 | 30 | 1.5 | 37.3 | 2.3 | 70.8 | 24x | - |
| count_common_substring | 30 | 30 | 922.4 | 8,800.8 | 1,154.3 | 13,123.6 | 9.54x | - |
| spans_by_trace_id | 30 | 30 | 1.6 | 22.7 | 3.7 | 44.7 | 14x | - |
| trace_endpoint | 30 | 30 | 1.5 | 35.6 | 2.2 | 99.5 | 24x | - |
| count_by_service_minute_1h | 30 | 30 | 0.5 | 36.3 | 2.0 | 128.3 | 70x | - |
| count_by_service_minute_all | 30 | 30 | 4.8 | 67.5 | 9.3 | 149.7 | 14x | - |
| count_by_severity | 30 | 30 | 0.5 | 25.4 | 0.6 | 57.5 | 53x | - |
| span_duration_by_service | 30 | 30 | 267.5 | 1,800.6 | 368.5 | 3,884.0 | 6.73x | - |
| distinct_users_by_service | 30 | 30 | 116.0 | 8,633.8 | 205.9 | 15,338.1 | 74x | - |
| error_count_by_service | 30 | 30 | 0.5 | 20.1 | 0.9 | 35.6 | 42x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.6 | 39.7 | 8.0 | 87.8 | 24x | - |
| service_errors_newest_100 | 30 | 30 | 2.8 | 44.5 | 25.3 | 96.1 | 16x | - |
| service_30m_newest_100 | 30 | 30 | 1.5 | 14.8 | 5.4 | 43.1 | 9.85x | - |
| pod_newest_100 | 30 | 30 | 2.8 | 29.5 | 12.3 | 146.4 | 11x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.8 | 230.9 | 30.5 | 2,756.1 | 20x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.0 | 83.7 | 3.6 | 977.6 | 42x | - |
| rare_phrase | 30 | 30 | 48.8 | 259.4 | 90.2 | 994.1 | 5.31x | - |
| rare_token | 30 | 30 | 49.7 | 270.7 | 105.7 | 824.0 | 5.45x | - |
| request_id | 30 | 30 | 2.4 | 61.0 | 4.8 | 149.0 | 25x | - |
| count_common_substring | 30 | 30 | 1,559.4 | 15,445.3 | 2,024.5 | 32,684.4 | 9.90x | - |
| spans_by_trace_id | 30 | 30 | 2.5 | 30.5 | 4.9 | 51.3 | 12x | - |
| trace_endpoint | 30 | 30 | 2.5 | 74.6 | 8.0 | 113.6 | 30x | - |
| count_by_service_minute_1h | 30 | 30 | 0.9 | 63.8 | 5.1 | 149.5 | 72x | - |
| count_by_service_minute_all | 30 | 30 | 11.5 | 100.1 | 28.9 | 159.4 | 8.73x | - |
| count_by_severity | 30 | 30 | 0.7 | 30.0 | 5.1 | 72.7 | 44x | - |
| span_duration_by_service | 30 | 30 | 496.2 | 3,961.2 | 538.3 | 5,986.6 | 7.98x | - |
| distinct_users_by_service | 30 | 30 | 226.9 | 16,752.8 | 291.7 | 25,891.6 | 74x | - |
| error_count_by_service | 30 | 30 | 0.6 | 28.7 | 3.4 | 57.9 | 47x | - |
