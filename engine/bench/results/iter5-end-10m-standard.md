# Olly benchmark iter5-end-10m-standard

10,000,000 log lines and 2,000,000 spans over 1.0 days, seed 1, corpus `standard`. Started 2027-01-01T20:09:41+0530.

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
| traces | 2,155,523 | 752 | 13.082 | 65.163 | 0 | 2.79 | 1.66 | 2.74 | 3.026 |
| logs | 1,465,506 | 535 | 18.53 | 89.019 | 0 | 28.07 | 2.902 | 4.07 | 3.211 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 412 MB on disk, 34.32 bytes per row.
- traces: 59 MB in segment files, 29.69 bytes per row.
- logs: 353 MB in segment files, 35.25 bytes per row.
- Ready 0.109 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 476 | - | 241 | 2.79 | 1 |
| load_logs | 708 | - | 619 | 28.07 | 7 |
| after a restart, page cache NOT dropped | 55 | - | 25 | 1.03 | 1 |
| hot | 86 | - | 81 | 10.24 | 2 |
| under load, half of own peak | 785 | - | 673 | 82.18 | 36 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, after a restart, page cache NOT dropped

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2 (few) | 1.3 | 1.4 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 2 (few) | 1.7 | 3.9 | 3.9 | 3.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 2 (few) | 1.3 | 2.0 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 2 (few) | 1.8 | 2.5 | 2.5 | 2.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 2 (few) | 6.0 | 6.0 | 6.0 | 6.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 2 (few) | 2.9 | 3.1 | 3.1 | 3.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 2 (few) | 4.6 | 5.2 | 5.2 | 5.2 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 2 (few) | 3.0 | 3.2 | 3.2 | 3.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 2 (few) | 1.3 | 1.4 | 1.4 | 1.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 2 (few) | 38.1 | 45.3 | 45.3 | 45.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 2 (few) | 1.2 | 1.7 | 1.7 | 1.7 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 2 (few) | 1.3 | 1.9 | 1.9 | 1.9 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 2 (few) | 0.8 | 1.0 | 1.0 | 1.0 | 1,210 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 2 (few) | 2.9 | 4.2 | 4.2 | 4.2 | 28,658 | 0 | 0 | 0 | 0 |
| count_by_severity | 2 (few) | 0.6 | 0.7 | 0.7 | 0.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 2 (few) | 4.7 | 5.6 | 5.6 | 5.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 2 (few) | 22.1 | 22.8 | 22.8 | 22.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 2 (few) | 0.5 | 0.6 | 0.6 | 0.6 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.8 | 1.1 | 1.3 | 1.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.1 | 2.7 | 3.0 | 3.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 0.8 | 1.2 | 1.2 | 1.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.4 | 1.8 | 1.8 | 1.8 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 4.0 | 4.6 | 4.7 | 4.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.7 | 1.8 | 1.8 | 1.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 2.4 | 2.8 | 2.9 | 2.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 1.2 | 1.5 | 1.6 | 1.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 0.9 | 1.0 | 1.1 | 1.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 32.5 | 42.9 | 50.1 | 50.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 0.8 | 1.0 | 1.3 | 1.3 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.0 | 1.3 | 1.4 | 1.4 | 20 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 1,209 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1.3 | 1.4 | 1.5 | 1.5 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.3 | 0.4 | 0.4 | 0.4 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 3.0 | 3.3 | 3.5 | 3.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 14.0 | 15.0 | 15.2 | 15.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.3 | 0.4 | 0.4 | 0.4 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 0.9 | 2.3 | 2.3 | 2.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 1.2 | 4.3 | 4.3 | 4.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 1.7 | 8.3 | 8.3 | 8.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 1.4 | 3.9 | 3.9 | 3.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 4.4 | 9.8 | 9.8 | 9.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 1.7 | 3.2 | 3.2 | 3.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 3.3 | 8.8 | 8.8 | 8.8 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 1.6 | 3.1 | 3.1 | 3.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 3.0 | 20.6 | 20.6 | 20.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 35.1 | 71.8 | 71.8 | 71.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 4.6 | 23.6 | 23.6 | 23.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 3.9 | 23.9 | 23.9 | 23.9 | 26 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.1 | 6.6 | 6.6 | 6.6 | 1,212 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 1.7 | 3.6 | 3.6 | 3.6 | 28,657 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 0.4 | 0.7 | 0.7 | 0.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 3.7 | 8.2 | 8.2 | 8.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 14.9 | 22.8 | 22.8 | 22.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 0.4 | 1.5 | 1.5 | 1.5 | 10 | 0 | 0 | 0 | 0 |

Background load: 762,034 rows/s reached, 762,063 wanted, over the 36 s of the queries. The state added 35,225,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| after a restart, page cache NOT dropped | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under load, half of own peak | 45,225,000 | 10,000,000 | 2,000,000 | 2,000,000 |
