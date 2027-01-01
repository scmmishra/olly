# Olly and ClickHouse, profile stock: ccx23-100m-iter5

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-iter5, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1. Result `olly-ccx23-100m-iter5`, commit 16c6b91, started 2027-01-01T14:53:32+0000.
- ClickHouse 26.12.13.5, profile `stock`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `stock-ccx23-100m-run3`, started 2026-12-31T23:34:11+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 701,707 | 121,323 | 5.78x | 4.961 | 33.502 | 15% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, stock schema | 701,707 | 233,096 | 3.01x | 4.961 | 17.297 | 29% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,101,376 | 126,126 | 8.73x | 2.836 | 32.398 | 9% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, stock schema | 1,101,376 | 238,472 | 4.62x | 2.836 | 16.795 | 17% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 12 s, ClickHouse 40 s. traces: Olly 3 s, ClickHouse 37 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,551 | 10,071 | 35.51 | 100.71 | 35% |
| logs and spans | 6,470 | 19,305 | 32.35 | 96.52 | 34% |
| spans | 2,918 | 9,234 | 29.18 | 92.34 | 32% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 39,958 MB. Without its secondary indexes ClickHouse uses 12,427 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.0 | 203.4 | 68x | pass |
| service_errors_newest_100 | cold | 10.4 | 201.5 | 19x | pass |
| service_30m_newest_100 | cold | 3.1 | 172.3 | 56x | pass |
| pod_newest_100 | cold | 5.1 | 204.3 | 40x | pass |
| rare_attribute_newest_100 | cold | 18.6 | 385.0 | 21x | pass |
| service_newest_100 | hot | 1.3 | 23.2 | 17x | pass |
| service_errors_newest_100 | hot | 4.7 | 28.0 | 5.93x | **FAIL** |
| service_30m_newest_100 | hot | 2.9 | 14.7 | 4.98x | **FAIL** |
| pod_newest_100 | hot | 2.4 | 20.7 | 8.50x | **FAIL** |
| rare_attribute_newest_100 | hot | 8.5 | 165.5 | 20x | pass |
| service_newest_100 | under load, common rate | 3.2 | 86.3 | 27x | pass |
| service_errors_newest_100 | under load, common rate | 5.8 | 96.0 | 17x | pass |
| service_30m_newest_100 | under load, common rate | 3.7 | 29.0 | 7.76x | **FAIL** |
| pod_newest_100 | under load, common rate | 6.2 | 135.6 | 22x | pass |
| rare_attribute_newest_100 | under load, common rate | 17.0 | 3,599.5 | 212x | pass |
| service_newest_100 | under load, half of own peak | 6.2 | 90.7 | 15x | pass |
| service_errors_newest_100 | under load, half of own peak | 14.1 | 97.1 | 6.88x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 4.2 | 32.9 | 7.88x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 8.7 | 224.2 | 26x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 28.1 | 3,220.4 | 115x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 3.9 | 286.7 | 74x | pass |
| rare_phrase | cold | 69.3 | 520.2 | 7.51x | pass |
| rare_token | cold | 57.9 | 543.3 | 9.39x | pass |
| request_id | cold | 4.5 | 190.8 | 43x | pass |
| count_common_substring | cold | 1,357.9 | 6,709.5 | 4.94x | pass |
| substring_in_token_newest_100 | hot | 1.7 | 96.6 | 58x | pass |
| rare_phrase | hot | 37.7 | 194.2 | 5.15x | pass |
| rare_token | hot | 25.1 | 201.7 | 8.04x | pass |
| request_id | hot | 3.6 | 34.8 | 9.73x | pass |
| count_common_substring | hot | 825.6 | 5,245.2 | 6.35x | pass |
| substring_in_token_newest_100 | under load, common rate | 3.1 | 1,092.3 | 358x | pass |
| rare_phrase | under load, common rate | 65.2 | 887.8 | 14x | pass |
| rare_token | under load, common rate | 47.3 | 802.9 | 17x | pass |
| request_id | under load, common rate | 2.5 | 115.7 | 45x | pass |
| count_common_substring | under load, common rate | 983.0 | 23,740.5 | 24x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 6.2 | 1,697.2 | 273x | pass |
| rare_phrase | under load, half of own peak | 89.1 | 993.1 | 11x | pass |
| rare_token | under load, half of own peak | 66.5 | 1,133.8 | 17x | pass |
| request_id | under load, half of own peak | 3.9 | 141.3 | 37x | pass |
| count_common_substring | under load, half of own peak | 1,565.6 | 29,675.6 | 19x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 3.9 | 223.4 | 57x | pass |
| trace_endpoint | cold | 7.6 | 233.0 | 31x | pass |
| spans_by_trace_id | hot | 4.4 | 35.7 | 8.15x | pass |
| trace_endpoint | hot | 3.5 | 49.1 | 14x | pass |
| spans_by_trace_id | under load, common rate | 2.1 | 180.5 | 85x | pass |
| trace_endpoint | under load, common rate | 2.7 | 200.0 | 73x | pass |
| spans_by_trace_id | under load, half of own peak | 5.8 | 215.5 | 37x | pass |
| trace_endpoint | under load, half of own peak | 6.3 | 301.6 | 48x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.3 | 204.2 | 160x | pass |
| count_by_service_minute_all | cold | 22.4 | 1,406.3 | 63x | pass |
| count_by_severity | cold | 4.8 | 1,011.0 | 210x | pass |
| span_duration_by_service | cold | 470.2 | 1,301.3 | 2.77x | pass |
| distinct_users_by_service | cold | 302.6 | 5,038.1 | 17x | pass |
| error_count_by_service | cold | 1.0 | 757.3 | 723x | pass |
| count_by_service_minute_1h | hot | 0.9 | 23.2 | 26x | pass |
| count_by_service_minute_all | hot | 4.7 | 1,142.9 | 241x | pass |
| count_by_severity | hot | 0.5 | 685.4 | 1,318x | pass |
| span_duration_by_service | hot | 252.7 | 859.7 | 3.40x | pass |
| distinct_users_by_service | hot | 112.5 | 4,306.1 | 38x | pass |
| error_count_by_service | hot | 0.5 | 543.1 | 1,181x | pass |
| count_by_service_minute_1h | under load, common rate | 0.7 | 165.6 | 242x | pass |
| count_by_service_minute_all | under load, common rate | 9.4 | 5,838.8 | 621x | pass |
| count_by_severity | under load, common rate | 0.7 | 3,822.9 | 5,622x | pass |
| span_duration_by_service | under load, common rate | 379.6 | 4,461.0 | 12x | pass |
| distinct_users_by_service | under load, common rate | 161.7 | 19,308.6 | 119x | pass |
| error_count_by_service | under load, common rate | 0.6 | 2,746.8 | 4,609x | pass |
| count_by_service_minute_1h | under load, half of own peak | 3.3 | 174.0 | 52x | pass |
| count_by_service_minute_all | under load, half of own peak | 27.7 | 6,492.4 | 234x | pass |
| count_by_severity | under load, half of own peak | 4.7 | 4,593.8 | 976x | pass |
| span_duration_by_service | under load, half of own peak | 588.1 | 6,311.4 | 11x | pass |
| distinct_users_by_service | under load, half of own peak | 317.4 | 31,498.2 | 99x | pass |
| error_count_by_service | under load, half of own peak | 4.0 | 3,251.3 | 805x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 647 | 8,807 | 587 | 6,999 | 7% |
| load_logs | 1,019 | 7,640 | 947 | 6,277 | 13% |
| cold | 309 | 900 | 195 | 816 | 34% |
| hot | 413 | 1,135 | 407 | 980 | 36% |
| under load, common rate | 886 | 2,697 | 830 | 1,953 | 33% |
| under load, half of own peak | 1,217 | 3,080 | 1,093 | 2,110 | 40% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 5.15x | 3.01x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 35% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 34% | - | - | pass |
| 3C recent triage | hot | 10x faster | 9.68x | 4.98x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 28x | 7.76x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 19x | 6.88x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 17x | 4.98x | 9 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 16x | 4.94x | 5 of 5 | pass |
| 3D full-text search | under load, common rate | 3x faster | 39x | 14x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 32x | 11x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 27x | 4.94x | 15 of 15 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 11x | 8.15x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 79x | 73x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 42x | 37x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 33x | 8.15x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 104x | 3.40x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 420x | 12x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 147x | 11x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 186x | 3.40x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 33% | - | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 40% | - | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 36x | 19x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 11x | 5.15x | 5 of 5 | pass |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 42x | 31x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 64x | 2.77x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 34% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 36% | - | - | pass |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,000 | 67,995,000 | 581 | 100,000,000 | 167,995,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,992 | 132,601,743 | 1,143 | 100,000,000 | 232,601,743 | 100,000,000 |
| under load, half of own peak | Olly | 364,887 | 364,868 | 215,560,000 | 581 | 100,000,000 | 315,560,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 121,209 | 121,110 | 167,501,818 | 1,371 | 100,000,000 | 267,501,818 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.1 | 177.4 | 3.0 | 203.4 | 83x | - |
| service_errors_newest_100 | 10 | 10 | 4.2 | 173.3 | 10.4 | 201.5 | 41x | - |
| service_30m_newest_100 | 10 | 10 | 2.6 | 125.2 | 3.1 | 172.3 | 47x | - |
| pod_newest_100 | 10 | 10 | 4.2 | 166.0 | 5.1 | 204.3 | 39x | - |
| rare_attribute_newest_100 | 10 | 10 | 14.4 | 337.3 | 18.6 | 385.0 | 23x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.6 | 263.8 | 3.9 | 286.7 | 74x | - |
| rare_phrase | 10 | 10 | 59.6 | 487.5 | 69.3 | 520.2 | 8.18x | - |
| rare_token | 10 | 10 | 45.7 | 509.9 | 57.9 | 543.3 | 11x | - |
| request_id | 10 | 10 | 3.8 | 167.8 | 4.5 | 190.8 | 45x | - |
| count_common_substring | 10 | 10 | 1,160.5 | 6,648.2 | 1,357.9 | 6,709.5 | 5.73x | - |
| spans_by_trace_id | 10 | 10 | 3.7 | 199.9 | 3.9 | 223.4 | 54x | - |
| trace_endpoint | 10 | 10 | 4.1 | 217.3 | 7.6 | 233.0 | 53x | - |
| count_by_service_minute_1h | 10 | 10 | 1.2 | 179.3 | 1.3 | 204.2 | 148x | - |
| count_by_service_minute_all | 10 | 10 | 18.1 | 1,383.9 | 22.4 | 1,406.3 | 76x | - |
| count_by_severity | 10 | 10 | 1.0 | 955.3 | 4.8 | 1,011.0 | 996x | - |
| span_duration_by_service | 10 | 10 | 449.6 | 1,236.4 | 470.2 | 1,301.3 | 2.75x | - |
| distinct_users_by_service | 10 | 10 | 290.2 | 4,997.4 | 302.6 | 5,038.1 | 17x | - |
| error_count_by_service | 10 | 10 | 1.0 | 727.6 | 1.0 | 757.3 | 733x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 18.3 | 1.3 | 23.2 | 21x | - |
| service_errors_newest_100 | 30 | 30 | 1.9 | 20.5 | 4.7 | 28.0 | 11x | - |
| service_30m_newest_100 | 30 | 30 | 1.8 | 10.5 | 2.9 | 14.7 | 5.86x | - |
| pod_newest_100 | 30 | 30 | 1.6 | 15.9 | 2.4 | 20.7 | 9.75x | - |
| rare_attribute_newest_100 | 30 | 30 | 7.2 | 134.8 | 8.5 | 165.5 | 19x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.5 | 85.6 | 1.7 | 96.6 | 58x | - |
| rare_phrase | 30 | 30 | 30.4 | 171.4 | 37.7 | 194.2 | 5.64x | - |
| rare_token | 30 | 30 | 21.5 | 184.9 | 25.1 | 201.7 | 8.61x | - |
| request_id | 30 | 30 | 3.1 | 29.3 | 3.6 | 34.8 | 9.58x | - |
| count_common_substring | 30 | 30 | 659.2 | 5,083.8 | 825.6 | 5,245.2 | 7.71x | - |
| spans_by_trace_id | 30 | 30 | 3.2 | 31.8 | 4.4 | 35.7 | 9.90x | - |
| trace_endpoint | 30 | 30 | 3.1 | 38.5 | 3.5 | 49.1 | 13x | - |
| count_by_service_minute_1h | 30 | 30 | 0.7 | 22.2 | 0.9 | 23.2 | 32x | - |
| count_by_service_minute_all | 30 | 30 | 4.2 | 1,092.8 | 4.7 | 1,142.9 | 261x | - |
| count_by_severity | 30 | 30 | 0.4 | 654.1 | 0.5 | 685.4 | 1,648x | - |
| span_duration_by_service | 30 | 30 | 249.1 | 821.9 | 252.7 | 859.7 | 3.30x | - |
| distinct_users_by_service | 30 | 30 | 107.9 | 4,120.5 | 112.5 | 4,306.1 | 38x | - |
| error_count_by_service | 30 | 30 | 0.4 | 427.4 | 0.5 | 543.1 | 1,071x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.2 | 36.9 | 3.2 | 86.3 | 31x | - |
| service_errors_newest_100 | 30 | 30 | 1.7 | 45.8 | 5.8 | 96.0 | 27x | - |
| service_30m_newest_100 | 30 | 30 | 0.9 | 16.3 | 3.7 | 29.0 | 17x | - |
| pod_newest_100 | 30 | 30 | 1.8 | 30.2 | 6.2 | 135.6 | 17x | - |
| rare_attribute_newest_100 | 30 | 30 | 8.4 | 268.9 | 17.0 | 3,599.5 | 32x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.6 | 109.0 | 3.1 | 1,092.3 | 66x | - |
| rare_phrase | 30 | 30 | 31.1 | 317.4 | 65.2 | 887.8 | 10x | - |
| rare_token | 30 | 30 | 24.0 | 340.9 | 47.3 | 802.9 | 14x | - |
| request_id | 30 | 30 | 1.3 | 51.4 | 2.5 | 115.7 | 39x | - |
| count_common_substring | 30 | 30 | 723.2 | 12,753.6 | 983.0 | 23,740.5 | 18x | - |
| spans_by_trace_id | 30 | 30 | 1.3 | 81.6 | 2.1 | 180.5 | 64x | - |
| trace_endpoint | 30 | 30 | 1.4 | 98.3 | 2.7 | 200.0 | 72x | - |
| count_by_service_minute_1h | 30 | 30 | 0.5 | 51.1 | 0.7 | 165.6 | 112x | - |
| count_by_service_minute_all | 30 | 30 | 5.2 | 2,716.9 | 9.4 | 5,838.8 | 518x | - |
| count_by_severity | 30 | 30 | 0.4 | 2,003.9 | 0.7 | 3,822.9 | 4,554x | - |
| span_duration_by_service | 30 | 30 | 270.7 | 1,837.6 | 379.6 | 4,461.0 | 6.79x | - |
| distinct_users_by_service | 30 | 30 | 119.3 | 10,842.2 | 161.7 | 19,308.6 | 91x | - |
| error_count_by_service | 30 | 30 | 0.4 | 1,104.7 | 0.6 | 2,746.8 | 2,612x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.4 | 40.8 | 6.2 | 90.7 | 30x | - |
| service_errors_newest_100 | 30 | 30 | 2.3 | 48.9 | 14.1 | 97.1 | 21x | - |
| service_30m_newest_100 | 30 | 30 | 1.3 | 16.5 | 4.2 | 32.9 | 13x | - |
| pod_newest_100 | 30 | 30 | 2.1 | 31.8 | 8.7 | 224.2 | 15x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.4 | 257.9 | 28.1 | 3,220.4 | 28x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.8 | 116.7 | 6.2 | 1,697.2 | 64x | - |
| rare_phrase | 30 | 30 | 44.7 | 361.3 | 89.1 | 993.1 | 8.08x | - |
| rare_token | 30 | 30 | 31.3 | 472.0 | 66.5 | 1,133.8 | 15x | - |
| request_id | 30 | 30 | 1.6 | 62.2 | 3.9 | 141.3 | 39x | - |
| count_common_substring | 30 | 30 | 1,102.1 | 16,059.4 | 1,565.6 | 29,675.6 | 15x | - |
| spans_by_trace_id | 30 | 30 | 2.0 | 94.1 | 5.8 | 215.5 | 48x | - |
| trace_endpoint | 30 | 30 | 2.1 | 117.0 | 6.3 | 301.6 | 56x | - |
| count_by_service_minute_1h | 30 | 30 | 0.8 | 66.0 | 3.3 | 174.0 | 79x | - |
| count_by_service_minute_all | 30 | 30 | 10.1 | 2,851.0 | 27.7 | 6,492.4 | 283x | - |
| count_by_severity | 30 | 30 | 0.7 | 2,065.5 | 4.7 | 4,593.8 | 2,765x | - |
| span_duration_by_service | 30 | 30 | 496.4 | 2,073.6 | 588.1 | 6,311.4 | 4.18x | - |
| distinct_users_by_service | 30 | 30 | 237.5 | 12,429.8 | 317.4 | 31,498.2 | 52x | - |
| error_count_by_service | 30 | 30 | 0.6 | 1,368.7 | 4.0 | 3,251.3 | 2,162x | - |
