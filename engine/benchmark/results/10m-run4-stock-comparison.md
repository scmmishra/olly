# Olly and ClickHouse, profile stock: 10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1. Result `olly-10m`, commit unknown, started 2026-12-31T22:29:23+0000.
- ClickHouse 26.12.13.5, profile `stock`: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `stock-10m`, started 2026-12-31T22:47:27+0000.
- This test ran everything on one machine, one after the other.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 747,802 | 130,058 | 5.75x | 4.591 | 32.12 | 14% | 2.5x rows/s, or 40% of the CPU per row | reached |
| logs | direct Native insert, stock schema | 747,802 | 335,736 | 2.23x | 4.591 | 12.523 | 37% | 1.2x rows/s | reached |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,049,357 | 133,051 | 7.89x | 3.044 | 30.569 | 10% | 2.5x rows/s, or 40% of the CPU per row | reached |
| traces | direct Native insert, stock schema | 1,049,357 | 334,210 | 3.14x | 3.044 | 12.504 | 24% | 1.2x rows/s | reached |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 3 s, ClickHouse 6 s. traces: Olly 3 s, ClickHouse 6 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 346 | 1,059 | 34.58 | 105.94 | 33% |
| logs and spans | 657 | 1,979 | 32.83 | 98.97 | 33% |
| spans | 311 | 920 | 31.08 | 91.99 | 34% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 4,054 MB. Without its secondary indexes ClickHouse uses 1,276 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 9.0 | 43.2 | 4.80x | not reached |
| service_errors_newest_100 | cold | 36.7 | 116.5 | 3.18x | not reached |
| service_30m_newest_100 | cold | 10.6 | 31.2 | 2.93x | not reached |
| pod_newest_100 | cold | 14.2 | 57.1 | 4.02x | not reached |
| rare_attribute_newest_100 | cold | 42.5 | 209.9 | 4.94x | not reached |
| service_newest_100 | hot | 1.7 | 29.0 | 17x | reached |
| service_errors_newest_100 | hot | 7.5 | 51.3 | 6.87x | not reached |
| service_30m_newest_100 | hot | 3.3 | 16.8 | 5.15x | not reached |
| pod_newest_100 | hot | 3.3 | 30.3 | 9.12x | not reached |
| rare_attribute_newest_100 | hot | 10.6 | 162.7 | 15x | reached |
| service_newest_100 | under load, common rate | 4.9 | 54.1 | 11x | reached |
| service_errors_newest_100 | under load, common rate | 20.4 | 102.8 | 5.03x | not reached |
| service_30m_newest_100 | under load, common rate | 7.8 | 22.7 | 2.89x | not reached |
| pod_newest_100 | under load, common rate | 7.9 | 49.5 | 6.27x | not reached |
| rare_attribute_newest_100 | under load, common rate | 31.6 | 199.2 | 6.30x | not reached |
| service_newest_100 | under load, half of own peak | 9.4 | 25.4 | 2.71x | not reached |
| service_errors_newest_100 | under load, half of own peak | 50.3 | 125.6 | 2.50x | not reached |
| service_30m_newest_100 | under load, half of own peak | 5.9 | 31.2 | 5.29x | not reached |
| pod_newest_100 | under load, half of own peak | 16.4 | 136.9 | 8.36x | not reached |
| rare_attribute_newest_100 | under load, half of own peak | 90.4 | 345.0 | 3.82x | not reached |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 17.2 | 69.4 | 4.04x | reached |
| rare_phrase | cold | 88.1 | 77.5 | 0.88x | not reached |
| rare_token | cold | 85.4 | 67.7 | 0.79x | not reached |
| request_id | cold | 79.5 | 38.7 | 0.49x | not reached |
| count_common_substring | cold | 285.8 | 722.4 | 2.53x | not reached |
| substring_in_token_newest_100 | hot | 2.2 | 44.8 | 21x | reached |
| rare_phrase | hot | 19.1 | 26.4 | 1.38x | not reached |
| rare_token | hot | 6.8 | 24.8 | 3.65x | reached |
| request_id | hot | 6.1 | 19.0 | 3.13x | reached |
| count_common_substring | hot | 102.7 | 541.3 | 5.27x | reached |
| substring_in_token_newest_100 | under load, common rate | 5.1 | 68.7 | 13x | reached |
| rare_phrase | under load, common rate | 35.0 | 36.5 | 1.04x | not reached |
| rare_token | under load, common rate | 12.1 | 36.8 | 3.03x | reached |
| request_id | under load, common rate | 6.4 | 22.6 | 3.55x | reached |
| count_common_substring | under load, common rate | 111.0 | 1,107.7 | 9.98x | reached |
| substring_in_token_newest_100 | under load, half of own peak | 9.6 | 266.9 | 28x | reached |
| rare_phrase | under load, half of own peak | 140.6 | 90.9 | 0.65x | not reached |
| rare_token | under load, half of own peak | 58.1 | 76.0 | 1.31x | not reached |
| request_id | under load, half of own peak | 24.8 | 54.5 | 2.20x | not reached |
| count_common_substring | under load, half of own peak | 231.1 | 2,507.2 | 11x | reached |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 11.8 | 59.9 | 5.06x | reached |
| trace_endpoint | cold | 17.3 | 67.1 | 3.88x | not reached |
| spans_by_trace_id | hot | 4.8 | 34.5 | 7.12x | reached |
| trace_endpoint | hot | 4.1 | 35.7 | 8.78x | reached |
| spans_by_trace_id | under load, common rate | 1.8 | 66.3 | 38x | reached |
| trace_endpoint | under load, common rate | 2.4 | 61.1 | 26x | reached |
| spans_by_trace_id | under load, half of own peak | 13.6 | 114.8 | 8.44x | reached |
| trace_endpoint | under load, half of own peak | 9.5 | 127.0 | 13x | reached |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 3.3 | 12.0 | 3.65x | reached |
| count_by_service_minute_all | cold | 64.3 | 177.1 | 2.76x | reached |
| count_by_severity | cold | 3.8 | 101.8 | 27x | reached |
| span_duration_by_service | cold | 125.8 | 139.1 | 1.11x | reached |
| distinct_users_by_service | cold | 131.9 | 548.5 | 4.16x | reached |
| error_count_by_service | cold | 3.5 | 88.2 | 25x | reached |
| count_by_service_minute_1h | hot | 1.2 | 10.0 | 8.35x | reached |
| count_by_service_minute_all | hot | 16.5 | 149.1 | 9.06x | reached |
| count_by_severity | hot | 1.1 | 84.6 | 78x | reached |
| span_duration_by_service | hot | 29.0 | 95.1 | 3.28x | reached |
| distinct_users_by_service | hot | 23.8 | 471.8 | 20x | reached |
| error_count_by_service | hot | 1.0 | 66.0 | 66x | reached |
| count_by_service_minute_1h | under load, common rate | 2.0 | 25.9 | 13x | reached |
| count_by_service_minute_all | under load, common rate | 25.2 | 537.0 | 21x | reached |
| count_by_severity | under load, common rate | 2.0 | 257.9 | 131x | reached |
| span_duration_by_service | under load, common rate | 32.6 | 360.2 | 11x | reached |
| distinct_users_by_service | under load, common rate | 26.1 | 1,385.9 | 53x | reached |
| error_count_by_service | under load, common rate | 2.2 | 192.6 | 87x | reached |
| count_by_service_minute_1h | under load, half of own peak | 7.0 | 26.1 | 3.71x | reached |
| count_by_service_minute_all | under load, half of own peak | 86.3 | 664.4 | 7.70x | reached |
| count_by_severity | under load, half of own peak | 10.2 | 381.2 | 37x | reached |
| span_duration_by_service | under load, half of own peak | 112.2 | 503.3 | 4.48x | reached |
| distinct_users_by_service | under load, half of own peak | 83.5 | 2,109.4 | 25x | reached |
| error_count_by_service | under load, half of own peak | 9.4 | 199.5 | 21x | reached |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 567 | 8,939 | 476 | 6,558 | 6% |
| load_logs | 751 | 7,583 | 647 | 5,853 | 10% |
| cold | 103 | 807 | 36 | 769 | 13% |
| hot | 245 | 911 | 221 | 855 | 27% |
| under load, common rate | 588 | 1,934 | 545 | 1,482 | 30% |
| under load, half of own peak | 733 | 2,578 | 680 | 1,916 | 28% |

## Diagnostic, not a Gate 3 verdict

A verdict needs the tuned profile and at least 100M logs and 100M spans.

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 4.22x | 2.23x | 4 of 4 | reached |
| 3B disk | logs | at most 50% of ClickHouse | 33% | - | - | reached |
| 3B disk | logs and spans | at most 50% of ClickHouse | 33% | - | - | reached |
| 3C recent triage | hot | 10x faster | 9.61x | 5.15x | 2 of 5 | not reached |
| 3C recent triage | under load, common rate | 10x faster | 5.75x | 2.89x | 1 of 5 | not reached |
| 3C recent triage | under load, half of own peak | 10x faster | 4.09x | 2.50x | 0 of 5 | not reached |
| 3C recent triage | all that count | 10x faster | 6.09x | 2.50x | 3 of 15 | not reached |
| 3D full-text search | cold | 3x faster | 1.28x | 0.49x | 1 of 5 | not reached |
| 3D full-text search | under load, common rate | 3x faster | 4.32x | 1.04x | 4 of 5 | not reached |
| 3D full-text search | under load, half of own peak | 3x faster | 3.55x | 0.65x | 2 of 5 | not reached |
| 3D full-text search | all that count | 3x faster | 2.70x | 0.49x | 7 of 15 | not reached |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 7.91x | 7.12x | 2 of 2 | reached |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 31x | 26x | 2 of 2 | reached |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 11x | 8.44x | 2 of 2 | reached |
| 3E trace lookup | all that count | 5x faster, and Olly below 20 ms | 14x | 7.12x | 6 of 6 | reached |
| 3F aggregation | hot | at least 0.85x the speed | 17x | 3.28x | 6 of 6 | reached |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 35x | 11x | 6 of 6 | reached |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 12x | 3.71x | 6 of 6 | reached |
| 3F aggregation | all that count | at least 0.85x the speed | 19x | 3.28x | 18 of 18 | reached |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 30% | - | - | reached |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 28% | - | - | reached |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 3.89x | 2.93x | 0 of 5 | not reached |
| 3D full-text search | hot | 3x faster | 4.44x | 1.38x | 4 of 5 | not reached |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 4.43x | 3.88x | 1 of 2 | not reached |
| 3F aggregation | cold | at least 0.85x the speed | 5.63x | 1.11x | 6 of 6 | reached |
| 3G memory | cold | at most 50% of the highest RSS | 13% | - | - | reached |
| 3G memory | hot | at most 50% of the highest RSS | 27% | - | - | reached |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,007 | 11,525,000 | 90 | 10,000,000 | 21,525,000 | 10,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,708 | 11,901,602 | 93 | 10,000,000 | 21,901,602 | 10,000,000 |
| under load, half of own peak | Olly | 388,856 | 389,019 | 39,110,000 | 90 | 10,000,000 | 49,110,000 | 10,000,000 |
| under load, half of own peak | ClickHouse | 174,582 | 173,959 | 18,402,727 | 95 | 10,000,000 | 28,402,727 | 10,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 5 | 6.9 | 31.4 | 9.0 | 43.2 | 4.54x | - |
| service_errors_newest_100 | 5 | 5 | 10.3 | 53.7 | 36.7 | 116.5 | 5.20x | - |
| service_30m_newest_100 | 5 | 5 | 7.3 | 22.6 | 10.6 | 31.2 | 3.11x | - |
| pod_newest_100 | 5 | 5 | 12.0 | 42.3 | 14.2 | 57.1 | 3.52x | - |
| rare_attribute_newest_100 | 5 | 5 | 38.6 | 198.8 | 42.5 | 209.9 | 5.16x | - |
| substring_in_token_newest_100 | 5 | 5 | 15.8 | 66.2 | 17.2 | 69.4 | 4.19x | - |
| rare_phrase | 5 | 5 | 80.5 | 71.9 | 88.1 | 77.5 | 0.89x | - |
| rare_token | 5 | 5 | 79.1 | 62.9 | 85.4 | 67.7 | 0.80x | - |
| request_id | 5 | 5 | 75.1 | 37.7 | 79.5 | 38.7 | 0.50x | - |
| count_common_substring | 5 | 5 | 261.8 | 694.5 | 285.8 | 722.4 | 2.65x | - |
| spans_by_trace_id | 5 | 5 | 11.0 | 53.8 | 11.8 | 59.9 | 4.91x | - |
| trace_endpoint | 5 | 5 | 15.2 | 54.6 | 17.3 | 67.1 | 3.59x | - |
| count_by_service_minute_1h | 5 | 5 | 3.1 | 11.7 | 3.3 | 12.0 | 3.78x | - |
| count_by_service_minute_all | 5 | 5 | 57.5 | 162.0 | 64.3 | 177.1 | 2.82x | - |
| count_by_severity | 5 | 5 | 3.0 | 100.2 | 3.8 | 101.8 | 33x | - |
| span_duration_by_service | 5 | 5 | 118.4 | 132.9 | 125.8 | 139.1 | 1.12x | - |
| distinct_users_by_service | 5 | 5 | 123.4 | 535.8 | 131.9 | 548.5 | 4.34x | - |
| error_count_by_service | 5 | 5 | 3.1 | 80.6 | 3.5 | 88.2 | 26x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.0 | 11.3 | 1.7 | 29.0 | 11x | - |
| service_errors_newest_100 | 30 | 30 | 2.1 | 19.6 | 7.5 | 51.3 | 9.19x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 10.3 | 3.3 | 16.8 | 6.04x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 18.1 | 3.3 | 30.3 | 9.03x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.5 | 127.8 | 10.6 | 162.7 | 13x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.0 | 28.4 | 2.2 | 44.8 | 14x | - |
| rare_phrase | 30 | 30 | 5.7 | 25.1 | 19.1 | 26.4 | 4.38x | - |
| rare_token | 30 | 30 | 6.1 | 21.4 | 6.8 | 24.8 | 3.53x | - |
| request_id | 30 | 30 | 4.3 | 17.0 | 6.1 | 19.0 | 3.97x | - |
| count_common_substring | 30 | 30 | 89.2 | 528.1 | 102.7 | 541.3 | 5.92x | - |
| spans_by_trace_id | 30 | 30 | 3.0 | 25.0 | 4.8 | 34.5 | 8.37x | - |
| trace_endpoint | 30 | 30 | 3.0 | 28.0 | 4.1 | 35.7 | 9.43x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 8.7 | 1.2 | 10.0 | 8.62x | - |
| count_by_service_minute_all | 30 | 30 | 14.2 | 132.3 | 16.5 | 149.1 | 9.35x | - |
| count_by_severity | 30 | 30 | 1.0 | 71.4 | 1.1 | 84.6 | 75x | - |
| span_duration_by_service | 30 | 30 | 27.9 | 91.0 | 29.0 | 95.1 | 3.26x | - |
| distinct_users_by_service | 30 | 30 | 20.7 | 444.5 | 23.8 | 471.8 | 21x | - |
| error_count_by_service | 30 | 30 | 0.9 | 53.3 | 1.0 | 66.0 | 62x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.6 | 30.6 | 4.9 | 54.1 | 12x | - |
| service_errors_newest_100 | 10 | 10 | 5.7 | 45.1 | 20.4 | 102.8 | 7.87x | - |
| service_30m_newest_100 | 10 | 10 | 4.3 | 18.0 | 7.8 | 22.7 | 4.16x | - |
| pod_newest_100 | 10 | 10 | 6.0 | 24.6 | 7.9 | 49.5 | 4.14x | - |
| rare_attribute_newest_100 | 10 | 10 | 26.9 | 152.7 | 31.6 | 199.2 | 5.67x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.2 | 44.9 | 5.1 | 68.7 | 14x | - |
| rare_phrase | 10 | 10 | 12.9 | 31.9 | 35.0 | 36.5 | 2.47x | - |
| rare_token | 10 | 10 | 8.3 | 31.3 | 12.1 | 36.8 | 3.78x | - |
| request_id | 10 | 10 | 4.7 | 19.9 | 6.4 | 22.6 | 4.24x | - |
| count_common_substring | 10 | 10 | 97.3 | 1,003.1 | 111.0 | 1,107.7 | 10x | - |
| spans_by_trace_id | 10 | 10 | 1.2 | 31.5 | 1.8 | 66.3 | 26x | - |
| trace_endpoint | 10 | 10 | 1.3 | 45.3 | 2.4 | 61.1 | 34x | - |
| count_by_service_minute_1h | 10 | 10 | 0.6 | 11.9 | 2.0 | 25.9 | 20x | - |
| count_by_service_minute_all | 10 | 10 | 18.3 | 253.6 | 25.2 | 537.0 | 14x | - |
| count_by_severity | 10 | 10 | 1.0 | 141.7 | 2.0 | 257.9 | 142x | - |
| span_duration_by_service | 10 | 10 | 30.5 | 179.3 | 32.6 | 360.2 | 5.89x | - |
| distinct_users_by_service | 10 | 10 | 23.6 | 907.1 | 26.1 | 1,385.9 | 38x | - |
| error_count_by_service | 10 | 10 | 1.0 | 100.6 | 2.2 | 192.6 | 98x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.6 | 17.1 | 9.4 | 25.4 | 6.64x | - |
| service_errors_newest_100 | 10 | 10 | 10.2 | 32.2 | 50.3 | 125.6 | 3.16x | - |
| service_30m_newest_100 | 10 | 10 | 2.2 | 17.7 | 5.9 | 31.2 | 8.07x | - |
| pod_newest_100 | 10 | 10 | 4.8 | 27.9 | 16.4 | 136.9 | 5.77x | - |
| rare_attribute_newest_100 | 10 | 10 | 19.9 | 184.8 | 90.4 | 345.0 | 9.30x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.4 | 51.2 | 9.6 | 266.9 | 15x | - |
| rare_phrase | 10 | 10 | 24.4 | 43.2 | 140.6 | 90.9 | 1.77x | - |
| rare_token | 10 | 10 | 10.2 | 40.7 | 58.1 | 76.0 | 4.00x | - |
| request_id | 10 | 10 | 6.1 | 22.7 | 24.8 | 54.5 | 3.69x | - |
| count_common_substring | 10 | 10 | 142.6 | 1,293.8 | 231.1 | 2,507.2 | 9.07x | - |
| spans_by_trace_id | 10 | 10 | 1.7 | 40.9 | 13.6 | 114.8 | 24x | - |
| trace_endpoint | 10 | 10 | 2.7 | 57.1 | 9.5 | 127.0 | 21x | - |
| count_by_service_minute_1h | 10 | 10 | 0.9 | 13.0 | 7.0 | 26.1 | 14x | - |
| count_by_service_minute_all | 10 | 10 | 26.7 | 324.2 | 86.3 | 664.4 | 12x | - |
| count_by_severity | 10 | 10 | 2.0 | 257.7 | 10.2 | 381.2 | 131x | - |
| span_duration_by_service | 10 | 10 | 38.3 | 302.7 | 112.2 | 503.3 | 7.90x | - |
| distinct_users_by_service | 10 | 10 | 30.2 | 1,400.2 | 83.5 | 2,109.4 | 46x | - |
| error_count_by_service | 10 | 10 | 1.3 | 109.0 | 9.4 | 199.5 | 81x | - |
