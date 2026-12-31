# Benchmark baseline-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T07:51:44+0530 on macOS-26.6.2-arm64-arm-64bit-Mach-O.

## Problems

- every query 10 times, under load reported errors: ollybench: first error: distinct_users_by_service: HTTP 422: {"error":{"code":"memory_exceeded","message":"the query passed its memory budget"}}

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,060,625 | 370 | 29.481 | 120.188 | 0 | 3.13 | 2.415 | 1.62 | 3.329 |
| logs | 492,244 | 180 | 57.386 | 111.958 | 40 | 27.39 | 2.979 | 1.35 | 3.547 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 573 MB on disk, 47.77 bytes per row, after the restart.
- traces: 106 MB in segment files, 53.04 bytes per row.
- logs: 467 MB in segment files, 46.69 bytes per row.
- Ready 0.242 s after the start. The stop took 4.868 s.
- The page cache was not dropped (needs root). Cold means a cold process with a warm page cache.

## Memory of the server

| phase | peak RSS MB | mean RSS MB | CPU seconds |
|---|---|---|---|
| load_traces | 1,300 | 807 | 3.13 |
| load_logs | 1,843 | 1,541 | 27.39 |
| cold | 469 | 413 | 5.31 |
| hot | 642 | 338 | 509.15 |
| under_load | 2,465 | 1,400 | 90.15 |

## Query latency in ms

Runs per query: 1 cold, 100 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 3.9 | 2.7 | 4.4 | 4.5 | 0.6 | 1.6 | 1.6 | 100 | 0 | 0 |
| service_errors_newest_100 | 20.0 | 4.7 | 17.2 | 17.8 | 2.0 | 3.2 | 3.2 | 100 | 0 | 0 |
| service_30m_newest_100 | 4.6 | 3.9 | 4.5 | 4.9 | 4.2 | 9.3 | 9.3 | 100 | 0 | 0 |
| pod_newest_100 | 4.6 | 4.5 | 5.6 | 7.2 | 9.5 | 12.1 | 12.1 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 15.5 | 13.9 | 15.3 | 15.8 | 6.9 | 11.5 | 11.5 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 4.3 | 3.8 | 4.0 | 4.0 | 1.0 | 1.2 | 1.2 | 100 | 0 | 0 |
| rare_phrase | 63.3 | 54.8 | 62.8 | 67.5 | 89.6 | 105.7 | 105.7 | 7 | 0 | 0 |
| rare_token | 215.1 | 356.2 | 532.8 | 566.0 | 460.8 | 591.4 | 591.4 | 6 | 0 | 0 |
| request_id | 177.7 | 262.7 | 372.1 | 429.7 | 359.9 | 400.4 | 400.4 | 1 | 0 | 0 |
| count_common_substring | 154.7 | 232.6 | 267.8 | 289.6 | 352.7 | 373.4 | 373.4 | 1 | 0 | 0 |
| spans_by_trace_id | 6.8 | 3.7 | 6.3 | 7.5 | 3.7 | 5.4 | 5.4 | 8 | 0 | 0 |
| trace_endpoint | 7.2 | 6.8 | 7.5 | 7.7 | 16.7 | 21.3 | 21.3 | 20 | 0 | 0 |
| count_by_service_minute_1h | 1.6 | 1.3 | 1.4 | 1.4 | 1.7 | 2.1 | 2.1 | 1,150 | 0 | 0 |
| count_by_service_minute_all | 64.0 | 81.6 | 105.4 | 168.4 | 100.5 | 124.0 | 124.0 | 81,793 | 0 | 0 |
| count_by_severity | 10.7 | 21.7 | 32.3 | 36.0 | 30.4 | 34.1 | 34.1 | 4 | 0 | 0 |
| span_duration_by_service | 17.8 | 17.4 | 27.2 | 31.5 | 11.2 | 14.2 | 14.2 | 17 | 0 | 0 |
| distinct_users_by_service | 243.6 | 365.1 | 471.0 | 523.2 | - | - | - | 20 | 10 | 0 |
| error_count_by_service | 9.2 | 12.3 | 17.7 | 20.9 | 28.5 | 35.8 | 35.8 | 10 | 0 | 0 |

Background load: 245,722 rows/s reached, 246,122 wanted. It added 7,545,000 log lines by the end of the phase, so those queries read more data.
