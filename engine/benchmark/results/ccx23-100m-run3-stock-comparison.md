# Olly and ClickHouse, profile stock: ccx23-100m-run3

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. The rows are identical in all runs.

- Olly Engine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `olly-ccx23-100m-run3`, commit 56803a1, started 2026-12-31T23:05:22+0000.
- ClickHouse 26.12.13.5, profile `stock`: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04. Result `stock-ccx23-100m-run3`, started 2026-12-31T23:34:11+0000.
- Each run had a machine of its own, all of the same type. A small difference can come from the machines.
- See README.md for the method and the known differences in fairness.

## 3A ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector, stock schema (the exporter cannot write another) | 725,116 | 121,323 | 5.98x | 4.673 | 33.502 | 14% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert, stock schema | 725,116 | 233,096 | 3.11x | 4.673 | 17.297 | 27% | 1.2x rows/s | pass |
| traces | OTLP through the collector, stock schema (the exporter cannot write another) | 1,051,139 | 126,126 | 8.33x | 3.035 | 32.398 | 9% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert, stock schema | 1,051,139 | 238,472 | 4.41x | 3.035 | 16.795 | 18% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse does not sync an insert to disk, which is its default. CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.

Time to flush and merge after the load: logs: Olly 4 s, ClickHouse 40 s. traces: Olly 3 s, ClickHouse 37 s.

## 3B disk

Target: at most 50% of ClickHouse. The spec names structured log corpora, so the logs count alone, and also with the spans.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse |
|---|---|---|---|---|---|
| logs | 3,406 | 10,071 | 34.06 | 100.71 | 34% |
| logs and spans | 6,468 | 19,305 | 32.34 | 96.52 | 34% |
| spans | 3,061 | 9,234 | 30.61 | 92.34 | 33% |

Olly: the segment files of a signal, and for both signals its whole data folder. ClickHouse: the active parts of the data tables. `du` of its whole data folder, with the system tables, gives 39,958 MB. Without its secondary indexes ClickHouse uses 12,427 MB.

## 3C recent triage

Target: 10x faster, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | cold | 3.6 | 203.4 | 56x | pass |
| service_errors_newest_100 | cold | 12.7 | 201.5 | 16x | pass |
| service_30m_newest_100 | cold | 4.1 | 172.3 | 42x | pass |
| pod_newest_100 | cold | 6.4 | 204.3 | 32x | pass |
| rare_attribute_newest_100 | cold | 17.8 | 385.0 | 22x | pass |
| service_newest_100 | hot | 1.7 | 23.2 | 13x | pass |
| service_errors_newest_100 | hot | 6.0 | 28.0 | 4.66x | **FAIL** |
| service_30m_newest_100 | hot | 3.1 | 14.7 | 4.68x | **FAIL** |
| pod_newest_100 | hot | 2.9 | 20.7 | 7.09x | **FAIL** |
| rare_attribute_newest_100 | hot | 11.7 | 165.5 | 14x | pass |
| service_newest_100 | under load, common rate | 3.2 | 86.3 | 27x | pass |
| service_errors_newest_100 | under load, common rate | 14.0 | 96.0 | 6.84x | **FAIL** |
| service_30m_newest_100 | under load, common rate | 3.7 | 29.0 | 7.80x | **FAIL** |
| pod_newest_100 | under load, common rate | 10.3 | 135.6 | 13x | pass |
| rare_attribute_newest_100 | under load, common rate | 19.6 | 3,599.5 | 184x | pass |
| service_newest_100 | under load, half of own peak | 6.6 | 90.7 | 14x | pass |
| service_errors_newest_100 | under load, half of own peak | 16.0 | 97.1 | 6.07x | **FAIL** |
| service_30m_newest_100 | under load, half of own peak | 6.9 | 32.9 | 4.75x | **FAIL** |
| pod_newest_100 | under load, half of own peak | 11.9 | 224.2 | 19x | pass |
| rare_attribute_newest_100 | under load, half of own peak | 62.5 | 3,220.4 | 51x | pass |

## 3D full-text search

Target: 3x faster, at p95. The states that count: cold, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 10.4 | 286.7 | 27x | pass |
| rare_phrase | cold | 472.3 | 520.2 | 1.10x | **FAIL** |
| rare_token | cold | 327.8 | 543.3 | 1.66x | **FAIL** |
| request_id | cold | 294.8 | 190.8 | 0.65x | **FAIL** |
| count_common_substring | cold | 1,692.6 | 6,709.5 | 3.96x | pass |
| substring_in_token_newest_100 | hot | 2.6 | 96.6 | 37x | pass |
| rare_phrase | hot | 229.8 | 194.2 | 0.85x | **FAIL** |
| rare_token | hot | 64.7 | 201.7 | 3.12x | pass |
| request_id | hot | 50.1 | 34.8 | 0.69x | **FAIL** |
| count_common_substring | hot | 916.8 | 5,245.2 | 5.72x | pass |
| substring_in_token_newest_100 | under load, common rate | 4.0 | 1,092.3 | 272x | pass |
| rare_phrase | under load, common rate | 246.8 | 887.8 | 3.60x | pass |
| rare_token | under load, common rate | 104.6 | 802.9 | 7.67x | pass |
| request_id | under load, common rate | 69.2 | 115.7 | 1.67x | **FAIL** |
| count_common_substring | under load, common rate | 1,256.3 | 23,740.5 | 19x | pass |
| substring_in_token_newest_100 | under load, half of own peak | 8.4 | 1,697.2 | 202x | pass |
| rare_phrase | under load, half of own peak | 497.5 | 993.1 | 2.00x | **FAIL** |
| rare_token | under load, half of own peak | 242.9 | 1,133.8 | 4.67x | pass |
| request_id | under load, half of own peak | 188.0 | 141.3 | 0.75x | **FAIL** |
| count_common_substring | under load, half of own peak | 1,948.7 | 29,675.6 | 15x | pass |

## 3E trace lookup

Target: 5x faster, and Olly below 20 ms, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | cold | 31.7 | 223.4 | 7.05x | **FAIL** |
| trace_endpoint | cold | 29.0 | 233.0 | 8.04x | **FAIL** |
| spans_by_trace_id | hot | 4.1 | 35.7 | 8.68x | pass |
| trace_endpoint | hot | 4.4 | 49.1 | 11x | pass |
| spans_by_trace_id | under load, common rate | 9.4 | 180.5 | 19x | pass |
| trace_endpoint | under load, common rate | 10.8 | 200.0 | 19x | pass |
| spans_by_trace_id | under load, half of own peak | 15.3 | 215.5 | 14x | pass |
| trace_endpoint | under load, half of own peak | 26.2 | 301.6 | 12x | **FAIL** |

## 3F aggregation

Target: at least 0.85x the speed, at p95. The states that count: hot, under load, common rate, under load, half of own peak.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | cold | 1.8 | 204.2 | 115x | pass |
| count_by_service_minute_all | cold | 44.8 | 1,406.3 | 31x | pass |
| count_by_severity | cold | 7.1 | 1,011.0 | 143x | pass |
| span_duration_by_service | cold | 476.3 | 1,301.3 | 2.73x | pass |
| distinct_users_by_service | cold | 304.9 | 5,038.1 | 17x | pass |
| error_count_by_service | cold | 7.0 | 757.3 | 109x | pass |
| count_by_service_minute_1h | hot | 1.1 | 23.2 | 20x | pass |
| count_by_service_minute_all | hot | 23.6 | 1,142.9 | 49x | pass |
| count_by_severity | hot | 7.3 | 685.4 | 93x | pass |
| span_duration_by_service | hot | 247.1 | 859.7 | 3.48x | pass |
| distinct_users_by_service | hot | 112.6 | 4,306.1 | 38x | pass |
| error_count_by_service | hot | 7.1 | 543.1 | 76x | pass |
| count_by_service_minute_1h | under load, common rate | 1.5 | 165.6 | 109x | pass |
| count_by_service_minute_all | under load, common rate | 92.2 | 5,838.8 | 63x | pass |
| count_by_severity | under load, common rate | 28.9 | 3,822.9 | 132x | pass |
| span_duration_by_service | under load, common rate | 383.7 | 4,461.0 | 12x | pass |
| distinct_users_by_service | under load, common rate | 282.2 | 19,308.6 | 68x | pass |
| error_count_by_service | under load, common rate | 27.3 | 2,746.8 | 101x | pass |
| count_by_service_minute_1h | under load, half of own peak | 6.4 | 174.0 | 27x | pass |
| count_by_service_minute_all | under load, half of own peak | 158.3 | 6,492.4 | 41x | pass |
| count_by_severity | under load, half of own peak | 65.1 | 4,593.8 | 71x | pass |
| span_duration_by_service | under load, half of own peak | 611.1 | 6,311.4 | 10x | pass |
| distinct_users_by_service | under load, half of own peak | 445.5 | 31,498.2 | 71x | pass |
| error_count_by_service | under load, half of own peak | 75.2 | 3,251.3 | 43x | pass |

## 3G memory

Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.

| phase | Olly highest RSS MB | ClickHouse highest RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, highest |
|---|---|---|---|---|---|
| load_traces | 726 | 8,807 | 629 | 6,999 | 8% |
| load_logs | 1,022 | 7,640 | 964 | 6,277 | 13% |
| cold | 794 | 900 | 260 | 816 | 88% |
| hot | 989 | 1,135 | 969 | 980 | 87% |
| under load, common rate | 1,436 | 2,697 | 1,365 | 1,953 | 53% |
| under load, half of own peak | 1,780 | 3,080 | 1,680 | 2,110 | 58% |

## Gate 3

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3A ingest | load | 2.5x the collector path (or 40% of its CPU), 1.2x direct insert | 5.11x | 3.11x | 4 of 4 | pass |
| 3B disk | logs | at most 50% of ClickHouse | 34% | - | - | pass |
| 3B disk | logs and spans | at most 50% of ClickHouse | 34% | - | - | pass |
| 3C recent triage | hot | 10x faster | 7.81x | 4.66x | 2 of 5 | **FAIL** |
| 3C recent triage | under load, common rate | 10x faster | 20x | 6.84x | 3 of 5 | **FAIL** |
| 3C recent triage | under load, half of own peak | 10x faster | 13x | 4.75x | 3 of 5 | **FAIL** |
| 3C recent triage | **all that count** | 10x faster | 13x | 4.66x | 8 of 15 | **FAIL** |
| 3D full-text search | cold | 3x faster | 2.64x | 0.65x | 2 of 5 | **FAIL** |
| 3D full-text search | under load, common rate | 3x faster | 12x | 1.67x | 4 of 5 | **FAIL** |
| 3D full-text search | under load, half of own peak | 3x faster | 7.36x | 0.75x | 3 of 5 | **FAIL** |
| 3D full-text search | **all that count** | 3x faster | 6.14x | 0.65x | 9 of 15 | **FAIL** |
| 3E trace lookup | hot | 5x faster, and Olly below 20 ms | 9.84x | 8.68x | 2 of 2 | pass |
| 3E trace lookup | under load, common rate | 5x faster, and Olly below 20 ms | 19x | 19x | 2 of 2 | pass |
| 3E trace lookup | under load, half of own peak | 5x faster, and Olly below 20 ms | 13x | 12x | 1 of 2 | **FAIL** |
| 3E trace lookup | **all that count** | 5x faster, and Olly below 20 ms | 13x | 8.68x | 5 of 6 | **FAIL** |
| 3F aggregation | hot | at least 0.85x the speed | 31x | 3.48x | 6 of 6 | pass |
| 3F aggregation | under load, common rate | at least 0.85x the speed | 65x | 12x | 6 of 6 | pass |
| 3F aggregation | under load, half of own peak | at least 0.85x the speed | 37x | 10x | 6 of 6 | pass |
| 3F aggregation | **all that count** | at least 0.85x the speed | 42x | 3.48x | 18 of 18 | pass |
| 3G memory | under load, common rate | at most 50% of the highest RSS | 53% | - | - | **FAIL** |
| 3G memory | under load, half of own peak | at most 50% of the highest RSS | 58% | - | - | **FAIL** |

The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.

The other states, for information:

| item | state | target | measured (geometric mean) | lowest | passed | result |
|---|---|---|---|---|---|---|
| 3C recent triage | cold | 10x faster | 30x | 16x | 5 of 5 | pass |
| 3D full-text search | hot | 3x faster | 3.29x | 0.69x | 3 of 5 | **FAIL** |
| 3E trace lookup | cold | 5x faster, and Olly below 20 ms | 7.53x | 7.05x | 0 of 2 | **FAIL** |
| 3F aggregation | cold | at least 0.85x the speed | 37x | 2.73x | 6 of 6 | pass |
| 3G memory | cold | at most 50% of the highest RSS | 88% | - | - | **FAIL** |
| 3G memory | hot | at most 50% of the highest RSS | 87% | - | - | **FAIL** |

## Background load

| state | engine | rows/s wanted | rows/s reached | rows added | seconds of queries | logs held at the start | logs held at the end | logs in the queried range |
|---|---|---|---|---|---|---|---|---|
| under load, common rate | Olly | 115,000 | 115,000 | 68,050,000 | 582 | 100,000,000 | 168,050,000 | 100,000,000 |
| under load, common rate | ClickHouse | 115,000 | 114,992 | 132,601,743 | 1,143 | 100,000,000 | 232,601,743 | 100,000,000 |
| under load, half of own peak | Olly | 377,060 | 377,060 | 222,940,000 | 581 | 100,000,000 | 322,940,000 | 100,000,000 |
| under load, half of own peak | ClickHouse | 121,209 | 121,110 | 167,501,818 | 1,371 | 100,000,000 | 267,501,818 | 100,000,000 |

## Every query, in ms

O is Olly and C is ClickHouse. With fewer than 20 samples, as in the cold state, the p95 is the slowest one.

### cold

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 3.1 | 177.4 | 3.6 | 203.4 | 57x | - |
| service_errors_newest_100 | 10 | 10 | 5.0 | 173.3 | 12.7 | 201.5 | 35x | - |
| service_30m_newest_100 | 10 | 10 | 3.4 | 125.2 | 4.1 | 172.3 | 36x | - |
| pod_newest_100 | 10 | 10 | 5.1 | 166.0 | 6.4 | 204.3 | 32x | - |
| rare_attribute_newest_100 | 10 | 10 | 16.7 | 337.3 | 17.8 | 385.0 | 20x | - |
| substring_in_token_newest_100 | 10 | 10 | 9.5 | 263.8 | 10.4 | 286.7 | 28x | - |
| rare_phrase | 10 | 10 | 305.6 | 487.5 | 472.3 | 520.2 | 1.60x | - |
| rare_token | 10 | 10 | 319.6 | 509.9 | 327.8 | 543.3 | 1.60x | - |
| request_id | 10 | 10 | 276.1 | 167.8 | 294.8 | 190.8 | 0.61x | - |
| count_common_substring | 10 | 10 | 1,542.1 | 6,648.2 | 1,692.6 | 6,709.5 | 4.31x | - |
| spans_by_trace_id | 10 | 10 | 21.9 | 199.9 | 31.7 | 223.4 | 9.12x | - |
| trace_endpoint | 10 | 10 | 27.0 | 217.3 | 29.0 | 233.0 | 8.06x | - |
| count_by_service_minute_1h | 10 | 10 | 1.7 | 179.3 | 1.8 | 204.2 | 107x | - |
| count_by_service_minute_all | 10 | 10 | 40.0 | 1,383.9 | 44.8 | 1,406.3 | 35x | - |
| count_by_severity | 10 | 10 | 6.9 | 955.3 | 7.1 | 1,011.0 | 137x | - |
| span_duration_by_service | 10 | 10 | 461.6 | 1,236.4 | 476.3 | 1,301.3 | 2.68x | - |
| distinct_users_by_service | 10 | 10 | 298.8 | 4,997.4 | 304.9 | 5,038.1 | 17x | - |
| error_count_by_service | 10 | 10 | 6.8 | 727.6 | 7.0 | 757.3 | 107x | - |

### hot

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.1 | 18.3 | 1.7 | 23.2 | 17x | - |
| service_errors_newest_100 | 30 | 30 | 2.7 | 20.5 | 6.0 | 28.0 | 7.52x | - |
| service_30m_newest_100 | 30 | 30 | 1.7 | 10.5 | 3.1 | 14.7 | 6.32x | - |
| pod_newest_100 | 30 | 30 | 2.0 | 15.9 | 2.9 | 20.7 | 7.93x | - |
| rare_attribute_newest_100 | 30 | 30 | 9.3 | 134.8 | 11.7 | 165.5 | 14x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.2 | 85.6 | 2.6 | 96.6 | 39x | - |
| rare_phrase | 30 | 30 | 63.2 | 171.4 | 229.8 | 194.2 | 2.71x | - |
| rare_token | 30 | 30 | 61.7 | 184.9 | 64.7 | 201.7 | 3.00x | - |
| request_id | 30 | 30 | 35.8 | 29.3 | 50.1 | 34.8 | 0.82x | - |
| count_common_substring | 30 | 30 | 784.5 | 5,083.8 | 916.8 | 5,245.2 | 6.48x | - |
| spans_by_trace_id | 30 | 30 | 3.5 | 31.8 | 4.1 | 35.7 | 9.17x | - |
| trace_endpoint | 30 | 30 | 3.7 | 38.5 | 4.4 | 49.1 | 10x | - |
| count_by_service_minute_1h | 30 | 30 | 1.0 | 22.2 | 1.1 | 23.2 | 23x | - |
| count_by_service_minute_all | 30 | 30 | 20.6 | 1,092.8 | 23.6 | 1,142.9 | 53x | - |
| count_by_severity | 30 | 30 | 6.3 | 654.1 | 7.3 | 685.4 | 103x | - |
| span_duration_by_service | 30 | 30 | 243.7 | 821.9 | 247.1 | 859.7 | 3.37x | - |
| distinct_users_by_service | 30 | 30 | 107.3 | 4,120.5 | 112.6 | 4,306.1 | 38x | - |
| error_count_by_service | 30 | 30 | 6.3 | 427.4 | 7.1 | 543.1 | 68x | - |

### under load, common rate

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.3 | 36.9 | 3.2 | 86.3 | 28x | - |
| service_errors_newest_100 | 30 | 30 | 2.2 | 45.8 | 14.0 | 96.0 | 21x | - |
| service_30m_newest_100 | 30 | 30 | 1.3 | 16.3 | 3.7 | 29.0 | 12x | - |
| pod_newest_100 | 30 | 30 | 2.2 | 30.2 | 10.3 | 135.6 | 13x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.5 | 268.9 | 19.6 | 3,599.5 | 23x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.5 | 109.0 | 4.0 | 1,092.3 | 44x | - |
| rare_phrase | 30 | 30 | 68.2 | 317.4 | 246.8 | 887.8 | 4.65x | - |
| rare_token | 30 | 30 | 68.1 | 340.9 | 104.6 | 802.9 | 5.00x | - |
| request_id | 30 | 30 | 38.0 | 51.4 | 69.2 | 115.7 | 1.35x | - |
| count_common_substring | 30 | 30 | 862.1 | 12,753.6 | 1,256.3 | 23,740.5 | 15x | - |
| spans_by_trace_id | 30 | 30 | 2.7 | 81.6 | 9.4 | 180.5 | 30x | - |
| trace_endpoint | 30 | 30 | 3.2 | 98.3 | 10.8 | 200.0 | 31x | - |
| count_by_service_minute_1h | 30 | 30 | 0.9 | 51.1 | 1.5 | 165.6 | 57x | - |
| count_by_service_minute_all | 30 | 30 | 25.0 | 2,716.9 | 92.2 | 5,838.8 | 109x | - |
| count_by_severity | 30 | 30 | 7.1 | 2,003.9 | 28.9 | 3,822.9 | 283x | - |
| span_duration_by_service | 30 | 30 | 269.1 | 1,837.6 | 383.7 | 4,461.0 | 6.83x | - |
| distinct_users_by_service | 30 | 30 | 118.0 | 10,842.2 | 282.2 | 19,308.6 | 92x | - |
| error_count_by_service | 30 | 30 | 7.7 | 1,104.7 | 27.3 | 2,746.8 | 144x | - |

### under load, half of own peak

| query | samples O | samples C | p50 O | p50 C | p95 O | p95 C | p50, C / O | flaws |
|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 30 | 1.6 | 40.8 | 6.6 | 90.7 | 26x | - |
| service_errors_newest_100 | 30 | 30 | 3.3 | 48.9 | 16.0 | 97.1 | 15x | - |
| service_30m_newest_100 | 30 | 30 | 1.5 | 16.5 | 6.9 | 32.9 | 11x | - |
| pod_newest_100 | 30 | 30 | 3.1 | 31.8 | 11.9 | 224.2 | 10x | - |
| rare_attribute_newest_100 | 30 | 30 | 11.7 | 257.9 | 62.5 | 3,220.4 | 22x | - |
| substring_in_token_newest_100 | 30 | 30 | 2.5 | 116.7 | 8.4 | 1,697.2 | 46x | - |
| rare_phrase | 30 | 30 | 107.9 | 361.3 | 497.5 | 993.1 | 3.35x | - |
| rare_token | 30 | 30 | 88.9 | 472.0 | 242.9 | 1,133.8 | 5.31x | - |
| request_id | 30 | 30 | 52.5 | 62.2 | 188.0 | 141.3 | 1.18x | - |
| count_common_substring | 30 | 30 | 1,509.4 | 16,059.4 | 1,948.7 | 29,675.6 | 11x | - |
| spans_by_trace_id | 30 | 30 | 5.0 | 94.1 | 15.3 | 215.5 | 19x | - |
| trace_endpoint | 30 | 30 | 8.6 | 117.0 | 26.2 | 301.6 | 14x | - |
| count_by_service_minute_1h | 30 | 30 | 1.4 | 66.0 | 6.4 | 174.0 | 47x | - |
| count_by_service_minute_all | 30 | 30 | 53.3 | 2,851.0 | 158.3 | 6,492.4 | 54x | - |
| count_by_severity | 30 | 30 | 14.5 | 2,065.5 | 65.1 | 4,593.8 | 143x | - |
| span_duration_by_service | 30 | 30 | 405.6 | 2,073.6 | 611.1 | 6,311.4 | 5.11x | - |
| distinct_users_by_service | 30 | 30 | 193.9 | 12,429.8 | 445.5 | 31,498.2 | 64x | - |
| error_count_by_service | 30 | 30 | 12.8 | 1,368.7 | 75.2 | 3,251.3 | 107x | - |
