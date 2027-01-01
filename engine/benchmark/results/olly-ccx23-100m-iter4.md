# Olly benchmark olly-ccx23-100m-iter4

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2027-01-01T09:32:09+0000.

- Machine: olly-iter4, Linux 6.8.0-163-generic x86_64, AMD EPYC-Milan Processor x 4, 15.2 GB, 150G total,  141G free,  /dev/sda1, 4 CPUs.
- Commit: f4f20b9.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.763 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.97 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,032,990 | 360 | 30.831 | 65.175 | 0 | 308.66 | 3.098 | 3.19 | 3.475 |
| logs | 722,142 | 264 | 45.788 | 82.986 | 0 | 469.79 | 4.805 | 3.39 | 13.098 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 6,635 MB on disk, 33.17 bytes per row.
- traces: 3,069 MB in segment files, 30.69 bytes per row.
- logs: 3,566 MB in segment files, 35.66 bytes per row.
- Ready 0.253 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 719 | 719 | 635 | 308.66 | 97 |
| load_logs | 995 | 995 | 932 | 469.79 | 139 |
| cold | 420 | 420 | 200 | 48.97 | 20 |
| hot | 687 | 687 | 672 | 137.51 | 35 |
| under load, common rate | 1,185 | 1,185 | 1,093 | 410.57 | 581 |
| under load, half of own peak | 1,423 | 1,438 | 1,302 | 1066.08 | 581 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 2.7 | 3.8 | 3.8 | 3.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 5.3 | 14.5 | 14.5 | 14.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 3.4 | 4.6 | 4.6 | 4.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 4.8 | 6.2 | 6.2 | 6.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 15.8 | 17.7 | 17.7 | 17.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 3.8 | 4.6 | 4.6 | 4.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 64.9 | 66.4 | 66.4 | 66.4 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 59.0 | 82.2 | 82.2 | 82.2 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 4.7 | 5.4 | 5.4 | 5.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,392.0 | 1,569.2 | 1,569.2 | 1,569.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 4.1 | 4.8 | 4.8 | 4.8 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 4.4 | 5.9 | 5.9 | 5.9 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.4 | 1.6 | 1.6 | 1.6 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 17.8 | 23.1 | 23.1 | 23.1 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 1.1 | 1.3 | 1.3 | 1.3 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 449.4 | 504.8 | 504.8 | 504.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 294.5 | 308.2 | 308.2 | 308.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 1.2 | 1.3 | 1.3 | 1.3 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 0.9 | 1.6 | 1.7 | 1.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.4 | 6.2 | 6.2 | 6.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.6 | 3.6 | 3.6 | 3.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 1.8 | 2.8 | 2.8 | 2.8 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 9.0 | 9.6 | 10.8 | 10.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.6 | 2.1 | 2.4 | 2.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 33.9 | 39.1 | 42.6 | 42.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 34.2 | 36.2 | 37.8 | 37.8 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 2.8 | 3.3 | 4.8 | 4.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 821.4 | 945.4 | 950.8 | 950.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.2 | 3.6 | 4.2 | 4.2 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.0 | 3.4 | 4.1 | 4.1 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.7 | 0.8 | 0.8 | 0.8 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 4.0 | 4.5 | 8.4 | 8.4 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 240.4 | 245.8 | 246.4 | 246.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 103.2 | 107.2 | 109.4 | 109.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.4 | 0.5 | 0.5 | 0.5 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.3 | 4.7 | 6.5 | 6.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.7 | 9.6 | 10.4 | 10.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.2 | 3.9 | 5.2 | 5.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.2 | 4.3 | 7.3 | 7.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 10.2 | 16.6 | 20.0 | 20.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 1.9 | 2.6 | 3.5 | 3.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 36.5 | 63.4 | 63.8 | 63.8 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 38.1 | 60.7 | 67.7 | 67.7 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 1.5 | 2.3 | 2.9 | 2.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 922.4 | 1,154.3 | 1,281.4 | 1,281.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 1.6 | 3.7 | 4.2 | 4.2 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 1.5 | 2.2 | 3.5 | 3.5 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.5 | 2.0 | 3.1 | 3.1 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 4.8 | 9.3 | 13.9 | 13.9 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.5 | 0.6 | 0.7 | 0.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 267.5 | 368.5 | 382.4 | 382.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 116.0 | 205.9 | 241.5 | 241.5 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.5 | 0.9 | 1.4 | 1.4 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,997 rows/s reached, 115,000 wanted, over the 581 s of the queries. The state added 68,015,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.6 | 8.0 | 9.6 | 9.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.8 | 25.3 | 35.9 | 35.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.5 | 5.4 | 11.8 | 11.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.8 | 12.3 | 13.0 | 13.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 11.8 | 30.5 | 32.2 | 32.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.0 | 3.6 | 5.3 | 5.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 48.8 | 90.2 | 111.6 | 111.6 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 49.7 | 105.7 | 108.9 | 108.9 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 2.4 | 4.8 | 5.2 | 5.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,559.4 | 2,024.5 | 2,036.8 | 2,036.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 2.5 | 4.9 | 7.8 | 7.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 2.5 | 8.0 | 15.0 | 15.0 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.9 | 5.1 | 8.7 | 8.7 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 11.5 | 28.9 | 33.9 | 33.9 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 0.7 | 5.1 | 5.4 | 5.4 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 496.2 | 538.3 | 613.7 | 613.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 226.9 | 291.7 | 296.1 | 296.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 0.6 | 3.4 | 16.1 | 16.1 | 10 | 0 | 0 | 0 | 0 |

Background load: 375,502 rows/s reached, 375,513 wanted, over the 581 s of the queries. The state added 221,930,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 168,015,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 321,930,000 | 100,000,000 | 100,000,000 | 100,000,000 |
