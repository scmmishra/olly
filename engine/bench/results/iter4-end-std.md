# Olly benchmark iter4-end-std

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `standard`. Started 2027-01-01T14:41:32+0530.

- Machine: macOS-26.6.2-arm64-arm-64bit-Mach-O, 8 CPUs.
- Commit: unknown.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 2,175,552 | 759 | 14.001 | 64.441 | 0 | 3.1 | 1.885 | 3.18 | 3.413 |
| logs | 1,506,445 | 550 | 19.853 | 75.461 | 0 | 31.19 | 3.189 | 4.66 | 3.41 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 416 MB on disk, 34.7 bytes per row.
- traces: 62 MB in segment files, 31.18 bytes per row.
- logs: 354 MB in segment files, 35.41 bytes per row.
- Ready 0.191 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 479 | - | 242 | 3.1 | 1 |
| load_logs | 773 | - | 644 | 31.19 | 7 |
| after a restart, page cache NOT dropped | 106 | - | 28 | 1.54 | 2 |
| hot | 135 | - | 131 | 11.71 | 2 |
| under load, half of own peak | 653 | - | 624 | 82.2 | 36 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 2.0 | 3.1 | 3.1 | 3.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 4.2 | 8.6 | 8.6 | 8.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 2.7 | 3.7 | 3.7 | 3.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 3.8 | 4.1 | 4.1 | 4.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 7.4 | 9.9 | 9.9 | 9.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 3.2 | 3.5 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 4.8 | 5.2 | 5.2 | 5.2 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 3.4 | 4.9 | 4.9 | 4.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 3.1 | 3.2 | 3.2 | 3.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 56.8 | 58.4 | 58.4 | 58.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 2.4 | 2.6 | 2.6 | 2.6 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 2.4 | 2.9 | 2.9 | 2.9 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 0.7 | 1.3 | 1.3 | 1.3 | 1,210 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 4.5 | 4.6 | 4.6 | 4.6 | 28,658 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 0.8 | 1.0 | 1.0 | 1.0 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 5.5 | 6.7 | 6.7 | 6.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 17.5 | 25.4 | 25.4 | 25.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 1.0 | 1.0 | 1.0 | 1.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.9 | 1.3 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.5 | 3.6 | 3.8 | 3.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.0 | 1.3 | 1.5 | 1.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.4 | 1.9 | 2.5 | 2.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 4.6 | 5.3 | 5.4 | 5.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.2 | 1.3 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 1.9 | 2.1 | 2.3 | 2.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 1.6 | 1.9 | 2.3 | 2.3 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1.1 | 1.2 | 1.2 | 1.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 35.6 | 42.8 | 47.1 | 47.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.0 | 1.1 | 1.1 | 1.1 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.1 | 1.4 | 1.4 | 1.4 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 1,209 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.2 | 1.3 | 1.5 | 1.5 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.3 | 0.3 | 0.3 | 0.3 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.7 | 2.9 | 3.3 | 3.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 13.4 | 14.5 | 16.2 | 16.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.3 | 0.4 | 0.4 | 0.4 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 1.0 | 1.5 | 1.5 | 1.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 1.7 | 5.1 | 5.1 | 5.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 1.6 | 8.1 | 8.1 | 8.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 1.5 | 2.1 | 2.1 | 2.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 5.2 | 6.7 | 6.7 | 6.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 1.2 | 1.4 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 2.8 | 5.1 | 5.1 | 5.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 2.2 | 2.5 | 2.5 | 2.5 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 2.7 | 3.4 | 3.4 | 3.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 38.9 | 50.3 | 50.3 | 50.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 2.7 | 6.1 | 6.1 | 6.1 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 3.2 | 5.2 | 5.2 | 5.2 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.0 | 1.4 | 1.4 | 1.4 | 1,212 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 1.4 | 1.9 | 1.9 | 1.9 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.3 | 0.4 | 0.4 | 0.4 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 3.1 | 7.1 | 7.1 | 7.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 14.1 | 20.4 | 20.4 | 20.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.4 | 0.5 | 0.5 | 0.5 | 10 | 0 | 0 | 0 | 0 |

Background load: 783,327 rows/s reached, 783,351 wanted, over the 36 s of the queries. The state added 29,910,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 39,910,000 | 10,000,000 | 2,000,000 | 2,000,000 |
