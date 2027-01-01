# Olly benchmark olly-ccx23-hard-10m

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `hard`. Started 2027-01-01T01:12:01+0000.

- Machine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04, 4 CPUs.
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
| traces | 897,263 | 329 | 34.928 | 63.685 | 0 | 35.89 | 3.755 | 3.19 | 3.231 |
| logs | 378,492 | 196 | 77.999 | 131.614 | 16 | 91.0 | 9.852 | 3.44 | 4.935 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 1,538 MB on disk, 76.88 bytes per row.
- traces: 377 MB in segment files, 37.73 bytes per row.
- logs: 1,160 MB in segment files, 116.01 bytes per row.
- Ready 0.154 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 650 | 651 | 548 | 35.89 | 11 |
| load_logs | 2,158 | 2,163 | 1,762 | 91.0 | 26 |
| cold | 139 | 139 | 42 | 357.48 | 105 |
| hot | 422 | 427 | 406 | 997.96 | 252 |
| under load, common rate | 1,603 | 1,608 | 1,449 | 1677.87 | 592 |
| under load, half of own peak | 2,086 | 2,102 | 1,835 | 2134.11 | 599 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 20.2 | 42.4 | 42.4 | 42.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 49.8 | 124.8 | 124.8 | 124.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 38.0 | 41.2 | 41.2 | 41.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 43.7 | 68.3 | 68.3 | 68.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 116.2 | 132.2 | 132.2 | 132.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 30.3 | 42.3 | 42.3 | 42.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 1,597.4 | 1,631.5 | 1,631.5 | 1,631.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 3,107.3 | 3,137.9 | 3,137.9 | 3,137.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 3,104.9 | 3,151.1 | 3,151.1 | 3,151.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,621.9 | 1,669.1 | 1,669.1 | 1,669.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 12.8 | 15.3 | 15.3 | 15.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 16.0 | 30.3 | 30.3 | 30.3 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 3.5 | 3.9 | 3.9 | 3.9 | 1,174 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 69.3 | 71.0 | 71.0 | 71.0 | 83,547 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 42.7 | 46.9 | 46.9 | 46.9 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 124.2 | 131.6 | 131.6 | 131.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 178.7 | 202.6 | 202.6 | 202.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 108.3 | 135.8 | 135.8 | 135.8 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 5.1 | 9.9 | 11.3 | 11.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 11.0 | 59.4 | 61.5 | 61.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 7.5 | 11.4 | 12.0 | 12.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 10.4 | 20.7 | 21.8 | 21.8 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 57.3 | 63.5 | 65.9 | 65.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 9.6 | 10.5 | 10.7 | 10.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 1,232.8 | 1,253.9 | 1,254.0 | 1,254.0 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 2,784.7 | 2,791.6 | 2,793.7 | 2,793.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 2,786.3 | 2,792.3 | 2,792.3 | 2,792.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,356.0 | 1,408.7 | 1,409.4 | 1,409.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.5 | 4.6 | 5.1 | 5.1 | 9 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.2 | 4.6 | 5.5 | 5.5 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.6 | 1.0 | 1.1 | 1.1 | 1,178 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 14.6 | 16.6 | 18.7 | 18.7 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 2.3 | 2.8 | 2.8 | 2.8 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 27.8 | 29.2 | 30.7 | 30.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 69.6 | 70.7 | 71.3 | 71.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 29.3 | 30.6 | 31.1 | 31.1 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 13.5 | 35.7 | 66.8 | 66.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 31.2 | 89.9 | 149.6 | 149.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 16.9 | 34.8 | 52.4 | 52.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 17.6 | 47.2 | 55.5 | 55.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 73.2 | 179.9 | 199.6 | 199.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 11.9 | 30.5 | 34.9 | 34.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 1,781.4 | 1,864.4 | 1,899.8 | 1,899.8 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 4,002.3 | 4,191.7 | 4,196.2 | 4,196.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 4,040.9 | 4,227.4 | 4,339.0 | 4,339.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,992.1 | 2,249.0 | 2,265.6 | 2,265.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.8 | 4.7 | 6.2 | 6.2 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 2.5 | 7.6 | 13.6 | 13.6 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.8 | 1.8 | 1.9 | 1.9 | 1,174 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 20.3 | 88.1 | 90.3 | 90.3 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 3.0 | 21.0 | 21.1 | 21.1 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 32.3 | 94.0 | 95.5 | 95.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 81.8 | 210.9 | 254.1 | 254.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 33.4 | 99.0 | 109.3 | 109.3 | 20 | 0 | 0 | 0 | 0 |

Background load: 114,999 rows/s reached, 115,000 wanted, over the 592 s of the queries. The state added 69,300,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 13.8 | 40.8 | 58.7 | 58.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 29.2 | 233.3 | 239.4 | 239.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 13.2 | 48.3 | 51.6 | 51.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 17.1 | 47.2 | 52.1 | 52.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 82.8 | 246.9 | 254.4 | 254.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 12.9 | 49.6 | 61.3 | 61.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 2,480.4 | 2,714.8 | 2,764.1 | 2,764.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 6,004.0 | 6,122.5 | 6,151.1 | 6,151.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 6,005.4 | 6,225.4 | 6,366.0 | 6,366.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 3,150.0 | 3,344.3 | 3,380.1 | 3,380.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 5.0 | 10.1 | 11.3 | 11.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 7.5 | 18.0 | 31.1 | 31.1 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.6 | 5.5 | 7.6 | 7.6 | 1,176 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 85.5 | 134.5 | 140.2 | 140.2 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 14.2 | 25.1 | 29.3 | 29.3 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 101.6 | 165.2 | 174.9 | 174.9 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 200.0 | 299.6 | 306.0 | 306.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 54.8 | 152.6 | 158.4 | 158.4 | 20 | 0 | 0 | 0 | 0 |

Background load: 196,817 rows/s reached, 196,815 wanted, over the 599 s of the queries. The state added 119,835,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 79,300,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 129,835,000 | 10,000,000 | 10,000,000 | 10,000,000 |
