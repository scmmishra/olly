# Olly benchmark iter4-base-hard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `hard`. Started 2027-01-01T12:28:23+0530.

- Machine: macOS-26.6.2-arm64-arm-64bit-Mach-O, 8 CPUs.
- Commit: unknown.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 519.117 | 847.517 | 1005.437 | 8.55 | 2441 |
| traces | 366.53 | 786.762 | 866.751 | 13.983 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,834,398 | 673 | 15.673 | 61.898 | 0 | 3.58 | 2.27 | 3.17 | 3.456 |
| logs | 971,215 | 503 | 32.952 | 91.353 | 0 | 57.88 | 5.876 | 5.56 | 4.182 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 1,228 MB on disk, 102.33 bytes per row.
- traces: 76 MB in segment files, 37.8 bytes per row.
- logs: 1,152 MB in segment files, 115.23 bytes per row.
- Ready 0.203 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 544 | - | 355 | 3.58 | 1 |
| load_logs | 1,410 | - | 1,220 | 57.88 | 10 |
| after a restart, page cache NOT dropped | 241 | - | 59 | 55.27 | 9 |
| hot | 326 | - | 295 | 803.55 | 106 |
| under load, half of own peak | 1,438 | - | 1,178 | 460.93 | 67 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 10.3 | 17.1 | 17.1 | 17.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 18.8 | 33.8 | 33.8 | 33.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 16.7 | 17.8 | 17.8 | 17.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 14.6 | 19.1 | 19.1 | 19.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 40.5 | 43.7 | 43.7 | 43.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 30.8 | 31.1 | 31.1 | 31.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 550.9 | 565.4 | 565.4 | 565.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 1,159.8 | 1,170.6 | 1,170.6 | 1,170.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 1,151.7 | 1,155.9 | 1,155.9 | 1,155.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 561.7 | 619.6 | 619.6 | 619.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 1.6 | 2.7 | 2.7 | 2.7 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 3.0 | 4.8 | 4.8 | 4.8 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 1.0 | 1.7 | 1.7 | 1.7 | 1,216 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 4.3 | 5.5 | 5.5 | 5.5 | 28,757 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 2.5 | 4.0 | 4.0 | 4.0 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 4.6 | 7.1 | 7.1 | 7.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 40.4 | 48.9 | 48.9 | 48.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 14.3 | 23.1 | 23.1 | 23.1 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 6.6 | 7.7 | 7.8 | 7.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 8.3 | 25.7 | 26.1 | 26.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 7.4 | 8.0 | 8.1 | 8.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 7.7 | 8.2 | 10.2 | 10.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 25.9 | 27.9 | 29.6 | 29.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 13.5 | 14.8 | 14.9 | 14.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 533.7 | 545.8 | 547.6 | 547.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 1,138.7 | 1,175.7 | 1,179.5 | 1,179.5 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1,141.1 | 1,172.4 | 1,199.9 | 1,199.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 600.7 | 628.7 | 640.0 | 640.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.1 | 1.2 | 1.4 | 1.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.3 | 1.7 | 1.7 | 1.7 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.6 | 0.6 | 0.7 | 0.7 | 1,214 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 2.5 | 2.7 | 3.0 | 3.0 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.6 | 1.8 | 1.8 | 1.8 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.7 | 2.9 | 2.9 | 2.9 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 32.8 | 33.6 | 34.3 | 34.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 12.7 | 12.9 | 13.6 | 13.6 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 7.2 | 8.4 | 8.4 | 8.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 9.4 | 37.1 | 37.1 | 37.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 10.3 | 42.3 | 42.3 | 42.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 8.1 | 29.5 | 29.5 | 29.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 30.4 | 84.9 | 84.9 | 84.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 15.6 | 25.2 | 25.2 | 25.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 1,024.9 | 1,089.0 | 1,089.0 | 1,089.0 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 2,163.1 | 2,198.6 | 2,198.6 | 2,198.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 2,113.1 | 2,447.7 | 2,447.7 | 2,447.7 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,143.6 | 1,380.9 | 1,380.9 | 1,380.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 4.0 | 10.5 | 10.5 | 10.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.4 | 9.2 | 9.2 | 9.2 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.5 | 11.1 | 11.1 | 11.1 | 1,217 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 4.6 | 20.9 | 20.9 | 20.9 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 3.2 | 15.1 | 15.1 | 15.1 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 4.9 | 25.8 | 25.8 | 25.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 42.5 | 78.4 | 78.4 | 78.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 16.3 | 28.6 | 28.6 | 28.6 | 20 | 0 | 0 | 0 | 0 |

Background load: 505,562 rows/s reached, 505,031 wanted, over the 67 s of the queries. The state added 34,895,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 44,895,000 | 10,000,000 | 2,000,000 | 2,000,000 |
