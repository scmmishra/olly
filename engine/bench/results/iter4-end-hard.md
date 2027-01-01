# Olly benchmark iter4-end-hard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `hard`. Started 2027-01-01T14:43:44+0530.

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
| traces | 2,052,565 | 753 | 13.156 | 61.95 | 0 | 3.64 | 2.295 | 3.54 | 3.351 |
| logs | 854,552 | 443 | 35.344 | 67.669 | 8 | 75.05 | 7.808 | 6.34 | 5.48 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 1,256 MB on disk, 104.69 bytes per row.
- traces: 76 MB in segment files, 37.88 bytes per row.
- logs: 1,180 MB in segment files, 118.05 bytes per row.
- Ready 0.168 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 523 | - | 264 | 3.64 | 1 |
| load_logs | 1,974 | - | 1,514 | 75.05 | 12 |
| after a restart, page cache NOT dropped | 303 | - | 63 | 10.63 | 3 |
| hot | 449 | - | 441 | 158.47 | 22 |
| under load, half of own peak | 1,076 | - | 959 | 163.82 | 37 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 16.7 | 18.8 | 18.8 | 18.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 10.9 | 41.4 | 41.4 | 41.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 13.1 | 18.4 | 18.4 | 18.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 10.3 | 20.9 | 20.9 | 20.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 35.8 | 36.9 | 36.9 | 36.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 17.2 | 20.9 | 20.9 | 20.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 16.3 | 17.4 | 17.4 | 17.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 13.4 | 13.6 | 13.6 | 13.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 4.7 | 4.9 | 4.9 | 4.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 524.3 | 556.7 | 556.7 | 556.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 1.5 | 2.8 | 2.8 | 2.8 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 3.8 | 4.3 | 4.3 | 4.3 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 1.4 | 1.4 | 1.4 | 1.4 | 1,216 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 5.0 | 5.1 | 5.1 | 5.1 | 28,757 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 0.7 | 1.1 | 1.1 | 1.1 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 5.9 | 6.8 | 6.8 | 6.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 47.0 | 53.2 | 53.2 | 53.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 1.1 | 1.1 | 1.1 | 1.1 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 7.6 | 8.8 | 9.0 | 9.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 8.8 | 28.5 | 29.9 | 29.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 8.0 | 9.2 | 9.3 | 9.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 8.9 | 9.6 | 11.5 | 11.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 26.9 | 29.8 | 30.8 | 30.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 11.4 | 11.8 | 11.8 | 11.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 9.6 | 10.1 | 10.1 | 10.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 7.4 | 7.7 | 7.7 | 7.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 3.2 | 3.4 | 5.3 | 5.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 553.6 | 664.1 | 669.5 | 669.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.2 | 1.5 | 1.6 | 1.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.6 | 2.4 | 2.5 | 2.5 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 0.6 | 0.6 | 0.6 | 1,214 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.6 | 1.7 | 2.1 | 2.1 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 3.0 | 3.1 | 3.3 | 3.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 37.3 | 38.6 | 38.6 | 38.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.5 | 0.5 | 0.5 | 0.5 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 7.5 | 19.4 | 19.4 | 19.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 15.2 | 69.5 | 69.5 | 69.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 10.3 | 15.4 | 15.4 | 15.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 8.7 | 15.4 | 15.4 | 15.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 32.0 | 52.0 | 52.0 | 52.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 11.6 | 13.6 | 13.6 | 13.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 11.4 | 27.7 | 27.7 | 27.7 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 9.4 | 21.6 | 21.6 | 21.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 4.7 | 8.4 | 8.4 | 8.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 946.5 | 1,106.9 | 1,106.9 | 1,106.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 2.9 | 9.3 | 9.3 | 9.3 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.2 | 8.3 | 8.3 | 8.3 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.3 | 2.5 | 2.5 | 2.5 | 1,217 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 2.1 | 5.5 | 5.5 | 5.5 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.6 | 1.0 | 1.0 | 1.0 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 4.3 | 8.5 | 8.5 | 8.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 52.8 | 64.7 | 64.7 | 64.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.8 | 1.0 | 1.0 | 1.0 | 20 | 0 | 0 | 0 | 0 |

Background load: 443,912 rows/s reached, 444,367 wanted, over the 37 s of the queries. The state added 17,505,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 27,505,000 | 10,000,000 | 2,000,000 | 2,000,000 |
