# ClickHouse benchmark tuned-10m, profile tuned

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T20:30:05+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: `tuned-schema.sql`. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=14294978834, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=0, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 829,064 | 70 | 2166.472 | 3180.348 | 47.43 | 5.711 | 3.93 | 4.536 |
| logs | 437,118 | 36 | 4418.339 | 5867.454 | 90.35 | 9.654 | 3.95 | 3.025 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Disk

- 1,577 MB in active parts, 78.84 bytes per row.
- logs: 868 MB, 86.81 bytes per row.
- traces: 709 MB, 70.87 bytes per row.
- 3,262 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 1.74 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 12 | 868 | 86.81 | 533 | 334 | 0 |
| otel_traces | 10,000,000 | 8 | 709 | 70.87 | 647 | 62 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 4,348 | 4,371 | 3,650 | 47.43 | 12 |
| load_logs | 5,239 | 5,948 | 4,496 | 90.35 | 23 |
| cold | 861 | 861 | 768 | 68.45 | 21 |
| hot | 1,031 | 1,047 | 972 | 119.44 | 37 |
| under load, common rate | 1,896 | 2,032 | 1,556 | 419.7 | 121 |
| under load, half of own peak | 2,940 | 3,042 | 2,210 | 466.82 | 121 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 173.0 | 179.0 | 179.0 | 179.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 195.6 | 294.2 | 294.2 | 294.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 160.0 | 173.7 | 173.7 | 173.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 181.5 | 207.9 | 207.9 | 207.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 283.5 | 295.5 | 295.5 | 295.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 167.3 | 184.3 | 184.3 | 184.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 283.9 | 299.9 | 299.9 | 299.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 294.8 | 299.4 | 299.4 | 299.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 177.5 | 182.5 | 182.5 | 182.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 815.5 | 824.0 | 824.0 | 824.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 162.8 | 173.5 | 173.5 | 173.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 181.9 | 195.6 | 195.6 | 195.6 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 108.6 | 119.7 | 119.7 | 119.7 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 143.4 | 157.1 | 157.1 | 157.1 | 81,803 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 118.3 | 140.4 | 140.4 | 140.4 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 239.0 | 241.7 | 241.7 | 241.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 300.4 | 309.5 | 309.5 | 309.5 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 120.3 | 123.4 | 123.4 | 123.4 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. The p95 of 5 samples is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 15.1 | 25.2 | 39.4 | 39.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 29.9 | 87.2 | 89.0 | 89.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 21.6 | 38.9 | 43.6 | 43.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 24.8 | 41.0 | 41.4 | 41.4 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 86.0 | 105.5 | 109.8 | 109.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 21.2 | 24.7 | 25.1 | 25.1 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 40.5 | 45.2 | 51.2 | 51.2 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 39.7 | 41.2 | 46.4 | 46.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 30.2 | 41.6 | 49.2 | 49.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 533.7 | 620.7 | 649.1 | 649.1 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 27.5 | 35.8 | 37.9 | 37.9 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 32.3 | 48.8 | 52.5 | 52.5 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 8.8 | 9.0 | 9.1 | 9.1 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 33.1 | 38.0 | 39.0 | 39.0 | 81,804 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 10.7 | 11.9 | 21.6 | 21.6 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 90.0 | 93.3 | 115.9 | 115.9 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 157.6 | 162.4 | 168.4 | 168.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 10.7 | 11.7 | 23.8 | 23.8 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 57 | 23.5 | 41.6 | 50.2 | 50.2 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 57 | 43.2 | 113.1 | 113.2 | 113.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 57 | 25.3 | 43.8 | 48.2 | 48.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 57 | 34.9 | 116.1 | 154.7 | 154.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 57 | 124.4 | 219.9 | 279.2 | 279.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 57 | 30.0 | 124.1 | 193.7 | 193.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 57 | 59.8 | 88.3 | 93.8 | 93.8 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 57 | 54.5 | 87.1 | 131.3 | 131.3 | 6 | 0 | 0 | 0 | 0 |
| request_id | 57 | 30.7 | 44.3 | 78.9 | 78.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 57 | 946.2 | 1,922.9 | 2,676.2 | 2,676.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 56 | 30.8 | 54.7 | 90.3 | 90.3 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 56 | 45.4 | 78.0 | 95.0 | 95.0 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 56 | 12.3 | 15.7 | 27.3 | 27.3 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 56 | 53.7 | 77.5 | 144.6 | 144.6 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 56 | 15.5 | 23.3 | 27.9 | 27.9 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 56 | 171.2 | 341.3 | 359.7 | 359.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 56 | 257.6 | 581.2 | 658.0 | 658.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 56 | 15.8 | 21.1 | 23.9 | 23.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 115,194 rows/s reached, 115,000 wanted, for 131 s. It added 15,101,711 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 22 | 41.2 | 93.1 | 131.7 | 131.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 22 | 96.8 | 267.7 | 280.7 | 280.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 22 | 36.8 | 69.6 | 87.9 | 87.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 22 | 93.0 | 216.1 | 257.9 | 257.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 22 | 319.4 | 608.6 | 772.5 | 772.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 22 | 202.0 | 626.7 | 740.4 | 740.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 22 | 97.1 | 263.7 | 274.1 | 274.1 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 22 | 96.3 | 284.0 | 338.5 | 338.5 | 6 | 0 | 0 | 0 | 0 |
| request_id | 22 | 50.7 | 114.7 | 143.6 | 143.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 22 | 2,363.7 | 4,725.7 | 5,550.0 | 5,550.0 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 21 | 56.8 | 131.7 | 139.7 | 139.7 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 21 | 107.3 | 161.0 | 196.1 | 196.1 | 9 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 21 | 20.7 | 30.5 | 52.4 | 52.4 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 21 | 79.5 | 137.1 | 169.6 | 169.6 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 21 | 23.5 | 50.7 | 68.8 | 68.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 21 | 380.6 | 683.2 | 931.8 | 931.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 21 | 774.4 | 1,718.9 | 1,898.9 | 1,898.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 21 | 40.7 | 59.5 | 74.2 | 74.2 | 10 | 0 | 0 | 0 | 0 |

Background load: 217,330 rows/s reached, 218,559 wanted, for 132 s. It added 28,703,141 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 25,101,711 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 53,804,852 | 10,000,000 | 10,000,000 | 10,000,000 |
