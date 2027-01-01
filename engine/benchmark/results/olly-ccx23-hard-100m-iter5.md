# Olly benchmark olly-ccx23-hard-100m-iter5

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `hard`. Started 2027-01-01T15:20:11+0000.

- Machine: olly-iter5, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1, 4 CPUs.
- Commit: 16c6b91.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 519.117 | 847.517 | 1005.437 | 8.621 | 2441 |
| traces | 366.53 | 786.762 | 866.751 | 14.15 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 973,896 | 357 | 31.707 | 63.221 | 0 | 323.97 | 3.252 | 3.15 | 3.324 |
| logs | 335,588 | 174 | 90.427 | 148.61 | 155 | 1040.6 | 10.711 | 3.49 | 27.171 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 11,370 MB on disk, 56.85 bytes per row.
- traces: 3,513 MB in segment files, 35.13 bytes per row.
- logs: 7,857 MB in segment files, 78.57 bytes per row.
- Ready 0.356 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 684 | 684 | 608 | 323.97 | 103 |
| load_logs | 2,178 | 2,178 | 1,995 | 1040.6 | 298 |
| cold | 280 | 281 | 238 | 190.11 | 61 |
| hot | 392 | 392 | 386 | 532.65 | 135 |
| under load, common rate | 1,427 | 1,437 | 1,346 | 1153.63 | 586 |
| under load, half of own peak | 1,778 | 1,778 | 1,611 | 1534.55 | 589 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 4.4 | 8.7 | 8.7 | 8.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 6.0 | 19.2 | 19.2 | 19.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 4.3 | 10.4 | 10.4 | 10.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 6.3 | 11.3 | 11.3 | 11.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 20.3 | 22.7 | 22.7 | 22.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.3 | 13.3 | 13.3 | 13.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 96.2 | 106.6 | 106.6 | 106.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 78.3 | 85.0 | 85.0 | 85.0 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 7.5 | 11.3 | 11.3 | 11.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 4,169.4 | 5,232.7 | 5,232.7 | 5,232.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 3.8 | 4.3 | 4.3 | 4.3 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.8 | 10.2 | 10.2 | 10.2 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.4 | 1.9 | 1.9 | 1.9 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 20.0 | 26.2 | 26.2 | 26.2 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 1.3 | 1.4 | 1.4 | 1.4 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 464.7 | 480.3 | 480.3 | 480.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 891.2 | 924.0 | 924.0 | 924.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.3 | 1.4 | 1.4 | 1.4 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.5 | 2.1 | 2.4 | 2.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.7 | 6.4 | 6.8 | 6.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 2.9 | 4.1 | 4.4 | 4.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.5 | 3.3 | 3.4 | 3.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 10.4 | 12.4 | 12.7 | 12.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.4 | 5.2 | 5.4 | 5.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 48.5 | 53.6 | 54.6 | 54.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 37.7 | 41.2 | 45.1 | 45.1 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 5.1 | 5.8 | 6.8 | 6.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 3,297.1 | 4,163.8 | 4,264.1 | 4,264.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.2 | 3.6 | 3.6 | 3.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.0 | 4.6 | 5.6 | 5.6 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.0 | 1.3 | 1.4 | 1.4 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 6.9 | 8.1 | 12.2 | 12.2 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.6 | 0.7 | 0.7 | 0.7 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 246.8 | 250.2 | 250.4 | 250.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 618.6 | 630.1 | 630.3 | 630.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.6 | 0.7 | 0.9 | 0.9 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.9 | 6.3 | 12.1 | 12.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 3.2 | 16.2 | 22.3 | 22.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 2.7 | 8.4 | 12.1 | 12.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 3.1 | 9.0 | 9.6 | 9.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 13.2 | 32.4 | 33.6 | 33.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.6 | 7.6 | 9.7 | 9.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 55.0 | 99.5 | 99.6 | 99.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 44.8 | 86.9 | 92.6 | 92.6 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 4.5 | 9.4 | 10.6 | 10.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 4,789.1 | 6,297.0 | 6,305.5 | 6,305.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 4.4 | 8.2 | 8.4 | 8.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 4.6 | 7.4 | 8.4 | 8.4 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.5 | 2.8 | 2.9 | 2.9 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 14.0 | 18.4 | 23.9 | 23.9 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.1 | 2.6 | 4.7 | 4.7 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 435.5 | 506.7 | 510.8 | 510.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 888.0 | 1,187.9 | 1,202.5 | 1,202.5 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.7 | 1.5 | 4.1 | 4.1 | 20 | 0 | 0 | 0 | 0 |

Background load: 114,991 rows/s reached, 115,000 wanted, over the 586 s of the queries. The state added 68,585,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 2.1 | 7.3 | 8.6 | 8.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 5.9 | 15.6 | 29.9 | 29.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 3.2 | 8.6 | 10.8 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 3.0 | 15.6 | 16.7 | 16.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 13.1 | 40.1 | 49.5 | 49.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.2 | 17.9 | 29.4 | 29.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 61.0 | 118.4 | 123.8 | 123.8 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 49.4 | 89.3 | 90.1 | 90.1 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 5.7 | 14.3 | 15.9 | 15.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 6,513.0 | 8,754.4 | 8,926.0 | 8,926.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 8.8 | 23.6 | 31.0 | 31.0 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 8.1 | 26.4 | 27.6 | 27.6 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 2.2 | 13.0 | 14.3 | 14.3 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 19.7 | 55.0 | 57.4 | 57.4 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 1.3 | 7.4 | 9.3 | 9.3 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 540.4 | 879.1 | 900.2 | 900.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 1,370.0 | 1,604.2 | 1,652.9 | 1,652.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 1.0 | 1.5 | 2.7 | 2.7 | 20 | 0 | 0 | 0 | 0 |

Background load: 174,495 rows/s reached, 174,505 wanted, over the 589 s of the queries. The state added 104,490,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 168,585,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 204,490,000 | 100,000,000 | 100,000,000 | 100,000,000 |
