# ClickHouse benchmark tuned-ccx23-hard-10m, profile tuned

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `hard`. Started 2027-01-01T00:34:34+0000.

- Machine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: `tuned-schema.sql`. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13813550884, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 858,190 | 73 | 2186.055 | 3057.012 | 45.72 | 5.743 | 3.92 | 4.535 |
| logs | 304,982 | 45 | 6116.888 | 8289.622 | 128.36 | 13.616 | 3.91 | 5.044 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Disk

- 2,223 MB in active parts, 111.14 bytes per row.
- logs: 1,558 MB, 155.83 bytes per row.
- traces: 665 MB, 66.45 bytes per row.
- 4,180 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 2.08 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 18 | 1,558 | 155.83 | 966 | 590 | 1 |
| otel_traces | 10,000,000 | 7 | 665 | 66.45 | 664 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 4,085 | 4,096 | 3,347 | 45.72 | 12 |
| load_logs | 6,287 | 6,579 | 5,185 | 128.36 | 33 |
| cold | 833 | 833 | 784 | 80.21 | 28 |
| hot | 921 | 923 | 882 | 192.98 | 55 |
| under load, common rate | 2,414 | 2,686 | 1,627 | 1428.82 | 585 |
| under load, half of own peak | 4,193 | 4,195 | 2,706 | 2238.04 | 603 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 38.5 | 57.4 | 57.4 | 57.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 68.8 | 118.1 | 118.1 | 118.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 21.6 | 31.8 | 31.8 | 31.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 45.0 | 65.7 | 65.7 | 65.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 168.0 | 208.1 | 208.1 | 208.1 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 64.2 | 71.5 | 71.5 | 71.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 89.5 | 97.9 | 97.9 | 97.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 74.8 | 80.5 | 80.5 | 80.5 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 40.9 | 45.3 | 45.3 | 45.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,209.2 | 1,246.6 | 1,246.6 | 1,246.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 22.1 | 29.3 | 29.3 | 29.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 36.8 | 47.2 | 47.2 | 47.2 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 11.5 | 17.3 | 17.3 | 17.3 | 1,174 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 58.3 | 62.6 | 62.6 | 62.6 | 83,547 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 28.1 | 40.4 | 40.4 | 40.4 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 136.3 | 141.5 | 141.5 | 141.5 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 595.1 | 598.6 | 598.6 | 598.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 27.2 | 33.9 | 33.9 | 33.9 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 13.1 | 23.1 | 35.5 | 35.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 23.6 | 53.9 | 68.0 | 68.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 11.4 | 30.6 | 31.8 | 31.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 19.7 | 26.0 | 45.2 | 45.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 96.1 | 120.2 | 147.7 | 147.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 30.2 | 44.4 | 45.6 | 45.6 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 27.6 | 45.2 | 48.4 | 48.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 23.3 | 28.6 | 28.7 | 28.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 22.1 | 24.3 | 32.4 | 32.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 868.6 | 912.2 | 939.3 | 939.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 14.5 | 17.3 | 17.3 | 17.3 | 9 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 20.0 | 24.7 | 26.1 | 26.1 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 8.2 | 8.8 | 9.2 | 9.2 | 1,178 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 40.2 | 43.9 | 46.9 | 46.9 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 15.8 | 16.7 | 17.4 | 17.4 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 94.4 | 96.7 | 99.4 | 99.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 469.3 | 494.7 | 495.4 | 495.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 14.8 | 16.4 | 18.6 | 18.6 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 27.5 | 41.2 | 52.0 | 52.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 42.5 | 66.8 | 79.9 | 79.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 17.7 | 27.0 | 34.0 | 34.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 32.5 | 44.6 | 45.9 | 45.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 139.6 | 256.2 | 259.1 | 259.1 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 40.7 | 224.5 | 227.5 | 227.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 47.1 | 64.0 | 65.5 | 65.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 40.5 | 53.8 | 104.9 | 104.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 40.2 | 59.6 | 82.8 | 82.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 1,842.2 | 3,464.1 | 4,588.0 | 4,588.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 20.6 | 39.8 | 64.6 | 64.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 31.3 | 78.1 | 90.3 | 90.3 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 12.8 | 28.9 | 29.8 | 29.8 | 1,174 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 73.5 | 158.9 | 212.7 | 212.7 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 28.0 | 79.5 | 84.0 | 84.0 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 188.0 | 644.5 | 652.2 | 652.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 998.5 | 2,265.5 | 2,549.1 | 2,549.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 23.1 | 41.3 | 70.9 | 70.9 | 20 | 0 | 0 | 0 | 0 |

Background load: 114,974 rows/s reached, 115,000 wanted, over the 585 s of the queries. The state added 68,429,690 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 57.6 | 101.6 | 121.1 | 121.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 103.1 | 427.1 | 542.3 | 542.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 35.6 | 60.0 | 65.6 | 65.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 77.9 | 133.1 | 152.6 | 152.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 450.4 | 754.9 | 1,065.4 | 1,065.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 376.0 | 717.9 | 724.8 | 724.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 133.2 | 216.8 | 243.4 | 243.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 111.7 | 180.0 | 209.0 | 209.0 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 112.9 | 186.9 | 290.9 | 290.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 7,303.1 | 11,820.4 | 11,855.3 | 11,855.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 43.2 | 70.9 | 74.9 | 74.9 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 75.9 | 119.2 | 126.9 | 126.9 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 28.3 | 51.4 | 53.8 | 53.8 | 1,176 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 182.7 | 283.0 | 301.3 | 301.3 | 83,546 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 83.8 | 172.0 | 180.0 | 180.0 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 782.2 | 1,314.7 | 1,360.1 | 1,360.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 3,965.9 | 5,749.2 | 6,014.6 | 6,014.6 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 76.2 | 123.3 | 184.6 | 184.6 | 20 | 0 | 0 | 0 | 0 |

Background load: 154,632 rows/s reached, 158,590 wanted, over the 603 s of the queries. The state added 95,619,052 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 78,429,690 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 105,619,052 | 10,000,000 | 10,000,000 | 10,000,000 |
