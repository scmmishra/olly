# Olly benchmark olly-10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T22:29:23+0000.

- Machine: olly-ch, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  140G free,  /dev/sda1, 4 CPUs.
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
| traces | 1,049,357 | 366 | 29.135 | 60.96 | 0 | 28.86 | 3.044 | 3.01 | 3.228 |
| logs | 747,802 | 273 | 43.867 | 81.198 | 0 | 44.85 | 4.591 | 3.33 | 3.281 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 657 MB on disk, 32.83 bytes per row.
- traces: 311 MB in segment files, 31.08 bytes per row.
- logs: 346 MB in segment files, 34.58 bytes per row.
- Ready 0.102 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 566 | 567 | 476 | 28.86 | 10 |
| load_logs | 751 | 751 | 647 | 44.85 | 13 |
| cold | 102 | 103 | 36 | 11.57 | 6 |
| hot | 239 | 245 | 221 | 19.86 | 6 |
| under load, common rate | 583 | 588 | 545 | 66.87 | 90 |
| under load, half of own peak | 728 | 733 | 680 | 163.03 | 90 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 6.9 | 9.0 | 9.0 | 9.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 10.3 | 36.7 | 36.7 | 36.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 7.3 | 10.6 | 10.6 | 10.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 12.0 | 14.2 | 14.2 | 14.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 38.6 | 42.5 | 42.5 | 42.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 15.8 | 17.2 | 17.2 | 17.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 80.5 | 88.1 | 88.1 | 88.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 79.1 | 85.4 | 85.4 | 85.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 75.1 | 79.5 | 79.5 | 79.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 261.8 | 285.8 | 285.8 | 285.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 11.0 | 11.8 | 11.8 | 11.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 15.2 | 17.3 | 17.3 | 17.3 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 3.1 | 3.3 | 3.3 | 3.3 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 57.5 | 64.3 | 64.3 | 64.3 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 3.0 | 3.8 | 3.8 | 3.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 118.4 | 125.8 | 125.8 | 125.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 123.4 | 131.9 | 131.9 | 131.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 3.1 | 3.5 | 3.5 | 3.5 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.0 | 1.7 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.1 | 7.5 | 8.5 | 8.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.7 | 3.3 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.0 | 3.3 | 3.3 | 3.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 9.5 | 10.6 | 10.8 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.0 | 2.2 | 2.2 | 2.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 5.7 | 19.1 | 19.3 | 19.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 6.1 | 6.8 | 7.2 | 7.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 4.3 | 6.1 | 6.3 | 6.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 89.2 | 102.7 | 103.3 | 103.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.0 | 4.8 | 5.4 | 5.4 | 9 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.0 | 4.1 | 5.3 | 5.3 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.0 | 1.2 | 1.5 | 1.5 | 1,152 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 14.2 | 16.5 | 22.0 | 22.0 | 81,800 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.0 | 1.1 | 1.2 | 1.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 27.9 | 29.0 | 31.0 | 31.0 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 20.7 | 23.8 | 24.6 | 24.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.9 | 1.0 | 1.0 | 1.0 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 2.6 | 4.9 | 4.9 | 4.9 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 5.7 | 20.4 | 20.4 | 20.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 4.3 | 7.8 | 7.8 | 7.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 6.0 | 7.9 | 7.9 | 7.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 26.9 | 31.6 | 31.6 | 31.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.2 | 5.1 | 5.1 | 5.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 12.9 | 35.0 | 35.0 | 35.0 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 8.3 | 12.1 | 12.1 | 12.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 4.7 | 6.4 | 6.4 | 6.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 97.3 | 111.0 | 111.0 | 111.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 1.2 | 1.8 | 1.8 | 1.8 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 1.3 | 2.4 | 2.4 | 2.4 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 0.6 | 2.0 | 2.0 | 2.0 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 18.3 | 25.2 | 25.2 | 25.2 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 1.0 | 2.0 | 2.0 | 2.0 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 30.5 | 32.6 | 32.6 | 32.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 23.6 | 26.1 | 26.1 | 26.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.0 | 2.2 | 2.2 | 2.2 | 10 | 0 | 0 | 0 | 0 |

Background load: 115,007 rows/s reached, 115,000 wanted, over the 90 s of the queries. The state added 11,525,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 2.6 | 9.4 | 9.4 | 9.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 10.2 | 50.3 | 50.3 | 50.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 2.2 | 5.9 | 5.9 | 5.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 4.8 | 16.4 | 16.4 | 16.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 19.9 | 90.4 | 90.4 | 90.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.4 | 9.6 | 9.6 | 9.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 24.4 | 140.6 | 140.6 | 140.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 10.2 | 58.1 | 58.1 | 58.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 6.1 | 24.8 | 24.8 | 24.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 142.6 | 231.1 | 231.1 | 231.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 1.7 | 13.6 | 13.6 | 13.6 | 6 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 2.7 | 9.5 | 9.5 | 9.5 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 0.9 | 7.0 | 7.0 | 7.0 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 26.7 | 86.3 | 86.3 | 86.3 | 81,801 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 2.0 | 10.2 | 10.2 | 10.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 38.3 | 112.2 | 112.2 | 112.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 30.2 | 83.5 | 83.5 | 83.5 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.3 | 9.4 | 9.4 | 9.4 | 10 | 0 | 0 | 0 | 0 |

Background load: 389,019 rows/s reached, 388,856 wanted, over the 90 s of the queries. The state added 39,110,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 21,525,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 49,110,000 | 10,000,000 | 10,000,000 | 10,000,000 |
