# Olly benchmark olly-10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T21:06:48+0000.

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
| traces | 1,063,032 | 371 | 29.51 | 61.057 | 0 | 29.02 | 3.061 | 3.07 | 3.228 |
| logs | 749,273 | 274 | 43.891 | 77.871 | 0 | 44.56 | 4.593 | 3.33 | 3.336 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 657 MB on disk, 32.84 bytes per row.
- traces: 311 MB in segment files, 31.08 bytes per row.
- logs: 346 MB in segment files, 34.58 bytes per row.
- Ready 0.102 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 594 | 595 | 491 | 29.02 | 9 |
| load_logs | 761 | 761 | 654 | 44.56 | 13 |
| cold | 101 | 101 | 36 | 11.45 | 6 |
| hot | 222 | 227 | 198 | 17.8 | 5 |
| under load, common rate | 822 | 827 | 756 | 410.17 | 120 |
| under load, half of own peak | 938 | 940 | 893 | 417.58 | 120 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 6.5 | 7.9 | 7.9 | 7.9 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 12.0 | 35.2 | 35.2 | 35.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 7.2 | 8.7 | 8.7 | 8.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 14.5 | 18.0 | 18.0 | 18.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 38.6 | 43.3 | 43.3 | 43.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 14.6 | 16.7 | 16.7 | 16.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 78.5 | 104.5 | 104.5 | 104.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 88.7 | 94.7 | 94.7 | 94.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 67.8 | 77.2 | 77.2 | 77.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 283.4 | 287.8 | 287.8 | 287.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 10.9 | 11.4 | 11.4 | 11.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 16.4 | 17.2 | 17.2 | 17.2 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 3.2 | 3.5 | 3.5 | 3.5 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 55.5 | 65.7 | 65.7 | 65.7 | 81,803 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 3.1 | 3.2 | 3.2 | 3.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 118.1 | 122.4 | 122.4 | 122.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 115.4 | 136.9 | 136.9 | 136.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 2.9 | 3.0 | 3.0 | 3.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. The p95 of 5 samples is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.9 | 2.1 | 2.1 | 2.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.4 | 8.0 | 8.3 | 8.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.7 | 3.3 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.0 | 3.4 | 4.1 | 4.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 9.5 | 11.1 | 11.9 | 11.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.8 | 2.0 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 5.7 | 19.3 | 19.8 | 19.8 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 6.3 | 7.0 | 7.0 | 7.0 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 4.6 | 6.3 | 7.1 | 7.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 88.8 | 102.5 | 102.6 | 102.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.0 | 3.6 | 3.7 | 3.7 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.0 | 3.6 | 3.7 | 3.7 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.0 | 1.2 | 1.3 | 1.3 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 14.3 | 17.9 | 21.7 | 21.7 | 81,804 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.0 | 1.1 | 1.6 | 1.6 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 27.8 | 28.7 | 28.8 | 28.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 20.9 | 25.6 | 25.9 | 25.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.9 | 1.0 | 1.7 | 1.7 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 560 | 1.1 | 2.5 | 5.5 | 8.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 560 | 2.9 | 9.1 | 12.7 | 36.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 560 | 1.5 | 2.8 | 6.5 | 10.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 560 | 2.3 | 4.7 | 10.7 | 14.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 560 | 10.6 | 14.4 | 40.1 | 46.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 559 | 1.9 | 3.5 | 6.4 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 559 | 6.4 | 22.3 | 30.1 | 78.3 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 559 | 6.9 | 10.3 | 29.1 | 32.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 559 | 4.5 | 8.5 | 22.1 | 27.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 559 | 97.5 | 129.6 | 238.8 | 279.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 559 | 1.9 | 4.2 | 6.4 | 10.0 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 559 | 2.1 | 4.3 | 6.5 | 10.2 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 559 | 0.7 | 1.3 | 3.1 | 3.7 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 559 | 15.8 | 21.2 | 69.8 | 78.9 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 559 | 1.1 | 2.1 | 5.9 | 11.1 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 559 | 30.2 | 35.5 | 80.3 | 109.0 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 559 | 23.2 | 28.7 | 63.2 | 82.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 559 | 1.0 | 2.1 | 5.4 | 11.8 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,947 rows/s reached, 115,000 wanted, for 130 s. It added 14,955,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 335 | 1.5 | 5.4 | 11.2 | 17.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 335 | 4.0 | 19.5 | 45.6 | 55.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 335 | 1.9 | 7.1 | 12.5 | 17.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 335 | 3.2 | 14.3 | 19.5 | 27.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 335 | 13.7 | 59.4 | 84.5 | 115.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 335 | 2.6 | 8.5 | 11.4 | 16.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 335 | 9.2 | 71.6 | 122.2 | 186.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 335 | 9.3 | 42.0 | 52.3 | 55.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 335 | 6.0 | 28.8 | 43.1 | 56.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 335 | 127.0 | 296.7 | 398.3 | 452.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 335 | 2.1 | 6.5 | 10.5 | 14.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 335 | 2.3 | 9.0 | 13.0 | 17.1 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 335 | 0.9 | 3.4 | 5.8 | 7.9 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 335 | 22.0 | 94.8 | 120.3 | 132.5 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 335 | 1.6 | 8.7 | 12.5 | 15.0 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 335 | 37.1 | 138.8 | 161.4 | 186.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 335 | 30.1 | 105.2 | 137.9 | 153.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 334 | 1.5 | 7.1 | 11.4 | 13.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 374,578 rows/s reached, 374,636 wanted, for 130 s. It added 48,760,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 24,955,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 73,715,000 | 10,000,000 | 10,000,000 | 10,000,000 |
