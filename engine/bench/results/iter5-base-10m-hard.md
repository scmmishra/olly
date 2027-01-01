# Olly benchmark iter5-base-10m-hard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `hard`. Started 2027-01-01T17:32:24+0530.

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
| traces | 2,074,247 | 761 | 14.279 | 39.373 | 0 | 3.58 | 2.275 | 3.5 | 3.375 |
| logs | 936,049 | 485 | 35.466 | 88.422 | 0 | 66.0 | 6.854 | 6.11 | 5.516 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 1,256 MB on disk, 104.65 bytes per row.
- traces: 76 MB in segment files, 37.88 bytes per row.
- logs: 1,180 MB in segment files, 118.01 bytes per row.
- Ready 0.19 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 545 | - | 275 | 3.58 | 1 |
| load_logs | 1,455 | - | 1,231 | 66.0 | 11 |
| after a restart, page cache NOT dropped | 317 | - | 63 | 10.87 | 3 |
| hot | 453 | - | 435 | 145.25 | 20 |
| under load, half of own peak | 1,166 | - | 1,032 | 169.82 | 37 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 2.1 | 18.6 | 18.6 | 18.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 19.6 | 44.4 | 44.4 | 44.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 18.3 | 18.9 | 18.9 | 18.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 17.1 | 19.9 | 19.9 | 19.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 44.1 | 44.3 | 44.3 | 44.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 6.0 | 6.3 | 6.3 | 6.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 21.8 | 22.3 | 22.3 | 22.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 10.2 | 15.8 | 15.8 | 15.8 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 9.5 | 9.6 | 9.6 | 9.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 533.4 | 546.6 | 546.6 | 546.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 2.3 | 2.5 | 2.5 | 2.5 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 4.1 | 6.1 | 6.1 | 6.1 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 0.9 | 1.2 | 1.2 | 1.2 | 1,216 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 5.0 | 5.0 | 5.0 | 5.0 | 28,757 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 1.2 | 1.3 | 1.3 | 1.3 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 6.6 | 7.2 | 7.2 | 7.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 49.9 | 50.3 | 50.3 | 50.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 1.0 | 1.2 | 1.2 | 1.2 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.3 | 8.0 | 8.4 | 8.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 8.1 | 27.0 | 27.7 | 27.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 7.5 | 8.6 | 8.8 | 8.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 8.4 | 9.1 | 11.5 | 11.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 26.1 | 29.9 | 31.5 | 31.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.4 | 2.5 | 2.5 | 2.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 9.6 | 10.7 | 11.3 | 11.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 7.1 | 9.7 | 10.9 | 10.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 3.1 | 3.6 | 5.0 | 5.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 530.4 | 620.6 | 785.5 | 785.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.1 | 1.5 | 1.6 | 1.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.5 | 2.1 | 2.1 | 2.1 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 0.5 | 0.6 | 0.6 | 1,214 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.5 | 1.9 | 3.4 | 3.4 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.5 | 0.6 | 0.6 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.7 | 3.0 | 3.5 | 3.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 34.1 | 41.7 | 45.6 | 45.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 2.1 | 32.1 | 32.1 | 32.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 22.3 | 51.1 | 51.1 | 51.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 9.2 | 19.9 | 19.9 | 19.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 9.4 | 24.5 | 24.5 | 24.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 35.1 | 69.7 | 69.7 | 69.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.4 | 7.1 | 7.1 | 7.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 21.0 | 37.9 | 37.9 | 37.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 11.7 | 30.8 | 30.8 | 30.8 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 5.4 | 16.7 | 16.7 | 16.7 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 924.7 | 1,196.3 | 1,196.3 | 1,196.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 2.9 | 5.8 | 5.8 | 5.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.2 | 7.8 | 7.8 | 7.8 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.4 | 2.1 | 2.1 | 2.1 | 1,217 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 3.0 | 5.2 | 5.2 | 5.2 | 28,756 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.7 | 1.0 | 1.0 | 1.0 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 5.5 | 10.1 | 10.1 | 10.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 47.8 | 64.1 | 64.1 | 64.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.8 | 1.4 | 1.4 | 1.4 | 20 | 0 | 0 | 0 | 0 |

Background load: 487,246 rows/s reached, 486,745 wanted, over the 37 s of the queries. The state added 23,105,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 33,105,000 | 10,000,000 | 2,000,000 | 2,000,000 |
