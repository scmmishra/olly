# ClickHouse benchmark tuned-10m, profile tuned

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T22:33:57+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: `tuned-schema.sql`. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13892330649, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 957,237 | 71 | 1769.543 | 3294.634 | 41.37 | 5.342 | 3.96 | 4.54 |
| logs | 427,302 | 37 | 4458.767 | 6332.204 | 92.47 | 10.035 | 3.95 | 5.041 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Disk

- 1,514 MB in active parts, 75.71 bytes per row.
- logs: 928 MB, 92.81 bytes per row.
- traces: 586 MB, 58.6 bytes per row.
- 2,957 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 1.929 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 7 | 928 | 92.81 | 599 | 329 | 0 |
| otel_traces | 10,000,000 | 7 | 586 | 58.6 | 586 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 4,027 | 4,142 | 3,396 | 41.37 | 10 |
| load_logs | 5,776 | 5,875 | 4,562 | 92.47 | 23 |
| cold | 778 | 779 | 737 | 29.75 | 11 |
| hot | 831 | 832 | 812 | 145.65 | 42 |
| under load, common rate | 1,424 | 1,487 | 1,254 | 157.85 | 92 |
| under load, half of own peak | 2,202 | 2,288 | 1,766 | 326.46 | 99 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 30.1 | 37.0 | 37.0 | 37.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 49.1 | 108.3 | 108.3 | 108.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 24.0 | 33.6 | 33.6 | 33.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 45.7 | 52.7 | 52.7 | 52.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 178.8 | 180.3 | 180.3 | 180.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 58.6 | 61.2 | 61.2 | 61.2 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 74.4 | 77.2 | 77.2 | 77.2 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 62.6 | 65.6 | 65.6 | 65.6 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 32.0 | 38.3 | 38.3 | 38.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 708.1 | 725.2 | 725.2 | 725.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 25.7 | 31.2 | 31.2 | 31.2 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 34.6 | 36.7 | 36.7 | 36.7 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 12.0 | 18.2 | 18.2 | 18.2 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 46.2 | 57.4 | 57.4 | 57.4 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 18.0 | 18.2 | 18.2 | 18.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 140.3 | 146.4 | 146.4 | 146.4 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 527.3 | 534.9 | 534.9 | 534.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 18.0 | 19.2 | 19.2 | 19.2 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 10.1 | 19.0 | 26.8 | 26.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 21.4 | 48.5 | 54.8 | 54.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 10.0 | 23.5 | 26.3 | 26.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 17.1 | 23.5 | 48.2 | 48.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 101.0 | 115.3 | 117.3 | 117.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 24.0 | 35.6 | 35.9 | 35.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 23.4 | 24.6 | 28.4 | 28.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 18.5 | 19.6 | 26.4 | 26.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 16.2 | 17.8 | 19.3 | 19.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 522.1 | 582.8 | 593.9 | 593.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 14.2 | 18.0 | 18.8 | 18.8 | 9 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 18.0 | 22.3 | 24.2 | 24.2 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 8.1 | 8.7 | 8.9 | 8.9 | 1,152 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 32.9 | 38.3 | 46.5 | 46.5 | 81,800 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 10.6 | 11.1 | 13.6 | 13.6 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 94.4 | 97.5 | 100.0 | 100.0 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 438.7 | 448.8 | 462.8 | 462.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 10.6 | 11.3 | 11.6 | 11.6 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 32.1 | 48.7 | 48.7 | 48.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 43.0 | 90.0 | 90.0 | 90.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 16.5 | 31.6 | 31.6 | 31.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 24.6 | 36.5 | 36.5 | 36.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 121.5 | 157.0 | 157.0 | 157.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 22.6 | 38.3 | 38.3 | 38.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 29.7 | 39.8 | 39.8 | 39.8 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 23.3 | 41.0 | 41.0 | 41.0 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 19.5 | 41.0 | 41.0 | 41.0 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 936.6 | 1,081.2 | 1,081.2 | 1,081.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 15.9 | 36.3 | 36.3 | 36.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 23.7 | 37.9 | 37.9 | 37.9 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 12.1 | 14.8 | 14.8 | 14.8 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 55.3 | 63.7 | 63.7 | 63.7 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 15.4 | 19.5 | 19.5 | 19.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 184.1 | 283.6 | 283.6 | 283.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 683.3 | 837.1 | 837.1 | 837.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 14.0 | 17.8 | 17.8 | 17.8 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,961 rows/s reached, 115,000 wanted, over the 92 s of the queries. The state added 11,801,579 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 18.3 | 45.5 | 45.5 | 45.5 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 68.6 | 148.6 | 148.6 | 148.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 17.6 | 26.7 | 26.7 | 26.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 31.0 | 251.0 | 251.0 | 251.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 171.8 | 1,082.2 | 1,082.2 | 1,082.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 129.1 | 433.5 | 433.5 | 433.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 45.4 | 116.4 | 116.4 | 116.4 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 39.7 | 85.9 | 85.9 | 85.9 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 29.3 | 51.6 | 51.6 | 51.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,785.8 | 3,519.0 | 3,519.0 | 3,519.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 21.8 | 36.1 | 36.1 | 36.1 | 6 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 30.1 | 70.7 | 70.7 | 70.7 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 13.4 | 21.9 | 21.9 | 21.9 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 58.6 | 121.2 | 121.2 | 121.2 | 81,801 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 19.2 | 46.1 | 46.1 | 46.1 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 351.1 | 513.6 | 513.6 | 513.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 1,581.8 | 2,828.7 | 2,828.7 | 2,828.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 18.7 | 56.1 | 56.1 | 56.1 | 10 | 0 | 0 | 0 | 0 |

Background load: 219,775 rows/s reached, 222,197 wanted, over the 99 s of the queries. The state added 24,203,333 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 21,801,579 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 34,203,333 | 10,000,000 | 10,000,000 | 10,000,000 |
