# Olly benchmark iter5-end-10m-hard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `hard`. Started 2027-01-01T20:11:01+0530.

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
| traces | 2,109,542 | 774 | 14.939 | 57.939 | 0 | 2.98 | 1.77 | 2.99 | 2.822 |
| logs | 924,139 | 479 | 33.871 | 97.04 | 0 | 56.23 | 5.818 | 5.17 | 4.818 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 868 MB on disk, 72.37 bytes per row.
- traces: 71 MB in segment files, 35.6 bytes per row.
- logs: 783 MB in segment files, 78.31 bytes per row.
- Ready 0.119 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 509 | - | 257 | 2.98 | 1 |
| load_logs | 1,102 | - | 974 | 56.23 | 11 |
| after a restart, page cache NOT dropped | 78 | - | 40 | 3.4 | 1 |
| hot | 143 | - | 137 | 49.63 | 8 |
| under load, half of own peak | 882 | - | 858 | 114.95 | 36 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 2.0 | 2.1 | 2.1 | 2.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 2.5 | 6.3 | 6.3 | 6.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 2.5 | 3.8 | 3.8 | 3.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 3.3 | 3.6 | 3.6 | 3.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 9.4 | 10.8 | 10.8 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 6.1 | 6.2 | 6.2 | 6.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 4.6 | 5.4 | 5.4 | 5.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 3.6 | 3.7 | 3.7 | 3.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 4.3 | 4.6 | 4.6 | 4.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 165.6 | 186.7 | 186.7 | 186.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 1.4 | 4.4 | 4.4 | 4.4 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 3.1 | 4.5 | 4.5 | 4.5 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 0.8 | 0.9 | 0.9 | 0.9 | 1,216 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 2.4 | 2.6 | 2.6 | 2.6 | 28,757 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 0.6 | 0.9 | 0.9 | 0.9 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 3.4 | 9.1 | 9.1 | 9.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 38.0 | 41.3 | 41.3 | 41.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 0.6 | 0.9 | 0.9 | 0.9 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.2 | 1.7 | 1.9 | 1.9 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.8 | 4.2 | 4.2 | 4.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.4 | 1.8 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.0 | 2.4 | 2.4 | 2.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 5.9 | 6.5 | 6.5 | 6.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 3.9 | 4.4 | 4.5 | 4.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 3.0 | 3.4 | 3.7 | 3.7 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 2.2 | 2.7 | 3.2 | 3.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 2.8 | 3.2 | 3.2 | 3.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 164.5 | 227.6 | 230.0 | 230.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 2.9 | 3.4 | 3.9 | 3.9 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 2.1 | 3.2 | 3.2 | 3.2 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 0.6 | 0.6 | 0.6 | 1,214 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.5 | 1.7 | 1.8 | 1.8 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.9 | 3.2 | 3.3 | 3.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 35.2 | 38.3 | 42.2 | 42.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 1.5 | 20.4 | 20.4 | 20.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 2.1 | 23.9 | 23.9 | 23.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 3.0 | 28.8 | 28.8 | 28.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 2.3 | 11.9 | 11.9 | 11.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 7.5 | 17.8 | 17.8 | 17.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 4.2 | 14.6 | 14.6 | 14.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 7.4 | 22.9 | 22.9 | 22.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 3.2 | 16.3 | 16.3 | 16.3 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 5.4 | 30.3 | 30.3 | 30.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 250.6 | 479.9 | 479.9 | 479.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 4.4 | 10.8 | 10.8 | 10.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.4 | 12.2 | 12.2 | 12.2 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.8 | 5.6 | 5.6 | 5.6 | 1,217 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 3.1 | 6.3 | 6.3 | 6.3 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.6 | 0.9 | 0.9 | 0.9 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 5.3 | 9.1 | 9.1 | 9.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 59.8 | 67.6 | 67.6 | 67.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.5 | 1.0 | 1.0 | 1.0 | 20 | 0 | 0 | 0 | 0 |

Background load: 480,501 rows/s reached, 480,552 wanted, over the 36 s of the queries. The state added 22,395,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 32,395,000 | 10,000,000 | 2,000,000 | 2,000,000 |
