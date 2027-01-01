# Olly benchmark olly-ccx23-100m-run3

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T23:05:22+0000.

- Machine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04, 4 CPUs.
- Commit: 56803a1.
- Durability: the server syncs its write-ahead log before it acknowledges a batch.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.763 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.97 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,051,139 | 367 | 29.96 | 59.993 | 0 | 302.18 | 3.035 | 3.17 | 3.475 |
| logs | 725,116 | 265 | 45.641 | 81.089 | 0 | 466.16 | 4.673 | 3.38 | 3.678 |

After each load the server flushes all rows, restarts and merges. CPU us/row and the settle time include that. The other columns do not.

## Disk

- 6,468 MB on disk, 32.34 bytes per row.
- traces: 3,061 MB in segment files, 30.61 bytes per row.
- logs: 3,406 MB in segment files, 34.06 bytes per row.
- Ready 0.354 s after the start.

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 726 | 726 | 629 | 302.18 | 95 |
| load_logs | 1,012 | 1,022 | 964 | 466.16 | 138 |
| cold | 793 | 794 | 260 | 87.41 | 31 |
| hot | 984 | 989 | 969 | 154.97 | 40 |
| under load, common rate | 1,431 | 1,436 | 1,365 | 408.57 | 582 |
| under load, half of own peak | 1,774 | 1,780 | 1,680 | 1032.67 | 581 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 3.1 | 3.6 | 3.6 | 3.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 5.0 | 12.7 | 12.7 | 12.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 3.4 | 4.1 | 4.1 | 4.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 5.1 | 6.4 | 6.4 | 6.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 16.7 | 17.8 | 17.8 | 17.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 9.5 | 10.4 | 10.4 | 10.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 305.6 | 472.3 | 472.3 | 472.3 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 319.6 | 327.8 | 327.8 | 327.8 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 276.1 | 294.8 | 294.8 | 294.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,542.1 | 1,692.6 | 1,692.6 | 1,692.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 21.9 | 31.7 | 31.7 | 31.7 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 27.0 | 29.0 | 29.0 | 29.0 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 1.7 | 1.8 | 1.8 | 1.8 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 40.0 | 44.8 | 44.8 | 44.8 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 6.9 | 7.1 | 7.1 | 7.1 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 461.6 | 476.3 | 476.3 | 476.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 298.8 | 304.9 | 304.9 | 304.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 6.8 | 7.0 | 7.0 | 7.0 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.1 | 1.7 | 1.8 | 1.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.7 | 6.0 | 6.5 | 6.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.7 | 3.1 | 3.2 | 3.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.0 | 2.9 | 3.0 | 3.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 9.3 | 11.7 | 14.5 | 14.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.2 | 2.6 | 2.7 | 2.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 63.2 | 229.8 | 267.8 | 267.8 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 61.7 | 64.7 | 66.1 | 66.1 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 35.8 | 50.1 | 53.7 | 53.7 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 784.5 | 916.8 | 1,001.3 | 1,001.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 3.5 | 4.1 | 4.6 | 4.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.7 | 4.4 | 4.6 | 4.6 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.0 | 1.1 | 1.1 | 1.1 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 20.6 | 23.6 | 29.1 | 29.1 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 6.3 | 7.3 | 7.8 | 7.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 243.7 | 247.1 | 261.2 | 261.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 107.3 | 112.6 | 120.4 | 120.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 6.3 | 7.1 | 7.6 | 7.6 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.3 | 3.2 | 8.0 | 8.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 2.2 | 14.0 | 15.2 | 15.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.3 | 3.7 | 6.4 | 6.4 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 2.2 | 10.3 | 10.9 | 10.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 11.5 | 19.6 | 39.1 | 39.1 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.5 | 4.0 | 4.7 | 4.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 68.2 | 246.8 | 366.9 | 366.9 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 68.1 | 104.6 | 167.0 | 167.0 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 38.0 | 69.2 | 72.1 | 72.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 862.1 | 1,256.3 | 1,297.2 | 1,297.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 2.7 | 9.4 | 10.6 | 10.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 3.2 | 10.8 | 11.3 | 11.3 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 0.9 | 1.5 | 2.5 | 2.5 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 25.0 | 92.2 | 106.1 | 106.1 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 7.1 | 28.9 | 35.9 | 35.9 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 269.1 | 383.7 | 397.2 | 397.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 118.0 | 282.2 | 317.2 | 317.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 7.7 | 27.3 | 31.3 | 31.3 | 10 | 0 | 0 | 0 | 0 |

Background load: 115,000 rows/s reached, 115,000 wanted, over the 582 s of the queries. The state added 68,050,000 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 1.6 | 6.6 | 7.6 | 7.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 3.3 | 16.0 | 29.5 | 29.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 1.5 | 6.9 | 11.0 | 11.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 3.1 | 11.9 | 13.1 | 13.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 11.7 | 62.5 | 66.8 | 66.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 2.5 | 8.4 | 10.5 | 10.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 107.9 | 497.5 | 529.8 | 529.8 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 88.9 | 242.9 | 329.5 | 329.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 52.5 | 188.0 | 253.5 | 253.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,509.4 | 1,948.7 | 1,985.5 | 1,985.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 5.0 | 15.3 | 15.5 | 15.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 8.6 | 26.2 | 29.4 | 29.4 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 1.4 | 6.4 | 8.3 | 8.3 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 53.3 | 158.3 | 163.8 | 163.8 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 14.5 | 65.1 | 67.5 | 67.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 405.6 | 611.1 | 653.4 | 653.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 193.9 | 445.5 | 446.7 | 446.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 12.8 | 75.2 | 96.0 | 96.0 | 10 | 0 | 0 | 0 | 0 |

Background load: 377,060 rows/s reached, 377,060 wanted, over the 581 s of the queries. The state added 222,940,000 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 168,050,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 322,940,000 | 100,000,000 | 100,000,000 | 100,000,000 |
