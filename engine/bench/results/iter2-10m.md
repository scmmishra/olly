# Benchmark iter2-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T14:11:01+0530 on macOS-26.6.2-arm64-arm-64bit-Mach-O.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,302,432 | 454 | 21.161 | 97.845 | 0 | 5.22 | 2.615 | 3.23 | 1.741 |
| logs | 1,252,287 | 457 | 24.076 | 53.858 | 8 | 30.7 | 3.172 | 3.82 | 1.974 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 403 MB on disk, 33.56 bytes per row, after the restart.
- traces: 63 MB in segment files, 31.62 bytes per row.
- logs: 339 MB in segment files, 33.92 bytes per row.
- Ready 0.158 s after the start. The stop took 0.107 s.
- The page cache was not dropped (needs root). Cold means a cold process with a warm page cache.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 1,119 | 736 | 5.22 | 241 | 241 | 1.6 and 1.6 |
| load_logs | 1,703 | 1,306 | 30.7 | 577 | 577 | 1.6 and 2.0 |
| cold | 331 | 288 | 0.67 | 0 | 0 | 2.0 and 2.0 |
| hot | 346 | 343 | 13.32 | 0 | 0 | 2.0 and 2.0 |
| under_load | 1,747 | 1,537 | 21.35 | 609 | 609 | 2.1 and 2.9 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2.4 | 0.7 | 1.3 | 1.4 | 0.6 | 1.5 | 1.5 | 100 | 0 | 0 |
| service_errors_newest_100 | 7.5 | 1.6 | 3.7 | 3.8 | 1.2 | 4.8 | 4.8 | 100 | 0 | 0 |
| service_30m_newest_100 | 3.4 | 1.1 | 2.3 | 2.4 | 1.1 | 1.7 | 1.7 | 100 | 0 | 0 |
| pod_newest_100 | 1.9 | 1.3 | 2.2 | 2.3 | 10.3 | 11.8 | 11.8 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 6.7 | 4.3 | 4.6 | 4.7 | 6.3 | 6.9 | 6.9 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 2.5 | 1.3 | 1.4 | 1.5 | 1.0 | 2.0 | 2.0 | 100 | 0 | 0 |
| rare_phrase | 13.7 | 3.5 | 9.9 | 10.3 | 17.8 | 29.9 | 29.9 | 7 | 0 | 0 |
| rare_token | 6.3 | 3.3 | 3.4 | 3.5 | 43.4 | 48.6 | 48.6 | 6 | 0 | 0 |
| request_id | 4.7 | 2.5 | 3.3 | 3.3 | 16.1 | 17.5 | 17.5 | 1 | 0 | 0 |
| count_common_substring | 56.9 | 36.5 | 43.0 | 43.2 | 93.0 | 103.2 | 103.2 | 1 | 0 | 0 |
| spans_by_trace_id | 4.3 | 1.8 | 4.0 | 4.3 | 2.2 | 5.7 | 5.7 | 8 | 0 | 0 |
| trace_endpoint | 3.0 | 1.1 | 1.8 | 1.8 | 9.0 | 38.6 | 38.6 | 21 | 0 | 0 |
| count_by_service_minute_1h | 0.9 | 0.5 | 0.9 | 1.0 | 0.7 | 2.6 | 2.6 | 1,149 | 0 | 0 |
| count_by_service_minute_all | 7.6 | 5.7 | 5.8 | 6.7 | 23.9 | 26.2 | 26.2 | 81,803 | 0 | 0 |
| count_by_severity | 0.8 | 0.7 | 0.8 | 0.9 | 15.0 | 22.0 | 22.0 | 4 | 0 | 0 |
| span_duration_by_service | 7.6 | 2.8 | 2.9 | 3.3 | 4.1 | 10.2 | 10.2 | 17 | 0 | 0 |
| distinct_users_by_service | 22.1 | 13.4 | 14.9 | 15.4 | 53.7 | 80.8 | 80.8 | 20 | 0 | 0 |
| error_count_by_service | 0.8 | 0.7 | 0.8 | 0.9 | 12.6 | 14.4 | 14.4 | 10 | 0 | 0 |

Background load: 625,872 rows/s reached, 626,143 wanted. It added 8,420,000 log lines by the end of the phase, so those queries read more data.
