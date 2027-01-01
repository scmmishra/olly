# Olly benchmark iter5-base-10m-standard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `standard`. Started 2027-01-01T17:31:03+0530.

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
| traces | 2,315,358 | 808 | 13.111 | 60.174 | 0 | 2.66 | 1.71 | 2.77 | 4.09 |
| logs | 1,643,259 | 600 | 17.954 | 69.1 | 0 | 28.18 | 2.9 | 4.6 | 3.435 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 416 MB on disk, 34.71 bytes per row.
- traces: 62 MB in segment files, 31.18 bytes per row.
- logs: 354 MB in segment files, 35.41 bytes per row.
- Ready 0.183 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 499 | - | 252 | 2.66 | 1 |
| load_logs | 797 | - | 680 | 28.18 | 6 |
| after a restart, page cache NOT dropped | 110 | - | 28 | 1.44 | 2 |
| hot | 139 | - | 135 | 11.75 | 2 |
| under load, half of own peak | 686 | - | 656 | 89.83 | 36 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 2.3 | 3.3 | 3.3 | 3.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 3.6 | 9.2 | 9.2 | 9.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 2.0 | 3.6 | 3.6 | 3.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 4.3 | 4.5 | 4.5 | 4.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 10.4 | 10.5 | 10.5 | 10.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 2.3 | 4.3 | 4.3 | 4.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 3.5 | 5.6 | 5.6 | 5.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 4.5 | 4.7 | 4.7 | 4.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 3.2 | 3.2 | 3.2 | 3.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 47.8 | 51.2 | 51.2 | 51.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 2.0 | 2.3 | 2.3 | 2.3 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 2.7 | 3.4 | 3.4 | 3.4 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 0.9 | 1.4 | 1.4 | 1.4 | 1,210 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 4.8 | 5.0 | 5.0 | 5.0 | 28,658 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 0.5 | 1.0 | 1.0 | 1.0 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 7.2 | 8.3 | 8.3 | 8.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 25.1 | 25.4 | 25.4 | 25.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 1.0 | 1.0 | 1.0 | 1.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.8 | 1.2 | 1.5 | 1.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.3 | 3.6 | 3.7 | 3.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.0 | 1.3 | 1.3 | 1.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.4 | 1.9 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 4.6 | 5.1 | 5.2 | 5.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.5 | 1.6 | 1.6 | 1.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 2.5 | 2.7 | 2.7 | 2.7 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 1.6 | 1.9 | 1.9 | 1.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1.0 | 1.2 | 1.2 | 1.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 35.1 | 40.6 | 40.6 | 40.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.0 | 1.1 | 1.1 | 1.1 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.0 | 1.4 | 1.4 | 1.4 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.4 | 0.4 | 0.4 | 0.4 | 1,209 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.2 | 1.4 | 1.6 | 1.6 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.3 | 0.3 | 0.3 | 0.3 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.7 | 2.8 | 2.8 | 2.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 13.4 | 13.7 | 13.8 | 13.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.3 | 0.3 | 0.4 | 0.4 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 1.2 | 19.2 | 19.2 | 19.2 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 1.6 | 15.0 | 15.0 | 15.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 1.7 | 4.7 | 4.7 | 4.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 1.7 | 7.7 | 7.7 | 7.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 5.6 | 13.8 | 13.8 | 13.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 1.5 | 3.0 | 3.0 | 3.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 3.6 | 8.3 | 8.3 | 8.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 2.2 | 5.9 | 5.9 | 5.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 2.4 | 2.8 | 2.8 | 2.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 44.7 | 84.9 | 84.9 | 84.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 2.9 | 6.4 | 6.4 | 6.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 2.6 | 5.9 | 5.9 | 5.9 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 0.9 | 2.9 | 2.9 | 2.9 | 1,212 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 1.4 | 6.4 | 6.4 | 6.4 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.4 | 0.7 | 0.7 | 0.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 3.2 | 7.6 | 7.6 | 7.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 14.5 | 25.9 | 25.9 | 25.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.4 | 2.7 | 2.7 | 2.7 | 10 | 0 | 0 | 0 | 0 |

Background load: 855,381 rows/s reached, 854,494 wanted, over the 36 s of the queries. The state added 39,550,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 49,550,000 | 10,000,000 | 2,000,000 | 2,000,000 |
