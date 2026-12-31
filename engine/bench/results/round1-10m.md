# Benchmark round1-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T11:44:24+0530 on macOS-26.6.2-arm64-arm-64bit-Mach-O.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 757,942 | 264 | 42.661 | 127.808 | 0 | 5.55 | 2.775 | 2.06 | 1.276 |
| logs | 930,015 | 340 | 29.15 | 142.471 | 8 | 27.22 | 2.823 | 2.52 | 1.711 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 405 MB on disk, 33.73 bytes per row, after the restart.
- traces: 68 MB in segment files, 34.15 bytes per row.
- logs: 336 MB in segment files, 33.61 bytes per row.
- Ready 0.26 s after the start. The stop took 0.031 s.
- The page cache was not dropped (needs root). Cold means a cold process with a warm page cache.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 1,031 | 544 | 5.55 | 167 | 167 | 4.0 and 3.9 |
| load_logs | 1,872 | 1,197 | 27.22 | 586 | 587 | 3.9 and 3.7 |
| cold | 161 | 86 | 2.97 | 0 | 0 | 3.7 and 3.7 |
| hot | 251 | 214 | 106.23 | 0 | 0 | 3.7 and 6.4 |
| under_load | 1,930 | 1,475 | 90.85 | 468 | 468 | 5.7 and 9.1 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 9.3 | 4.0 | 6.6 | 6.6 | 0.5 | 1.4 | 1.4 | 100 | 0 | 0 |
| service_errors_newest_100 | 37.4 | 7.0 | 28.2 | 28.3 | 1.2 | 10.2 | 10.2 | 100 | 0 | 0 |
| service_30m_newest_100 | 15.9 | 7.0 | 34.8 | 42.2 | 6.0 | 6.6 | 6.6 | 100 | 0 | 0 |
| pod_newest_100 | 7.1 | 6.2 | 9.4 | 10.6 | 12.8 | 13.8 | 13.8 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 23.4 | 21.9 | 24.1 | 24.2 | 6.8 | 7.5 | 7.5 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 4.7 | 4.7 | 4.8 | 5.0 | 0.8 | 1.0 | 1.0 | 100 | 0 | 0 |
| rare_phrase | 176.1 | 29.2 | 30.4 | 30.7 | 47.5 | 54.6 | 54.6 | 7 | 0 | 0 |
| rare_token | 216.7 | 64.5 | 67.5 | 68.0 | 177.3 | 188.0 | 188.0 | 6 | 0 | 0 |
| request_id | 60.1 | 59.9 | 71.0 | 73.7 | 129.0 | 142.0 | 142.0 | 1 | 0 | 0 |
| count_common_substring | 82.2 | 103.6 | 435.8 | 445.7 | 245.4 | 1,106.9 | 1,106.9 | 1 | 0 | 0 |
| spans_by_trace_id | 21.5 | 14.4 | 25.1 | 32.5 | 14.9 | 38.3 | 38.3 | 8 | 0 | 0 |
| trace_endpoint | 12.5 | 11.6 | 13.3 | 17.5 | 19.8 | 66.0 | 66.0 | 21 | 0 | 0 |
| count_by_service_minute_1h | 5.7 | 1.1 | 1.1 | 1.2 | 1.8 | 3.1 | 3.1 | 1,149 | 0 | 0 |
| count_by_service_minute_all | 96.8 | 40.3 | 42.3 | 43.8 | 98.5 | 132.0 | 132.0 | 81,829 | 0 | 0 |
| count_by_severity | 7.2 | 8.0 | 8.3 | 8.5 | 36.9 | 38.3 | 38.3 | 4 | 0 | 0 |
| span_duration_by_service | 90.4 | 7.5 | 7.8 | 8.2 | 11.5 | 21.6 | 21.6 | 17 | 0 | 0 |
| distinct_users_by_service | 129.9 | 68.2 | 73.7 | 73.9 | 197.0 | 222.0 | 222.0 | 20 | 0 | 0 |
| error_count_by_service | 13.0 | 15.5 | 16.3 | 16.4 | 53.1 | 59.7 | 59.7 | 10 | 0 | 0 |

Background load: 464,947 rows/s reached, 465,007 wanted. It added 11,615,000 log lines by the end of the phase, so those queries read more data.
