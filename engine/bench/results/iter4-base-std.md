# Olly benchmark iter4-base-std

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `standard`. Started 2027-01-01T12:27:10+0530.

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
| traces | 2,294,552 | 800 | 13.397 | 52.553 | 0 | 3.05 | 1.85 | 3.16 | 4.003 |
| logs | 1,590,759 | 581 | 18.387 | 69.956 | 0 | 26.13 | 2.721 | 4.11 | 4.08 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 400 MB on disk, 33.31 bytes per row.
- traces: 62 MB in segment files, 31.1 bytes per row.
- logs: 337 MB in segment files, 33.75 bytes per row.
- Ready 0.145 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 500 | - | 253 | 3.05 | 1 |
| load_logs | 702 | - | 614 | 26.13 | 6 |
| after a restart, page cache NOT dropped | 117 | - | 32 | 2.21 | 2 |
| hot | 153 | - | 150 | 13.16 | 2 |
| under load, half of own peak | 673 | - | 656 | 82.55 | 36 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 1.3 | 2.9 | 2.9 | 2.9 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 3.1 | 5.4 | 5.4 | 5.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 2.7 | 3.5 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 4.5 | 4.5 | 4.5 | 4.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 10.8 | 10.8 | 10.8 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 3.5 | 3.5 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 16.9 | 27.0 | 27.0 | 27.0 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 11.4 | 14.3 | 14.3 | 14.3 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 15.7 | 17.8 | 17.8 | 17.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 55.7 | 60.7 | 60.7 | 60.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 1.4 | 2.9 | 2.9 | 2.9 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 3.4 | 3.9 | 3.9 | 3.9 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 1.6 | 1.7 | 1.7 | 1.7 | 1,210 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 7.2 | 7.2 | 7.2 | 7.2 | 28,658 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 1.0 | 1.9 | 1.9 | 1.9 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 5.6 | 7.1 | 7.1 | 7.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 25.5 | 27.7 | 27.7 | 27.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 1.9 | 2.0 | 2.0 | 2.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.9 | 1.3 | 1.3 | 1.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.4 | 3.6 | 3.7 | 3.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.0 | 1.3 | 1.3 | 1.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.3 | 2.0 | 2.4 | 2.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 4.5 | 5.1 | 5.2 | 5.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.3 | 1.4 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 3.3 | 9.8 | 10.1 | 10.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 2.9 | 2.9 | 3.0 | 3.0 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 2.0 | 2.6 | 3.2 | 3.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 35.2 | 41.1 | 41.2 | 41.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 0.9 | 1.0 | 1.1 | 1.1 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.1 | 1.5 | 1.5 | 1.5 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 0.6 | 0.6 | 0.6 | 1,209 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 2.4 | 2.6 | 2.7 | 2.7 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.7 | 0.8 | 0.8 | 0.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2.7 | 2.8 | 2.8 | 2.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 13.3 | 13.8 | 13.8 | 13.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.8 | 0.9 | 0.9 | 0.9 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 1.2 | 6.7 | 6.7 | 6.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 1.6 | 5.9 | 5.9 | 5.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 1.9 | 10.7 | 10.7 | 10.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 1.5 | 12.6 | 12.6 | 12.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 5.2 | 31.3 | 31.3 | 31.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 1.3 | 5.7 | 5.7 | 5.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 10.0 | 20.7 | 20.7 | 20.7 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 3.4 | 10.2 | 10.2 | 10.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 2.9 | 17.4 | 17.4 | 17.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 39.8 | 61.2 | 61.2 | 61.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 2.9 | 17.8 | 17.8 | 17.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 3.1 | 16.7 | 16.7 | 16.7 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.1 | 7.4 | 7.4 | 7.4 | 1,212 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 2.9 | 19.7 | 19.7 | 19.7 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.8 | 4.5 | 4.5 | 4.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 3.1 | 12.7 | 12.7 | 12.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 14.2 | 18.7 | 18.7 | 18.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.8 | 1.0 | 1.0 | 1.0 | 10 | 0 | 0 | 0 | 0 |

Background load: 827,068 rows/s reached, 827,194 wanted, over the 36 s of the queries. The state added 31,680,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 41,680,000 | 10,000,000 | 2,000,000 | 2,000,000 |
