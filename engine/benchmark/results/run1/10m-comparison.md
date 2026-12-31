# Olly and ClickHouse: 10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1.

- Olly Engine ran on this VM: olly-ch, the VM that also ran ClickHouse. Result `olly-10m`, started 2026-12-31T12:11:04+0000.
- ClickHouse 26.12.13.5 ran on this VM: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic. Result `ch-10m`, started 2026-12-31T12:12:09+0000.
- This test ran both engines on one machine, one after the other. The full run uses two machines.
- Both runs used the same start time, so the rows are identical.
- Under load, each engine takes half of its own measured peak insert rate, so the background rates differ. The phase lasts as long as the queries take. It added 4,745,000 logs to Olly and 33,000,000 to ClickHouse, so the slower engine read more rows. For a comparison on equal data, use the hot times.
- See README.md for the known differences in fairness.

## Gate 3

| item | target | measured | result |
|---|---|---|---|
| 3A ingest | 2.5x the collector path (or 40% of its CPU) and 1.2x direct insert | 3.80x, 1.50x, 4.66x, 1.39x | pass |
| 3B disk | at most 50% | 33% | pass |
| 3C recent triage | 10x faster p95, every query and state | geometric mean 8.69x, lowest 1.41x | **FAIL** |
| 3D full-text search | 3x faster p95, every query and state | geometric mean 8.32x, lowest 0.78x | **FAIL** |
| 3E trace lookup | 5x faster p95 and below 20 ms, every query and state | geometric mean 14x, lowest 4.83x | **FAIL** |
| 3F aggregation | 0.85x p95 or better, every query and state | geometric mean 19x, lowest 4.90x | pass |
| 3G memory | at most 50% of peak RSS under load | 50% | pass |

## 3A. Ingest

| signal | ClickHouse path | Olly rows/s | ClickHouse rows/s | Olly / ClickHouse | Olly CPU us/row | ClickHouse CPU us/row | Olly CPU share | target | result |
|---|---|---|---|---|---|---|---|---|---|
| logs | OTLP through the collector | 512,710 | 134,944 | 3.80x | 6.923 | 30.84 | 22% | 2.5x rows/s, or 40% of the CPU per row | pass |
| logs | direct Native insert | 512,710 | 341,162 | 1.50x | 6.923 | 11.823 | 59% | 1.2x rows/s | pass |
| traces | OTLP through the collector | 529,299 | 113,556 | 4.66x | 6.2 | 35.6 | 17% | 2.5x rows/s, or 40% of the CPU per row | pass |
| traces | direct Native insert | 529,299 | 381,367 | 1.39x | 6.2 | 10.65 | 58% | 1.2x rows/s | pass |

Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the 4 cores.

## 3B. Disk

Target: at most 50% of ClickHouse.

| data | Olly MB | ClickHouse MB | Olly bytes/row | ClickHouse bytes/row | Olly / ClickHouse | result |
|---|---|---|---|---|---|---|
| everything | 403 | 1,237 | 33.57 | 103.08 | 33% | pass |
| logs | 339 | 1,052 | 33.91 | 105.22 | 32% | pass |
| traces | 63 | 185 | 31.64 | 92.41 | 34% | pass |

Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses 734 MB.

## 3C. Recent triage

Target: p95 at least 10x faster.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| service_newest_100 | hot | 1.9 | 21.3 | 11x | pass |
| service_errors_newest_100 | hot | 6.9 | 52.0 | 7.58x | **FAIL** |
| service_30m_newest_100 | hot | 2.4 | 22.1 | 9.19x | **FAIL** |
| pod_newest_100 | hot | 3.0 | 29.8 | 10x | pass |
| rare_attribute_newest_100 | hot | 9.8 | 147.4 | 15x | pass |
| service_newest_100 | under load | 3.3 | 65.6 | 20x | pass |
| service_errors_newest_100 | under load | 32.0 | 45.2 | 1.41x | **FAIL** |
| service_30m_newest_100 | under load | 2.8 | 32.8 | 12x | pass |
| pod_newest_100 | under load | 32.5 | 79.0 | 2.43x | **FAIL** |
| rare_attribute_newest_100 | under load | 36.4 | 960.8 | 26x | pass |

6 of 10 rows pass. Geometric mean of the ratios: 8.69x, lowest 1.41x. The item passes when every row passes.

## 3D. Full-text search

Target: p95 at least 3x faster, on uncached data and under load. Cold is one run per query. The hot times are in the last table.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| substring_in_token_newest_100 | cold | 3.5 | 25.4 | 7.27x | pass |
| rare_phrase | cold | 34.1 | 64.5 | 1.89x | **FAIL** |
| rare_token | cold | 10.9 | 37.7 | 3.47x | pass |
| request_id | cold | 5.3 | 319.1 | 60x | pass |
| count_common_substring | cold | 137.0 | 256.0 | 1.87x | **FAIL** |
| substring_in_token_newest_100 | under load | 3.4 | 2,702.8 | 795x | pass |
| rare_phrase | under load | 59.3 | 90.2 | 1.52x | **FAIL** |
| rare_token | under load | 130.0 | 101.5 | 0.78x | **FAIL** |
| request_id | under load | 49.7 | 1,859.3 | 37x | pass |
| count_common_substring | under load | 293.2 | 2,466.5 | 8.41x | pass |

6 of 10 rows pass. Geometric mean of the ratios: 8.32x, lowest 0.78x. The item passes when every row passes.

## 3E. Trace lookup

Target: p95 at least 5x faster, and Olly below 20 ms.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| spans_by_trace_id | hot | 1.9 | 44.6 | 23x | pass |
| trace_endpoint | hot | 2.1 | 34.4 | 16x | pass |
| spans_by_trace_id | under load | 4.3 | 103.0 | 24x | pass |
| trace_endpoint | under load | 42.2 | 203.9 | 4.83x | **FAIL** |

3 of 4 rows pass. Geometric mean of the ratios: 14x, lowest 4.83x. The item passes when every row passes.

## 3F. Aggregation

Target: at least 0.85x the speed of ClickHouse at p95. Faster than the 1.2x of the spec also passes.

| query | state | Olly p95 ms | ClickHouse p95 ms | ClickHouse / Olly | result |
|---|---|---|---|---|---|
| count_by_service_minute_1h | hot | 0.8 | 9.8 | 12x | pass |
| count_by_service_minute_all | hot | 17.2 | 131.3 | 7.61x | pass |
| count_by_severity | hot | 1.0 | 73.8 | 74x | pass |
| span_duration_by_service | hot | 7.5 | 37.0 | 4.90x | pass |
| distinct_users_by_service | hot | 26.3 | 440.9 | 17x | pass |
| error_count_by_service | hot | 1.0 | 55.8 | 57x | pass |
| count_by_service_minute_1h | under load | 2.4 | 37.1 | 16x | pass |
| count_by_service_minute_all | under load | 127.5 | 1,792.7 | 14x | pass |
| count_by_severity | under load | 88.6 | 992.3 | 11x | pass |
| span_duration_by_service | under load | 16.7 | 230.7 | 14x | pass |
| distinct_users_by_service | under load | 218.9 | 12,621.0 | 58x | pass |
| error_count_by_service | under load | 39.8 | 1,241.1 | 31x | pass |

12 of 12 rows pass. Geometric mean of the ratios: 19x, lowest 4.90x. The item passes when every row passes.

## 3G. Memory

Target: peak RSS during ingest with queries (`under_load`) at most 50% of ClickHouse.

| phase | Olly peak RSS MB | ClickHouse peak RSS MB | Olly mean RSS MB | ClickHouse mean RSS MB | Olly / ClickHouse, peak |
|---|---|---|---|---|---|
| load_traces | 1,151 | 8,335 | 836 | 5,668 | 14% |
| load_logs | 1,776 | 7,536 | 1,604 | 5,993 | 24% |
| cold | 279 | 803 | 225 | 777 | 35% |
| hot | 363 | 901 | 321 | 824 | 40% |
| under_load | 1,483 | 2,984 | 1,354 | 2,315 | 50% |

Background load: Olly 255,430 rows/s, ClickHouse 170,276 rows/s.

## Every query, in ms

O is Olly and C is ClickHouse. The mean number of results of the hot runs is a check that both engines answered the same question.

| query | cold O | cold C | hot p50 O | hot p50 C | hot p95 O | hot p95 C | load p50 O | load p50 C | load p95 O | load p95 C | hot p50, C / O | results O | results C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2.4 | 37.7 | 0.9 | 14.1 | 1.9 | 21.3 | 0.6 | 40.7 | 3.3 | 65.6 | 15.5x | 100.0 | 100.0 |
| service_errors_newest_100 | 11.7 | 87.1 | 2.6 | 23.5 | 6.9 | 52.0 | 3.4 | 23.0 | 32.0 | 45.2 | 9.1x | 100.0 | 100.0 |
| service_30m_newest_100 | 1.9 | 27.1 | 1.3 | 11.9 | 2.4 | 22.1 | 1.5 | 13.9 | 2.8 | 32.8 | 9.1x | 100.0 | 100.0 |
| pod_newest_100 | 2.3 | 22.5 | 1.7 | 20.1 | 3.0 | 29.8 | 29.3 | 32.3 | 32.5 | 79.0 | 11.7x | 100.0 | 100.0 |
| rare_attribute_newest_100 | 9.8 | 150.1 | 8.4 | 130.6 | 9.8 | 147.4 | 31.4 | 527.2 | 36.4 | 960.8 | 15.5x | 100.0 | 100.0 |
| substring_in_token_newest_100 | 3.5 | 25.4 | 1.8 | 25.6 | 2.1 | 42.5 | 1.5 | 1,644.1 | 3.4 | 2,702.8 | 14.6x | 100.0 | 100.0 |
| rare_phrase | 34.1 | 64.5 | 5.5 | 26.0 | 20.1 | 29.5 | 36.0 | 57.1 | 59.3 | 90.2 | 4.7x | 7.0 | 7.0 |
| rare_token | 10.9 | 37.7 | 6.2 | 21.6 | 7.2 | 23.3 | 100.1 | 73.4 | 130.0 | 101.5 | 3.5x | 6.0 | 6.0 |
| request_id | 5.3 | 319.1 | 4.8 | 244.1 | 5.9 | 253.9 | 37.5 | 1,203.3 | 49.7 | 1,859.3 | 51.3x | 1.0 | 1.0 |
| count_common_substring | 137.0 | 256.0 | 80.9 | 233.6 | 95.2 | 306.4 | 238.0 | 1,459.3 | 293.2 | 2,466.5 | 2.9x | 1.0 | 1.0 |
| spans_by_trace_id | 4.3 | 40.6 | 1.6 | 26.4 | 1.9 | 44.6 | 2.5 | 77.7 | 4.3 | 103.0 | 16.7x | 8.3 | 8.3 |
| trace_endpoint | 3.1 | 44.2 | 1.6 | 29.8 | 2.1 | 34.4 | 20.6 | 122.0 | 42.2 | 203.9 | 18.9x | 20.9 | 20.9 |
| count_by_service_minute_1h | 0.8 | 10.1 | 0.7 | 8.4 | 0.8 | 9.8 | 1.1 | 31.2 | 2.4 | 37.1 | 12.4x | 1,149.0 | 1,149.0 |
| count_by_service_minute_all | 24.7 | 130.3 | 14.5 | 128.0 | 17.2 | 131.3 | 86.9 | 831.2 | 127.5 | 1,792.7 | 8.9x | 81,832.1 | 81,832.1 |
| count_by_severity | 1.3 | 76.7 | 0.7 | 72.7 | 1.0 | 73.8 | 55.3 | 717.4 | 88.6 | 992.3 | 102.6x | 4.0 | 4.0 |
| span_duration_by_service | 11.4 | 42.9 | 6.4 | 33.0 | 7.5 | 37.0 | 10.7 | 114.3 | 16.7 | 230.7 | 5.2x | 17.0 | 17.0 |
| distinct_users_by_service | 36.2 | 507.2 | 23.1 | 438.7 | 26.3 | 440.9 | 122.3 | 8,995.6 | 218.9 | 12,621.0 | 19.0x | 20.0 | 20.0 |
| error_count_by_service | 1.1 | 55.4 | 0.7 | 51.5 | 1.0 | 55.8 | 26.8 | 1,092.6 | 39.8 | 1,241.1 | 79.3x | 10.0 | 10.0 |
