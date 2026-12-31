# Benchmark olly-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T12:11:04+0000 on Linux-6.8.0-163-generic-x86_64-with-glibc2.39.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 529,299 | 185 | 64.866 | 151.091 | 0 | 12.24 | 6.2 | 3.19 | 1.504 |
| logs | 512,710 | 187 | 70.937 | 121.278 | 0 | 67.31 | 6.923 | 3.44 | 2.006 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 403 MB on disk, 33.57 bytes per row, after the restart.
- traces: 63 MB in segment files, 31.64 bytes per row.
- logs: 339 MB in segment files, 33.91 bytes per row.
- Ready 0.204 s after the start. The stop took 0.164 s.
- The page cache was dropped before the cold run.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 1,151 | 836 | 12.24 | 313 | 359 | 2.8 and 3.0 |
| load_logs | 1,776 | 1,604 | 67.31 | 540 | 540 | 3.0 and 3.7 |
| cold | 279 | 225 | 0.82 | 0 | 0 | 3.2 and 3.2 |
| hot | 363 | 321 | 15.5 | 0 | 0 | 3.2 and 3.3 |
| under_load | 1,483 | 1,354 | 31.1 | 302 | 302 | 3.1 and 3.7 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2.4 | 0.9 | 1.9 | 2.0 | 0.6 | 3.3 | 3.3 | 100 | 0 | 0 |
| service_errors_newest_100 | 11.7 | 2.6 | 6.9 | 7.1 | 3.4 | 32.0 | 32.0 | 100 | 0 | 0 |
| service_30m_newest_100 | 1.9 | 1.3 | 2.4 | 3.4 | 1.5 | 2.8 | 2.8 | 100 | 0 | 0 |
| pod_newest_100 | 2.3 | 1.7 | 3.0 | 3.0 | 29.3 | 32.5 | 32.5 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 9.8 | 8.4 | 9.8 | 10.0 | 31.4 | 36.4 | 36.4 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 3.5 | 1.8 | 2.1 | 2.6 | 1.5 | 3.4 | 3.4 | 100 | 0 | 0 |
| rare_phrase | 34.1 | 5.5 | 20.1 | 21.4 | 36.0 | 59.3 | 59.3 | 7 | 0 | 0 |
| rare_token | 10.9 | 6.2 | 7.2 | 7.5 | 100.1 | 130.0 | 130.0 | 6 | 0 | 0 |
| request_id | 5.3 | 4.8 | 5.9 | 6.0 | 37.5 | 49.7 | 49.7 | 1 | 0 | 0 |
| count_common_substring | 137.0 | 80.9 | 95.2 | 97.0 | 238.0 | 293.2 | 293.2 | 1 | 0 | 0 |
| spans_by_trace_id | 4.3 | 1.6 | 1.9 | 2.1 | 2.5 | 4.3 | 4.3 | 8 | 0 | 0 |
| trace_endpoint | 3.1 | 1.6 | 2.1 | 2.2 | 20.6 | 42.2 | 42.2 | 21 | 0 | 0 |
| count_by_service_minute_1h | 0.8 | 0.7 | 0.8 | 0.8 | 1.1 | 2.4 | 2.4 | 1,149 | 0 | 0 |
| count_by_service_minute_all | 24.7 | 14.5 | 17.2 | 20.6 | 86.9 | 127.5 | 127.5 | 81,832 | 0 | 0 |
| count_by_severity | 1.3 | 0.7 | 1.0 | 1.3 | 55.3 | 88.6 | 88.6 | 4 | 0 | 0 |
| span_duration_by_service | 11.4 | 6.4 | 7.5 | 8.4 | 10.7 | 16.7 | 16.7 | 17 | 0 | 0 |
| distinct_users_by_service | 36.2 | 23.1 | 26.3 | 27.7 | 122.3 | 218.9 | 218.9 | 20 | 0 | 0 |
| error_count_by_service | 1.1 | 0.7 | 1.0 | 1.1 | 26.8 | 39.8 | 39.8 | 10 | 0 | 0 |

Background load: 255,430 rows/s reached, 256,354 wanted. It added 4,745,000 log lines by the end of the phase, so those queries read more data.
