# Olly benchmark olly-ccx23-hard-100m-iter4

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `hard`. Started 2027-01-01T09:59:03+0000.

- Machine: olly-iter4, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1, 4 CPUs.
- Commit: f4f20b9.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Problems

- the background load reached only 142,920 rows/s while the queries ran, and 154,317 are needed

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 519.117 | 847.517 | 1005.437 | 8.621 | 2441 |
| traces | 366.53 | 786.762 | 866.751 | 14.15 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 866,395 | 318 | 36.318 | 66.069 | 0 | 378.02 | 3.849 | 3.27 | 8.836 |
| logs | 308,634 | 160 | 86.941 | 144.544 | 437 | 1142.45 | 11.809 | 3.53 | 32.643 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 15,566 MB on disk, 77.83 bytes per row.
- traces: 3,739 MB in segment files, 37.39 bytes per row.
- logs: 11,827 MB in segment files, 118.27 bytes per row.
- Ready 0.303 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 822 | 849 | 736 | 378.02 | 115 |
| load_logs | 2,343 | 2,370 | 2,184 | 1142.45 | 324 |
| cold | 422 | 423 | 259 | 569.31 | 156 |
| hot | 938 | 939 | 902 | 1603.59 | 411 |
| under load, common rate | 2,177 | 2,180 | 2,056 | 2549.45 | 673 |
| under load, half of own peak | 4,084 | 4,103 | 3,768 | 3164.0 | 847 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 3.7 | 8.6 | 8.6 | 8.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 22.5 | 72.8 | 72.8 | 72.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 17.4 | 18.3 | 18.3 | 18.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 19.9 | 35.7 | 35.7 | 35.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 75.9 | 79.3 | 79.3 | 79.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 6.9 | 8.3 | 8.3 | 8.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 504.8 | 515.1 | 515.1 | 515.1 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 474.0 | 478.5 | 478.5 | 478.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 15.9 | 23.3 | 23.3 | 23.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 12,596.9 | 13,871.9 | 13,871.9 | 13,871.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 4.1 | 5.4 | 5.4 | 5.4 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 8.6 | 10.3 | 10.3 | 10.3 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 2.0 | 2.1 | 2.1 | 2.1 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 21.1 | 24.3 | 24.3 | 24.3 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 1.4 | 1.6 | 1.6 | 1.6 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 448.4 | 472.7 | 472.7 | 472.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 882.9 | 960.4 | 960.4 | 960.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.4 | 1.8 | 1.8 | 1.8 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.0 | 7.7 | 8.7 | 8.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 11.1 | 49.9 | 51.5 | 51.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 8.4 | 11.4 | 11.9 | 11.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 9.1 | 13.5 | 13.6 | 13.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 51.7 | 59.2 | 59.6 | 59.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.5 | 3.0 | 3.1 | 3.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 425.8 | 434.2 | 434.6 | 434.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 398.9 | 406.6 | 407.5 | 407.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 5.2 | 7.2 | 9.1 | 9.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 11,642.7 | 12,711.4 | 12,774.7 | 12,774.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.2 | 3.6 | 3.6 | 3.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.1 | 4.1 | 4.3 | 4.3 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.7 | 1.0 | 1.0 | 1.0 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 6.7 | 9.2 | 10.8 | 10.8 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.6 | 0.6 | 0.7 | 0.7 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 239.0 | 245.9 | 252.4 | 252.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 603.5 | 618.8 | 619.9 | 619.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.6 | 0.7 | 0.8 | 0.8 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 2.0 | 15.0 | 15.3 | 15.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 16.6 | 61.2 | 109.8 | 109.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 13.1 | 21.9 | 22.5 | 22.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 16.9 | 26.7 | 32.3 | 32.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 87.3 | 113.3 | 118.9 | 118.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 4.2 | 6.3 | 6.5 | 6.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 672.0 | 830.1 | 834.1 | 834.1 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 644.1 | 781.9 | 784.5 | 784.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 8.9 | 14.8 | 18.0 | 18.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 19,467.9 | 20,901.8 | 20,953.9 | 20,953.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 4.7 | 7.7 | 8.6 | 8.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 4.6 | 8.5 | 8.7 | 8.7 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.8 | 3.3 | 4.2 | 4.2 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 10.9 | 21.0 | 23.1 | 23.1 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.0 | 2.0 | 2.5 | 2.5 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 381.2 | 452.2 | 517.8 | 517.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 996.0 | 1,121.5 | 1,169.8 | 1,169.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.9 | 2.5 | 4.2 | 4.2 | 20 | 0 | 0 | 0 | 0 |

Background load: 114,998 rows/s reached, 115,000 wanted, over the 673 s of the queries. The state added 78,545,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 2.5 | 16.5 | 79.0 | 79.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 28.0 | 210.6 | 216.5 | 216.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 23.1 | 69.2 | 97.5 | 97.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 19.2 | 112.4 | 131.4 | 131.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 106.1 | 228.6 | 285.4 | 285.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 4.8 | 12.1 | 15.0 | 15.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 788.6 | 1,296.7 | 1,491.3 | 1,491.3 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 830.0 | 1,275.3 | 1,315.0 | 1,315.0 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 10.4 | 45.8 | 61.8 | 61.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 23,934.5 | 26,118.7 | 26,507.6 | 26,507.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 4.8 | 24.7 | 32.5 | 32.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 5.1 | 28.9 | 30.1 | 30.1 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 2.5 | 9.6 | 25.6 | 25.6 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 14.1 | 66.3 | 78.7 | 78.7 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.3 | 6.4 | 7.6 | 7.6 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 437.1 | 799.2 | 963.3 | 963.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 1,505.0 | 2,297.5 | 2,316.4 | 2,316.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 1.3 | 6.0 | 9.7 | 9.7 | 20 | 0 | 0 | 0 | 0 |

Background load: 142,920 rows/s reached, 160,489 wanted, over the 847 s of the queries. The state added 122,660,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 178,545,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 222,660,000 | 100,000,000 | 100,000,000 | 100,000,000 |
