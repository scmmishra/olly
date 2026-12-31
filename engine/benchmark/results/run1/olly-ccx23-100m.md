# Benchmark olly-ccx23-100m

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T12:25:19+0000 on Linux-6.8.0-163-generic-x86_64-with-glibc2.39.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.763 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.97 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 984,244 | 343 | 31.605 | 60.658 | 0 | 63.86 | 3.196 | 3.13 | 1.506 |
| logs | 697,124 | 255 | 47.445 | 83.565 | 0 | 484.64 | 4.854 | 3.38 | 1.51 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 3,971 MB on disk, 33.09 bytes per row, after the restart.
- traces: 619 MB in segment files, 30.97 bytes per row.
- logs: 3,351 MB in segment files, 33.51 bytes per row.
- Ready 0.406 s after the start. The stop took 0.165 s.
- The page cache was dropped before the cold run.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 591 | 531 | 63.86 | 261 | 147 | 2.3 and 4.4 |
| load_logs | 912 | 872 | 484.64 | 326 | 181 | 4.4 and 10.0 |
| cold | 828 | 703 | 6.78 | 0 | 0 | 9.2 and 8.8 |
| hot | 941 | 906 | 136.55 | 0 | 0 | 8.8 and 6.7 |
| under_load | 1,656 | 1,516 | 107.14 | 232 | 126 | 5.9 and 7.3 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 3.5 | 1.1 | 1.8 | 1.9 | 0.7 | 3.8 | 3.8 | 100 | 0 | 0 |
| service_errors_newest_100 | 25.9 | 2.7 | 6.5 | 6.5 | 3.5 | 8.5 | 8.5 | 100 | 0 | 0 |
| service_30m_newest_100 | 4.9 | 1.9 | 4.1 | 4.4 | 3.4 | 12.1 | 12.1 | 100 | 0 | 0 |
| pod_newest_100 | 7.3 | 2.1 | 3.2 | 3.4 | 4.7 | 7.7 | 7.7 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 27.8 | 9.8 | 11.6 | 15.1 | 7.9 | 9.9 | 9.9 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 315.5 | 27.3 | 36.2 | 36.5 | 0.7 | 1.3 | 1.3 | 100 | 0 | 0 |
| rare_phrase | 99.5 | 69.0 | 241.0 | 242.3 | 325.0 | 469.6 | 469.6 | 100 | 0 | 0 |
| rare_token | 142.3 | 65.2 | 67.7 | 68.6 | 98.6 | 288.4 | 288.4 | 97 | 0 | 0 |
| request_id | 62.3 | 36.0 | 49.5 | 80.3 | 65.6 | 214.5 | 214.5 | 1 | 0 | 0 |
| count_common_substring | 2,068.7 | 887.0 | 1,010.2 | 1,011.5 | 2,162.1 | 2,515.8 | 2,515.8 | 1 | 0 | 0 |
| spans_by_trace_id | 12.5 | 3.7 | 5.4 | 5.6 | 4.1 | 5.0 | 5.0 | 8 | 0 | 0 |
| trace_endpoint | 9.0 | 4.8 | 5.6 | 5.8 | 3.7 | 4.7 | 4.7 | 19 | 0 | 0 |
| count_by_service_minute_1h | 1.3 | 1.0 | 1.5 | 1.5 | 1.2 | 1.6 | 1.6 | 1,219 | 0 | 0 |
| count_by_service_minute_all | 29.1 | 22.3 | 26.5 | 26.5 | 38.1 | 142.0 | 142.0 | 86,414 | 0 | 0 |
| count_by_severity | 7.0 | 6.0 | 6.6 | 7.6 | 9.9 | 11.1 | 11.1 | 4 | 0 | 0 |
| span_duration_by_service | 182.7 | 54.2 | 57.2 | 59.5 | 74.0 | 248.1 | 248.1 | 17 | 0 | 0 |
| distinct_users_by_service | 387.6 | 114.2 | 115.8 | 117.0 | 194.3 | 452.5 | 452.5 | 20 | 0 | 0 |
| error_count_by_service | 8.4 | 5.4 | 6.6 | 6.7 | 11.4 | 14.1 | 14.1 | 10 | 0 | 0 |

Background load: 348,583 rows/s reached, 348,561 wanted. It added 13,780,000 log lines by the end of the phase, so those queries read more data.
