# Olly and ClickHouse, profile tuned: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T22:29:23+0000.
- ClickHouse 26.12.13.5, profile `tuned`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `tuned-10m`, started 2026-12-31T22:33:57+0000.
- This test ran everything on one machine, one after the other.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 747,802 | 130,058 | 5.75x | 4.591 | 32.12 | 14% | 2.5x rows/s, or 40% of the CPU per row | reached |
| logs | direct Native insert, tuned schema | 747,802 | 427,302 | 1.75x | 4.591 | 10.035 | 46% | 1.2x rows/s | reached |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,049,357 | 133,051 | 7.89x | 3.044 | 30.569 | 10% | 2.5x rows/s, or 40% of the CPU per row | reached |
| traces | direct Native insert, tuned schema | 1,049,357 | 957,237 | 1.10x | 3.044 | 5.342 | 57% | 1.2x rows/s | not reached |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 3 s, ClickHouse 5 s. traces: Olly 3 s, ClickHouse 5 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 346 | 928 | 34.58 | 92.81 | 37% |
| logs and spans | 657 | 1,514 | 32.83 | 75.71 | 43% |
| spans | 311 | 586 | 31.08 | 58.6 | 53% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 2,957 MB. Without its secondary indexes ClickHouse uses 1,185 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 9.0 | 37.0 | 4.11x | not reached |
| service_errors_newest_100 | cold | 36.7 | 108.3 | 2.95x | not reached |
| service_30m_newest_100 | cold | 10.6 | 33.6 | 3.15x | not reached |
| pod_newest_100 | cold | 14.2 | 52.7 | 3.71x | not reached |
| rare_attribute_newest_100 | cold | 42.5 | 180.3 | 4.24x | not reached |
| service_newest_100 | hot | 1.7 | 19.0 | 11x | reached |
| service_errors_newest_100 | hot | 7.5 | 48.5 | 6.50x | not reached |
| service_30m_newest_100 | hot | 3.3 | 23.5 | 7.19x | not reached |
| pod_newest_100 | hot | 3.3 | 23.5 | 7.05x | not reached |
| rare_attribute_newest_100 | hot | 10.6 | 115.3 | 11x | reached |
| service_newest_100 | under load, common rate | 4.9 | 48.7 | 9.86x | not reached |
| service_errors_newest_100 | under load, common rate | 20.4 | 90.0 | 4.40x | not reached |
| service_30m_newest_100 | under load, common rate | 7.8 | 31.6 | 4.04x | not reached |
| pod_newest_100 | under load, common rate | 7.9 | 36.5 | 4.62x | not reached |
| rare_attribute_newest_100 | under load, common rate | 31.6 | 157.0 | 4.96x | not reached |
| service_newest_100 | under load, half of own peak | 9.4 | 45.5 | 4.85x | not reached |
| service_errors_newest_100 | under load, half of own peak | 50.3 | 148.6 | 2.95x | not reached |
| service_30m_newest_100 | under load, half of own peak | 5.9 | 26.7 | 4.53x | not reached |
| pod_newest_100 | under load, half of own peak | 16.4 | 251.0 | 15x | reached |
| rare_attribute_newest_100 | under load, half of own peak | 90.4 | 1,082.2 | 12x | reached |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 17.2 | 61.2 | 3.56x | reached |
| rare_phrase | cold | 88.1 | 77.2 | 0.88x | not reached |
| rare_token | cold | 85.4 | 65.6 | 0.77x | not reached |
| request_id | cold | 79.5 | 38.3 | 0.48x | not reached |
| count_common_substring | cold | 285.8 | 725.2 | 2.54x | not reached |
| substring_in_token_newest_100 | hot | 2.2 | 35.6 | 17x | reached |
| rare_phrase | hot | 19.1 | 24.6 | 1.29x | not reached |
| rare_token | hot | 6.8 | 19.6 | 2.89x | not reached |
| request_id | hot | 6.1 | 17.8 | 2.93x | not reached |
| count_common_substring | hot | 102.7 | 582.8 | 5.68x | reached |
| substring_in_token_newest_100 | under load, common rate | 5.1 | 38.3 | 7.49x | reached |
| rare_phrase | under load, common rate | 35.0 | 39.8 | 1.14x | not reached |
| rare_token | under load, common rate | 12.1 | 41.0 | 3.38x | reached |
| request_id | under load, common rate | 6.4 | 41.0 | 6.44x | reached |
| count_common_substring | under load, common rate | 111.0 | 1,081.2 | 9.74x | reached |
| substring_in_token_newest_100 | under load, half of own peak | 9.6 | 433.5 | 45x | reached |
| rare_phrase | under load, half of own peak | 140.6 | 116.4 | 0.83x | not reached |
| rare_token | under load, half of own peak | 58.1 | 85.9 | 1.48x | not reached |
| request_id | under load, half of own peak | 24.8 | 51.6 | 2.08x | not reached |
| count_common_substring | under load, half of own peak | 231.1 | 3,519.0 | 15x | reached |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.8 | 31.2 | 2.63x | not reached |
| trace_endpoint | cold | 17.3 | 36.7 | 2.12x | not reached |
| spans_by_trace_id | hot | 4.8 | 18.0 | 3.72x | not reached |
| trace_endpoint | hot | 4.1 | 22.3 | 5.49x | reached |
| spans_by_trace_id | under load, common rate | 1.8 | 36.3 | 21x | reached |
| trace_endpoint | under load, common rate | 2.4 | 37.9 | 16x | reached |
| spans_by_trace_id | under load, half of own peak | 13.6 | 36.1 | 2.66x | not reached |
| trace_endpoint | under load, half of own peak | 9.5 | 70.7 | 7.41x | reached |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.3 | 18.2 | 5.54x | reached |
| count_by_service_minute_all | cold | 64.3 | 57.4 | 0.89x | reached |
| count_by_severity | cold | 3.8 | 18.2 | 4.82x | reached |
| span_duration_by_service | cold | 125.8 | 146.4 | 1.16x | reached |
| distinct_users_by_service | cold | 131.9 | 534.9 | 4.05x | reached |
| error_count_by_service | cold | 3.5 | 19.2 | 5.54x | reached |
| count_by_service_minute_1h | hot | 1.2 | 8.7 | 7.27x | reached |
| count_by_service_minute_all | hot | 16.5 | 38.3 | 2.33x | reached |
| count_by_severity | hot | 1.1 | 11.1 | 10x | reached |
| span_duration_by_service | hot | 29.0 | 97.5 | 3.36x | reached |
| distinct_users_by_service | hot | 23.8 | 448.8 | 19x | reached |
| error_count_by_service | hot | 1.0 | 11.3 | 11x | reached |
| count_by_service_minute_1h | under load, common rate | 2.0 | 14.8 | 7.37x | reached |
| count_by_service_minute_all | under load, common rate | 25.2 | 63.7 | 2.53x | reached |
| count_by_severity | under load, common rate | 2.0 | 19.5 | 9.88x | reached |
| span_duration_by_service | under load, common rate | 32.6 | 283.6 | 8.69x | reached |
| distinct_users_by_service | under load, common rate | 26.1 | 837.1 | 32x | reached |
| error_count_by_service | under load, common rate | 2.2 | 17.8 | 8.01x | reached |
| count_by_service_minute_1h | under load, half of own peak | 7.0 | 21.9 | 3.12x | reached |
| count_by_service_minute_all | under load, half of own peak | 86.3 | 121.2 | 1.40x | reached |
| count_by_severity | under load, half of own peak | 10.2 | 46.1 | 4.53x | reached |
| span_duration_by_service | under load, half of own peak | 112.2 | 513.6 | 4.58x | reached |
| distinct_users_by_service | under load, half of own peak | 83.5 | 2,828.7 | 34x | reached |
| error_count_by_service | under load, half of own peak | 9.4 | 56.1 | 5.99x | reached |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 567 | 4,142 | 476 | 3,396 | 14% |
| load_logs | 751 | 5,875 | 647 | 4,562 | 13% |
| cold | 103 | 779 | 36 | 737 | 13% |
| hot | 245 | 832 | 221 | 812 | 29% |
| under load, common rate | 588 | 1,487 | 545 | 1,254 | 40% |
| under load, half of own peak | 733 | 2,288 | 680 | 1,766 | 32% |

## Diagnostic, not a Gate 3 verdict

A verdict needs the tuned profile and at least 100M logs and 100M spans.

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 3.05x | 1.10x | 3 of 4 | not reached |
| 3B disk | logs | at most 50% of ClickHouse | 37% | - | - | reached |
| 3B disk | logs and spans | at most 50% of ClickHouse | 43% | - | - | reached |
| 3C recent triage | hot | 10x faster | 8.28x | 6.50x | 2 of 5 | not reached |
| 3C recent triage | under load, common rate | 10x faster | 5.26x | 4.04x | 0 of 5 | not reached |
| 3C recent triage | under load, half of own peak | 10x faster | 6.53x | 2.95x | 2 of 5 | not reached |
| 3C recent triage | all that count | 10x faster | 6.58x | 2.95x | 4 of 15 | not reached |
| 3D full-text search | cold | 3x faster | 1.24x | 0.48x | 1 of 5 | not reached |
| 3D full-text search | under load, common rate | 3x faster | 4.48x | 1.14x | 4 of 5 | not reached |
| 3D full-text search | under load, half of own peak | 3x faster | 4.46x | 0.83x | 2 of 5 | not reached |
| 3D full-text search | all that count | 3x faster | 2.91x | 0.48x | 7 of 15 | not reached |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 4.52x | 3.72x | 1 of 2 | not reached |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 18x | 16x | 2 of 2 | reached |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 4.44x | 2.66x | 1 of 2 | not reached |
| 3E trace lookup | all that count | 5x faster, and Olly below 20 ms | 7.13x | 2.66x | 4 of 6 | not reached |
| 3F aggregation | hot | at least 0.85x the speed | 7.07x | 2.33x | 6 of 6 | reached |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 8.63x | 2.53x | 6 of 6 | reached |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 5.14x | 1.40x | 6 of 6 | reached |
| 3F aggregation | all that count | at least 0.85x the speed | 6.79x | 1.40x | 18 of 18 | reached |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 40% | - | - | reached |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 32% | - | - | reached |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 3.60x | 2.95x | 0 of 5 | not reached |
| 3D full-text search | hot | 3x faster | 4.00x | 1.29x | 2 of 5 | not reached |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 2.36x | 2.12x | 0 of 2 | not reached |
| 3F aggregation | cold | at least 0.85x the speed | 2.92x | 0.89x | 6 of 6 | reached |
| 3G memory | cold | at most 50% of the highest RSS | 13% | - | - | reached |
| 3G memory | hot | at most 50% of the highest RSS | 29% | - | - | reached |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,007 | 11,525,000 | 90 | 10,000,000 | 21,525,000 | 10,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,961 | 11,801,579 | 92 | 10,000,000 | 21,801,579 | 10,000,000 |
| under load, half of own peak | Olly | 388,856 | 389,019 | 39,110,000 | 90 | 10,000,000 | 49,110,000 | 10,000,000 |
| under load, half of own peak | ClickHouse | 222,197 | 219,775 | 24,203,333 | 99 | 10,000,000 | 34,203,333 | 10,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 5 | 6.9 | 30.1 | 9.0 | 37.0 | 4.36x | - |
| service_errors_newest_100 | 5 | 5 | 10.3 | 49.1 | 36.7 | 108.3 | 4.75x | - |
| service_30m_newest_100 | 5 | 5 | 7.3 | 24.0 | 10.6 | 33.6 | 3.29x | - |
| pod_newest_100 | 5 | 5 | 12.0 | 45.7 | 14.2 | 52.7 | 3.81x | - |
| rare_attribute_newest_100 | 5 | 5 | 38.6 | 178.8 | 42.5 | 180.3 | 4.64x | - |
| substring_in_token_newest_100 | 5 | 5 | 15.8 | 58.6 | 17.2 | 61.2 | 3.70x | - |
| rare_phrase | 5 | 5 | 80.5 | 74.4 | 88.1 | 77.2 | 0.92x | - |
| rare_token | 5 | 5 | 79.1 | 62.6 | 85.4 | 65.6 | 0.79x | - |
| request_id | 5 | 5 | 75.1 | 32.0 | 79.5 | 38.3 | 0.43x | - |
| count_common_substring | 5 | 5 | 261.8 | 708.1 | 285.8 | 725.2 | 2.71x | - |
| spans_by_trace_id | 5 | 5 | 11.0 | 25.7 | 11.8 | 31.2 | 2.34x | - |
| trace_endpoint | 5 | 5 | 15.2 | 34.6 | 17.3 | 36.7 | 2.28x | - |
| count_by_service_minute_1h | 5 | 5 | 3.1 | 12.0 | 3.3 | 18.2 | 3.90x | - |
| count_by_service_minute_all | 5 | 5 | 57.5 | 46.2 | 64.3 | 57.4 | 0.80x | - |
| count_by_severity | 5 | 5 | 3.0 | 18.0 | 3.8 | 18.2 | 6.01x | - |
| span_duration_by_service | 5 | 5 | 118.4 | 140.3 | 125.8 | 146.4 | 1.19x | - |
| distinct_users_by_service | 5 | 5 | 123.4 | 527.3 | 131.9 | 534.9 | 4.27x | - |
| error_count_by_service | 5 | 5 | 3.1 | 18.0 | 3.5 | 19.2 | 5.84x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.0 | 10.1 | 1.7 | 19.0 | 10x | - |
| service_errors_newest_100 | 30 | 30 | 2.1 | 21.4 | 7.5 | 48.5 | 10x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 10.0 | 3.3 | 23.5 | 5.88x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 17.1 | 3.3 | 23.5 | 8.54x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.5 | 101.0 | 10.6 | 115.3 | 11x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.0 | 24.0 | 2.2 | 35.6 | 12x | - |
| rare_phrase | 30 | 30 | 5.7 | 23.4 | 19.1 | 24.6 | 4.09x | - |
| rare_token | 30 | 30 | 6.1 | 18.5 | 6.8 | 19.6 | 3.06x | - |
| request_id | 30 | 30 | 4.3 | 16.2 | 6.1 | 17.8 | 3.77x | - |
| count_common_substring | 30 | 30 | 89.2 | 522.1 | 102.7 | 582.8 | 5.85x | - |
| spans_by_trace_id | 30 | 30 | 3.0 | 14.2 | 4.8 | 18.0 | 4.76x | - |
| trace_endpoint | 30 | 30 | 3.0 | 18.0 | 4.1 | 22.3 | 6.06x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 8.1 | 1.2 | 8.7 | 8.03x | - |
| count_by_service_minute_all | 30 | 30 | 14.2 | 32.9 | 16.5 | 38.3 | 2.33x | - |
| count_by_severity | 30 | 30 | 1.0 | 10.6 | 1.1 | 11.1 | 11x | - |
| span_duration_by_service | 30 | 30 | 27.9 | 94.4 | 29.0 | 97.5 | 3.38x | - |
| distinct_users_by_service | 30 | 30 | 20.7 | 438.7 | 23.8 | 448.8 | 21x | - |
| error_count_by_service | 30 | 30 | 0.9 | 10.6 | 1.0 | 11.3 | 12x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.6 | 32.1 | 4.9 | 48.7 | 12x | - |
| service_errors_newest_100 | 10 | 10 | 5.7 | 43.0 | 20.4 | 90.0 | 7.49x | - |
| service_30m_newest_100 | 10 | 10 | 4.3 | 16.5 | 7.8 | 31.6 | 3.82x | - |
| pod_newest_100 | 10 | 10 | 6.0 | 24.6 | 7.9 | 36.5 | 4.14x | - |
| rare_attribute_newest_100 | 10 | 10 | 26.9 | 121.5 | 31.6 | 157.0 | 4.51x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.2 | 22.6 | 5.1 | 38.3 | 6.98x | - |
| rare_phrase | 10 | 10 | 12.9 | 29.7 | 35.0 | 39.8 | 2.31x | - |
| rare_token | 10 | 10 | 8.3 | 23.3 | 12.1 | 41.0 | 2.82x | - |
| request_id | 10 | 10 | 4.7 | 19.5 | 6.4 | 41.0 | 4.15x | - |
| count_common_substring | 10 | 10 | 97.3 | 936.6 | 111.0 | 1,081.2 | 9.62x | - |
| spans_by_trace_id | 10 | 10 | 1.2 | 15.9 | 1.8 | 36.3 | 13x | - |
| trace_endpoint | 10 | 10 | 1.3 | 23.7 | 2.4 | 37.9 | 18x | - |
| count_by_service_minute_1h | 10 | 10 | 0.6 | 12.1 | 2.0 | 14.8 | 20x | - |
| count_by_service_minute_all | 10 | 10 | 18.3 | 55.3 | 25.2 | 63.7 | 3.02x | - |
| count_by_severity | 10 | 10 | 1.0 | 15.4 | 2.0 | 19.5 | 15x | - |
| span_duration_by_service | 10 | 10 | 30.5 | 184.1 | 32.6 | 283.6 | 6.04x | - |
| distinct_users_by_service | 10 | 10 | 23.6 | 683.3 | 26.1 | 837.1 | 29x | - |
| error_count_by_service | 10 | 10 | 1.0 | 14.0 | 2.2 | 17.8 | 14x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.6 | 18.3 | 9.4 | 45.5 | 7.13x | - |
| service_errors_newest_100 | 10 | 10 | 10.2 | 68.6 | 50.3 | 148.6 | 6.73x | - |
| service_30m_newest_100 | 10 | 10 | 2.2 | 17.6 | 5.9 | 26.7 | 8.01x | - |
| pod_newest_100 | 10 | 10 | 4.8 | 31.0 | 16.4 | 251.0 | 6.41x | - |
| rare_attribute_newest_100 | 10 | 10 | 19.9 | 171.8 | 90.4 | 1,082.2 | 8.64x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.4 | 129.1 | 9.6 | 433.5 | 38x | - |
| rare_phrase | 10 | 10 | 24.4 | 45.4 | 140.6 | 116.4 | 1.86x | - |
| rare_token | 10 | 10 | 10.2 | 39.7 | 58.1 | 85.9 | 3.91x | - |
| request_id | 10 | 10 | 6.1 | 29.3 | 24.8 | 51.6 | 4.77x | - |
| count_common_substring | 10 | 10 | 142.6 | 1,785.8 | 231.1 | 3,519.0 | 13x | - |
| spans_by_trace_id | 10 | 10 | 1.7 | 21.8 | 13.6 | 36.1 | 13x | - |
| trace_endpoint | 10 | 10 | 2.7 | 30.1 | 9.5 | 70.7 | 11x | - |
| count_by_service_minute_1h | 10 | 10 | 0.9 | 13.4 | 7.0 | 21.9 | 15x | - |
| count_by_service_minute_all | 10 | 10 | 26.7 | 58.6 | 86.3 | 121.2 | 2.20x | - |
| count_by_severity | 10 | 10 | 2.0 | 19.2 | 10.2 | 46.1 | 9.75x | - |
| span_duration_by_service | 10 | 10 | 38.3 | 351.1 | 112.2 | 513.6 | 9.17x | - |
| distinct_users_by_service | 10 | 10 | 30.2 | 1,581.8 | 83.5 | 2,828.7 | 52x | - |
| error_count_by_service | 10 | 10 | 1.3 | 18.7 | 9.4 | 56.1 | 14x | - |
