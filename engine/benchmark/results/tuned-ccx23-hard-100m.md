# ClickHouse benchmark tuned-ccx23-hard-100m, profile tuned

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `hard`. Started 2027-01-01T09:31:53+0000.

- Machine: ch-iter4, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: `tuned-schema.sql`. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13551038438, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 541,504 | 46 | 3699.213 | 6034.595 | 716.7 | 8.241 | 3.88 | 36.859 |
| logs | 218,831 | 32 | 9259.998 | 12510.303 | 1762.34 | 18.224 | 3.86 | 31.249 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Disk

- 21,368 MB in active parts, 106.84 bytes per row.
- logs: 14,734 MB, 147.34 bytes per row.
- traces: 6,635 MB, 66.35 bytes per row.
- 49,274 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 1.42 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 100,000,000 | 18 | 14,734 | 147.34 | 9,143 | 5,587 | 1 |
| otel_traces | 100,000,000 | 6 | 6,635 | 66.35 | 6,635 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 4,337 | 4,345 | 3,770 | 716.7 | 185 |
| load_logs | 6,629 | 6,687 | 5,530 | 1762.34 | 457 |
| cold | 1,054 | 1,060 | 788 | 783.35 | 213 |
| hot | 1,142 | 1,150 | 961 | 1532.05 | 392 |
| under load, common rate | 3,433 | 3,591 | 1,960 | 5128.85 | 1383 |
| under load, half of own peak | 3,334 | 3,368 | 1,966 | 4857.98 | 1298 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 276.6 | 294.8 | 294.8 | 294.8 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 312.8 | 329.3 | 329.3 | 329.3 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 115.3 | 149.9 | 149.9 | 149.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 250.3 | 293.9 | 293.9 | 293.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 395.6 | 552.4 | 552.4 | 552.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 336.8 | 374.8 | 374.8 | 374.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 600.9 | 638.0 | 638.0 | 638.0 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 565.4 | 590.5 | 590.5 | 590.5 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 304.4 | 328.3 | 328.3 | 328.3 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 10,448.4 | 10,612.2 | 10,612.2 | 10,612.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 131.9 | 173.1 | 173.1 | 173.1 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 278.1 | 305.6 | 305.6 | 305.6 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 190.2 | 220.5 | 220.5 | 220.5 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 327.2 | 349.8 | 349.8 | 349.8 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 250.7 | 285.2 | 285.2 | 285.2 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 1,313.3 | 1,349.6 | 1,349.6 | 1,349.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 5,040.2 | 5,091.2 | 5,091.2 | 5,091.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 263.3 | 316.7 | 316.7 | 316.7 | 20 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 19.1 | 23.7 | 24.4 | 24.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 21.1 | 28.0 | 30.2 | 30.2 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 10.0 | 15.4 | 19.7 | 19.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 14.1 | 20.2 | 20.5 | 20.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 86.7 | 102.5 | 104.6 | 104.6 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 53.1 | 69.9 | 84.3 | 84.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 141.0 | 149.5 | 152.3 | 152.3 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 130.3 | 144.7 | 157.9 | 157.9 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 30.3 | 32.4 | 32.6 | 32.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 7,653.6 | 8,145.2 | 8,209.6 | 8,209.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 13.8 | 14.7 | 16.0 | 16.0 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 20.2 | 26.6 | 26.9 | 26.9 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 19.4 | 21.2 | 26.3 | 26.3 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 45.9 | 59.4 | 64.6 | 64.6 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 21.9 | 23.8 | 25.1 | 25.1 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 769.5 | 807.8 | 818.1 | 818.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 3,973.5 | 4,043.7 | 4,053.8 | 4,053.8 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 20.3 | 22.1 | 25.6 | 25.6 | 20 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 37.4 | 132.6 | 156.0 | 156.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 53.9 | 130.8 | 144.0 | 144.0 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 17.8 | 40.1 | 57.3 | 57.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 28.5 | 61.2 | 68.5 | 68.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 141.7 | 436.8 | 441.0 | 441.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 76.7 | 458.8 | 480.4 | 480.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 285.8 | 828.3 | 888.4 | 888.4 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 327.2 | 790.8 | 805.8 | 805.8 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 67.9 | 163.7 | 176.1 | 176.1 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 25,073.4 | 40,575.4 | 42,704.2 | 42,704.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 24.9 | 48.8 | 59.6 | 59.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 44.8 | 104.9 | 129.2 | 129.2 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 62.0 | 139.2 | 153.8 | 153.8 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 93.4 | 196.8 | 230.0 | 230.0 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 49.5 | 129.3 | 138.7 | 138.7 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2,467.8 | 8,359.4 | 8,661.0 | 8,661.0 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 14,671.1 | 33,125.1 | 34,472.7 | 34,472.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 39.4 | 131.3 | 154.4 | 154.4 | 20 | 0 | 0 | 0 | 0 |

Background load: 114,934 rows/s reached, 115,000 wanted, over the 1,383 s of the queries. The state added 160,257,107 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 47.3 | 90.8 | 95.4 | 95.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 62.3 | 137.5 | 149.1 | 149.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 16.8 | 46.3 | 68.1 | 68.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 26.4 | 61.7 | 75.2 | 75.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 184.6 | 403.1 | 463.7 | 463.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 142.7 | 336.1 | 532.0 | 532.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 369.0 | 865.8 | 1,193.7 | 1,193.7 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 358.1 | 624.0 | 1,004.4 | 1,004.4 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 57.2 | 167.0 | 197.4 | 197.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 20,884.4 | 54,734.3 | 55,503.5 | 55,503.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 23.3 | 58.1 | 70.8 | 70.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 43.2 | 108.6 | 128.6 | 128.6 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 56.2 | 123.6 | 128.6 | 128.6 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 94.8 | 201.2 | 204.4 | 204.4 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 48.6 | 141.7 | 148.3 | 148.3 | 24 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2,238.0 | 4,853.7 | 6,951.6 | 6,951.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 13,285.4 | 19,294.4 | 26,454.7 | 26,454.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 45.3 | 109.8 | 109.8 | 109.8 | 20 | 0 | 0 | 0 | 0 |

Background load: 113,752 rows/s reached, 113,792 wanted, over the 1,298 s of the queries. The state added 148,934,477 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 260,257,107 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 248,934,477 | 100,000,000 | 100,000,000 | 100,000,000 |
