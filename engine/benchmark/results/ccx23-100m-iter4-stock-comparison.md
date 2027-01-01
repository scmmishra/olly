# Olly and ClickHouse, profile stock: ccx23-100m-iter4

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: olly-iter4, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1. Result `olly-ccx23-100m-iter4`, commit f4f20b9, started 2027-01-01T09:32:09+0000.
- ClickHouse 26.12.13.5, profile `stock`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `stock-ccx23-100m-run3`, started 2026-12-31T23:34:11+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 722,142 | 121,323 | 5.95x | 4.805 | 33.502 | 14% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, stock schema | 722,142 | 233,096 | 3.10x | 4.805 | 17.297 | 28% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,032,990 | 126,126 | 8.19x | 3.098 | 32.398 | 10% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, stock schema | 1,032,990 | 238,472 | 4.33x | 3.098 | 16.795 | 18% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 13 s, ClickHouse 40 s. traces: Olly 3 s, ClickHouse 37 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,566 | 10,071 | 35.66 | 100.71 | 35% |
| logs and spans | 6,635 | 19,305 | 33.17 | 96.52 | 34% |
| spans | 3,069 | 9,234 | 30.69 | 92.34 | 33% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 39,958 MB. Without its secondary indexes ClickHouse uses 12,427 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.8 | 203.4 | 54x | pass |
| service_errors_newest_100 | cold | 14.5 | 201.5 | 14x | pass |
| service_30m_newest_100 | cold | 4.6 | 172.3 | 37x | pass |
| pod_newest_100 | cold | 6.2 | 204.3 | 33x | pass |
| rare_attribute_newest_100 | cold | 17.7 | 385.0 | 22x | pass |
| service_newest_100 | hot | 1.6 | 23.2 | 15x | pass |
| service_errors_newest_100 | hot | 6.2 | 28.0 | 4.51x | **FAIL** |
| service_30m_newest_100 | hot | 3.6 | 14.7 | 4.13x | **FAIL** |
| pod_newest_100 | hot | 2.8 | 20.7 | 7.39x | **FAIL** |
| rare_attribute_newest_100 | hot | 9.6 | 165.5 | 17x | pass |
| service_newest_100 | under load, common rate | 4.7 | 86.3 | 18x | pass |
| service_errors_newest_100 | under load, common rate | 9.6 | 96.0 | 10x | pass |
| service_30m_newest_100 | under load, common rate | 3.9 | 29.0 | 7.47x | **FAIL** |
| pod_newest_100 | under load, common rate | 4.3 | 135.6 | 32x | pass |
| rare_attribute_newest_100 | under load, common rate | 16.6 | 3,599.5 | 216x | pass |
| service_newest_100 | under load, half of own peak | 8.0 | 90.7 | 11x | pass |
| service_errors_newest_100 | under load, half of own peak | 25.3 | 97.1 | 3.84x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 5.4 | 32.9 | 6.12x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 12.3 | 224.2 | 18x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 30.5 | 3,220.4 | 105x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 4.6 | 286.7 | 62x | pass |
| rare_phrase | cold | 66.4 | 520.2 | 7.83x | pass |
| rare_token | cold | 82.2 | 543.3 | 6.61x | pass |
| request_id | cold | 5.4 | 190.8 | 36x | pass |
| count_common_substring | cold | 1,569.2 | 6,709.5 | 4.28x | pass |
| substring_in_token_newest_100 | hot | 2.1 | 96.6 | 46x | pass |
| rare_phrase | hot | 39.1 | 194.2 | 4.97x | pass |
| rare_token | hot | 36.2 | 201.7 | 5.58x | pass |
| request_id | hot | 3.3 | 34.8 | 10x | pass |
| count_common_substring | hot | 945.4 | 5,245.2 | 5.55x | pass |
| substring_in_token_newest_100 | under load, common rate | 2.6 | 1,092.3 | 415x | pass |
| rare_phrase | under load, common rate | 63.4 | 887.8 | 14x | pass |
| rare_token | under load, common rate | 60.7 | 802.9 | 13x | pass |
| request_id | under load, common rate | 2.3 | 115.7 | 49x | pass |
| count_common_substring | under load, common rate | 1,154.3 | 23,740.5 | 21x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 3.6 | 1,697.2 | 474x | pass |
| rare_phrase | under load, half of own peak | 90.2 | 993.1 | 11x | pass |
| rare_token | under load, half of own peak | 105.7 | 1,133.8 | 11x | pass |
| request_id | under load, half of own peak | 4.8 | 141.3 | 29x | pass |
| count_common_substring | under load, half of own peak | 2,024.5 | 29,675.6 | 15x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 4.8 | 223.4 | 47x | pass |
| trace_endpoint | cold | 5.9 | 233.0 | 39x | pass |
| spans_by_trace_id | hot | 3.6 | 35.7 | 9.87x | pass |
| trace_endpoint | hot | 3.4 | 49.1 | 14x | pass |
| spans_by_trace_id | under load, common rate | 3.7 | 180.5 | 49x | pass |
| trace_endpoint | under load, common rate | 2.2 | 200.0 | 92x | pass |
| spans_by_trace_id | under load, half of own peak | 4.9 | 215.5 | 44x | pass |
| trace_endpoint | under load, half of own peak | 8.0 | 301.6 | 38x | pass |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.6 | 204.2 | 127x | pass |
| count_by_service_minute_all | cold | 23.1 | 1,406.3 | 61x | pass |
| count_by_severity | cold | 1.3 | 1,011.0 | 804x | pass |
| span_duration_by_service | cold | 504.8 | 1,301.3 | 2.58x | pass |
| distinct_users_by_service | cold | 308.2 | 5,038.1 | 16x | pass |
| error_count_by_service | cold | 1.3 | 757.3 | 596x | pass |
| count_by_service_minute_1h | hot | 0.8 | 23.2 | 30x | pass |
| count_by_service_minute_all | hot | 4.5 | 1,142.9 | 254x | pass |
| count_by_severity | hot | 0.5 | 685.4 | 1,437x | pass |
| span_duration_by_service | hot | 245.8 | 859.7 | 3.50x | pass |
| distinct_users_by_service | hot | 107.2 | 4,306.1 | 40x | pass |
| error_count_by_service | hot | 0.5 | 543.1 | 1,181x | pass |
| count_by_service_minute_1h | under load, common rate | 2.0 | 165.6 | 82x | pass |
| count_by_service_minute_all | under load, common rate | 9.3 | 5,838.8 | 627x | pass |
| count_by_severity | under load, common rate | 0.6 | 3,822.9 | 6,469x | pass |
| span_duration_by_service | under load, common rate | 368.5 | 4,461.0 | 12x | pass |
| distinct_users_by_service | under load, common rate | 205.9 | 19,308.6 | 94x | pass |
| error_count_by_service | under load, common rate | 0.9 | 2,746.8 | 3,015x | pass |
| count_by_service_minute_1h | under load, half of own peak | 5.1 | 174.0 | 34x | pass |
| count_by_service_minute_all | under load, half of own peak | 28.9 | 6,492.4 | 225x | pass |
| count_by_severity | under load, half of own peak | 5.1 | 4,593.8 | 899x | pass |
| span_duration_by_service | under load, half of own peak | 538.3 | 6,311.4 | 12x | pass |
| distinct_users_by_service | under load, half of own peak | 291.7 | 31,498.2 | 108x | pass |
| error_count_by_service | under load, half of own peak | 3.4 | 3,251.3 | 962x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 719 | 8,807 | 635 | 6,999 | 8% |
| load_logs | 995 | 7,640 | 932 | 6,277 | 13% |
| cold | 420 | 900 | 200 | 816 | 47% |
| hot | 687 | 1,135 | 672 | 980 | 61% |
| under load, common rate | 1,185 | 2,697 | 1,093 | 1,953 | 44% |
| under load, half of own peak | 1,438 | 3,080 | 1,302 | 2,110 | 47% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 5.06x | 3.10x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 35% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 34% | - | - | pass |
| 3C recent triage | hot | 10x faster | 8.13x | 4.13x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 25x | 7.47x | 4 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 14x | 3.84x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 14x | 3.84x | 9 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 14x | 4.28x | 5 of 5 | pass |
| 3D full-text search | under load, common rate | 3x faster | 38x | 13x | 5 of 5 | pass |
| 3D full-text search | under load, half of own peak | 3x faster | 30x | 11x | 5 of 5 | pass |
| 3D full-text search | **all that count** | 3x faster | 25x | 4.28x | 15 of 15 | pass |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 12x | 9.87x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 67x | 49x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 41x | 38x | 2 of 2 | pass |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 32x | 9.87x | 6 of 6 | pass |
| 3F aggregation | hot | at least 0.85x the speed | 111x | 3.50x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 323x | 12x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 142x | 12x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 172x | 3.50x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 44% | - | - | pass |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 47% | - | - | pass |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 29x | 14x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 9.41x | 4.97x | 5 of 5 | pass |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 43x | 39x | 2 of 2 | pass |
| 3F aggregation | cold | at least 0.85x the speed | 73x | 2.58x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 47% | - | - | pass |
| 3G memory | hot | at most 50% of the highest RSS | 61% | - | - | **FAIL** |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 114,997 | 68,015,000 | 581 | 100,000,000 | 168,015,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,992 | 132,601,743 | 1,143 | 100,000,000 | 232,601,743 | 100,000,000 |
| under load, half of own peak | Olly | 375,513 | 375,502 | 221,930,000 | 581 | 100,000,000 | 321,930,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 121,209 | 121,110 | 167,501,818 | 1,371 | 100,000,000 | 267,501,818 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 2.7 | 177.4 | 3.8 | 203.4 | 66x | - |
| service_errors_newest_100 | 10 | 10 | 5.3 | 173.3 | 14.5 | 201.5 | 33x | - |
| service_30m_newest_100 | 10 | 10 | 3.4 | 125.2 | 4.6 | 172.3 | 37x | - |
| pod_newest_100 | 10 | 10 | 4.8 | 166.0 | 6.2 | 204.3 | 34x | - |
| rare_attribute_newest_100 | 10 | 10 | 15.8 | 337.3 | 17.7 | 385.0 | 21x | - |
| substring_in_token_newest_100 | 10 | 10 | 3.8 | 263.8 | 4.6 | 286.7 | 69x | - |
| rare_phrase | 10 | 10 | 64.9 | 487.5 | 66.4 | 520.2 | 7.52x | - |
| rare_token | 10 | 10 | 59.0 | 509.9 | 82.2 | 543.3 | 8.64x | - |
| request_id | 10 | 10 | 4.7 | 167.8 | 5.4 | 190.8 | 36x | - |
| count_common_substring | 10 | 10 | 1,392.0 | 6,648.2 | 1,569.2 | 6,709.5 | 4.78x | - |
| spans_by_trace_id | 10 | 10 | 4.1 | 199.9 | 4.8 | 223.4 | 49x | - |
| trace_endpoint | 10 | 10 | 4.4 | 217.3 | 5.9 | 233.0 | 50x | - |
| count_by_service_minute_1h | 10 | 10 | 1.4 | 179.3 | 1.6 | 204.2 | 127x | - |
| count_by_service_minute_all | 10 | 10 | 17.8 | 1,383.9 | 23.1 | 1,406.3 | 78x | - |
| count_by_severity | 10 | 10 | 1.1 | 955.3 | 1.3 | 1,011.0 | 845x | - |
| span_duration_by_service | 10 | 10 | 449.4 | 1,236.4 | 504.8 | 1,301.3 | 2.75x | - |
| distinct_users_by_service | 10 | 10 | 294.5 | 4,997.4 | 308.2 | 5,038.1 | 17x | - |
| error_count_by_service | 10 | 10 | 1.2 | 727.6 | 1.3 | 757.3 | 607x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 0.9 | 18.3 | 1.6 | 23.2 | 20x | - |
| service_errors_newest_100 | 30 | 30 | 2.4 | 20.5 | 6.2 | 28.0 | 8.65x | - |
| service_30m_newest_100 | 30 | 30 | 1.6 | 10.5 | 3.6 | 14.7 | 6.40x | - |
| pod_newest_100 | 30 | 30 | 1.8 | 15.9 | 2.8 | 20.7 | 8.91x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.0 | 134.8 | 9.6 | 165.5 | 15x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.6 | 85.6 | 2.1 | 96.6 | 55x | - |
| rare_phrase | 30 | 30 | 33.9 | 171.4 | 39.1 | 194.2 | 5.06x | - |
| rare_token | 30 | 30 | 34.2 | 184.9 | 36.2 | 201.7 | 5.41x | - |
| request_id | 30 | 30 | 2.8 | 29.3 | 3.3 | 34.8 | 10x | - |
| count_common_substring | 30 | 30 | 821.4 | 5,083.8 | 945.4 | 5,245.2 | 6.19x | - |
| spans_by_trace_id | 30 | 30 | 3.2 | 31.8 | 3.6 | 35.7 | 9.93x | - |
| trace_endpoint | 30 | 30 | 3.0 | 38.5 | 3.4 | 49.1 | 13x | - |
| count_by_service_minute_1h | 30 | 30 | 0.7 | 22.2 | 0.8 | 23.2 | 32x | - |
| count_by_service_minute_all | 30 | 30 | 4.0 | 1,092.8 | 4.5 | 1,142.9 | 271x | - |
| count_by_severity | 30 | 30 | 0.4 | 654.1 | 0.5 | 685.4 | 1,635x | - |
| span_duration_by_service | 30 | 30 | 240.4 | 821.9 | 245.8 | 859.7 | 3.42x | - |
| distinct_users_by_service | 30 | 30 | 103.2 | 4,120.5 | 107.2 | 4,306.1 | 40x | - |
| error_count_by_service | 30 | 30 | 0.4 | 427.4 | 0.5 | 543.1 | 1,079x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.3 | 36.9 | 4.7 | 86.3 | 27x | - |
| service_errors_newest_100 | 30 | 30 | 2.7 | 45.8 | 9.6 | 96.0 | 17x | - |
| service_30m_newest_100 | 30 | 30 | 1.2 | 16.3 | 3.9 | 29.0 | 14x | - |
| pod_newest_100 | 30 | 30 | 2.2 | 30.2 | 4.3 | 135.6 | 14x | - |
| rare_attribute_newest_100 | 30 | 30 | 10.2 | 268.9 | 16.6 | 3,599.5 | 26x | - |
| substring_in_token_newest_100 | 30 | 30 | 1.9 | 109.0 | 2.6 | 1,092.3 | 57x | - |
| rare_phrase | 30 | 30 | 36.5 | 317.4 | 63.4 | 887.8 | 8.69x | - |
| rare_token | 30 | 30 | 38.1 | 340.9 | 60.7 | 802.9 | 8.95x | - |
| request_id | 30 | 30 | 1.5 | 51.4 | 2.3 | 115.7 | 33x | - |
| count_common_substring | 30 | 30 | 922.4 | 12,753.6 | 1,154.3 | 23,740.5 | 14x | - |
| spans_by_trace_id | 30 | 30 | 1.6 | 81.6 | 3.7 | 180.5 | 51x | - |
| trace_endpoint | 30 | 30 | 1.5 | 98.3 | 2.2 | 200.0 | 66x | - |
| count_by_service_minute_1h | 30 | 30 | 0.5 | 51.1 | 2.0 | 165.6 | 98x | - |
| count_by_service_minute_all | 30 | 30 | 4.8 | 2,716.9 | 9.3 | 5,838.8 | 563x | - |
| count_by_severity | 30 | 30 | 0.5 | 2,003.9 | 0.6 | 3,822.9 | 4,149x | - |
| span_duration_by_service | 30 | 30 | 267.5 | 1,837.6 | 368.5 | 4,461.0 | 6.87x | - |
| distinct_users_by_service | 30 | 30 | 116.0 | 10,842.2 | 205.9 | 19,308.6 | 93x | - |
| error_count_by_service | 30 | 30 | 0.5 | 1,104.7 | 0.9 | 2,746.8 | 2,321x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.6 | 40.8 | 8.0 | 90.7 | 25x | - |
| service_errors_newest_100 | 30 | 30 | 2.8 | 48.9 | 25.3 | 97.1 | 18x | - |
| service_30m_newest_100 | 30 | 30 | 1.5 | 16.5 | 5.4 | 32.9 | 11x | - |
| pod_newest_100 | 30 | 30 | 2.8 | 31.8 | 12.3 | 224.2 | 11x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.8 | 257.9 | 30.5 | 3,220.4 | 22x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.0 | 116.7 | 3.6 | 1,697.2 | 59x | - |
| rare_phrase | 30 | 30 | 48.8 | 361.3 | 90.2 | 993.1 | 7.40x | - |
| rare_token | 30 | 30 | 49.7 | 472.0 | 105.7 | 1,133.8 | 9.51x | - |
| request_id | 30 | 30 | 2.4 | 62.2 | 4.8 | 141.3 | 25x | - |
| count_common_substring | 30 | 30 | 1,559.4 | 16,059.4 | 2,024.5 | 29,675.6 | 10x | - |
| spans_by_trace_id | 30 | 30 | 2.5 | 94.1 | 4.9 | 215.5 | 37x | - |
| trace_endpoint | 30 | 30 | 2.5 | 117.0 | 8.0 | 301.6 | 46x | - |
| count_by_service_minute_1h | 30 | 30 | 0.9 | 66.0 | 5.1 | 174.0 | 75x | - |
| count_by_service_minute_all | 30 | 30 | 11.5 | 2,851.0 | 28.9 | 6,492.4 | 249x | - |
| count_by_severity | 30 | 30 | 0.7 | 2,065.5 | 5.1 | 4,593.8 | 3,007x | - |
| span_duration_by_service | 30 | 30 | 496.2 | 2,073.6 | 538.3 | 6,311.4 | 4.18x | - |
| distinct_users_by_service | 30 | 30 | 226.9 | 12,429.8 | 291.7 | 31,498.2 | 55x | - |
| error_count_by_service | 30 | 30 | 0.6 | 1,368.7 | 3.4 | 3,251.3 | 2,266x | - |
