# Olly benchmark olly-ccx23-100m-iter5

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2027-01-01T14:53:32+0000.

- Machine: olly-iter5, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1, 4 CPUs.
- Commit: 16c6b91.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.763 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.97 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,101,376 | 384 | 28.63 | 61.127 | 0 | 282.9 | 2.836 | 3.11 | 3.425 |
| logs | 701,707 | 256 | 47.673 | 83.584 | 0 | 486.32 | 4.961 | 3.41 | 12.093 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 6,470 MB on disk, 32.35 bytes per row.
- traces: 2,918 MB in segment files, 29.18 bytes per row.
- logs: 3,551 MB in segment files, 35.51 bytes per row.
- Ready 0.253 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 647 | 647 | 587 | 282.9 | 91 |
| load_logs | 1,019 | 1,019 | 947 | 486.32 | 143 |
| cold | 308 | 309 | 195 | 40.03 | 18 |
| hot | 413 | 413 | 407 | 121.26 | 31 |
| under load, common rate | 886 | 886 | 830 | 392.4 | 581 |
| under load, half of own peak | 1,217 | 1,217 | 1,093 | 1023.86 | 581 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 2.1 | 3.0 | 3.0 | 3.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 4.2 | 10.4 | 10.4 | 10.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 2.6 | 3.1 | 3.1 | 3.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 4.2 | 5.1 | 5.1 | 5.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 14.4 | 18.6 | 18.6 | 18.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.6 | 3.9 | 3.9 | 3.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 59.6 | 69.3 | 69.3 | 69.3 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 45.7 | 57.9 | 57.9 | 57.9 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 3.8 | 4.5 | 4.5 | 4.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,160.5 | 1,357.9 | 1,357.9 | 1,357.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 3.7 | 3.9 | 3.9 | 3.9 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.1 | 7.6 | 7.6 | 7.6 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.2 | 1.3 | 1.3 | 1.3 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 18.1 | 22.4 | 22.4 | 22.4 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 1.0 | 4.8 | 4.8 | 4.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 449.6 | 470.2 | 470.2 | 470.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 290.2 | 302.6 | 302.6 | 302.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.9 | 1.3 | 1.4 | 1.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.9 | 4.7 | 5.3 | 5.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.8 | 2.9 | 3.1 | 3.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.6 | 2.4 | 2.6 | 2.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 7.2 | 8.5 | 8.5 | 8.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.5 | 1.7 | 2.0 | 2.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 30.4 | 37.7 | 37.8 | 37.8 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 21.5 | 25.1 | 25.9 | 25.9 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 3.1 | 3.6 | 5.7 | 5.7 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 659.2 | 825.6 | 830.3 | 830.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.2 | 4.4 | 7.6 | 7.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.1 | 3.5 | 3.7 | 3.7 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.7 | 0.9 | 1.1 | 1.1 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 4.2 | 4.7 | 9.8 | 9.8 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.5 | 1.2 | 1.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 249.1 | 252.7 | 253.5 | 253.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 107.9 | 112.5 | 113.0 | 113.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.2 | 3.2 | 31.5 | 31.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 1.7 | 5.8 | 31.9 | 31.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 0.9 | 3.7 | 42.5 | 42.5 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.8 | 6.2 | 35.0 | 35.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 8.4 | 17.0 | 111.2 | 111.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.6 | 3.1 | 10.7 | 10.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 31.1 | 65.2 | 69.9 | 69.9 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 24.0 | 47.3 | 52.5 | 52.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1.3 | 2.5 | 2.5 | 2.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 723.2 | 983.0 | 1,011.7 | 1,011.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.3 | 2.1 | 4.5 | 4.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.4 | 2.7 | 3.0 | 3.0 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 0.7 | 0.9 | 0.9 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 5.2 | 9.4 | 10.9 | 10.9 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.7 | 0.7 | 0.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 270.7 | 379.6 | 410.2 | 410.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 119.3 | 161.7 | 170.7 | 170.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.4 | 0.6 | 0.9 | 0.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 115,000 rows/s reached, 115,000 wanted, over the 581 s of the queries. The state added 67,995,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.4 | 6.2 | 10.3 | 10.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.3 | 14.1 | 18.2 | 18.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.3 | 4.2 | 4.9 | 4.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.1 | 8.7 | 9.5 | 9.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 9.4 | 28.1 | 29.3 | 29.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.8 | 6.2 | 7.0 | 7.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 44.7 | 89.1 | 94.5 | 94.5 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 31.3 | 66.5 | 68.0 | 68.0 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1.6 | 3.9 | 4.6 | 4.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,102.1 | 1,565.6 | 1,628.7 | 1,628.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 2.0 | 5.8 | 8.1 | 8.1 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 2.1 | 6.3 | 6.5 | 6.5 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.8 | 3.3 | 5.5 | 5.5 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 10.1 | 27.7 | 45.6 | 45.6 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.7 | 4.7 | 5.3 | 5.3 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 496.4 | 588.1 | 678.3 | 678.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 237.5 | 317.4 | 435.8 | 435.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.6 | 4.0 | 6.1 | 6.1 | 10 | 0 | 0 | 0 | 0 |

Background load: 364,868 rows/s reached, 364,887 wanted, over the 581 s of the queries. The state added 215,560,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 167,995,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 315,560,000 | 100,000,000 | 100,000,000 | 100,000,000 |
