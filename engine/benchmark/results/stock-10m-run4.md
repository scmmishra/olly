# ClickHouse benchmark stock-10m, profile stock

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T22:47:27+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13768984648, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 334,210 | 28 | 5126.094 | 8046.761 | 116.81 | 12.504 | 3.9 | 5.549 |
| logs | 335,736 | 30 | 5717.665 | 7826.838 | 117.05 | 12.523 | 3.93 | 5.54 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | seconds | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector highest RSS MB | ClickHouse highest RSS MB |
|---|---|---|---|---|---|---|---|---|---|
| traces | 16,740,000 | 126 | 133,051 | 30.569 | 213.14 | 273.4 | 25.18 | 5,309 | 3,316 |
| logs | 16,525,000 | 127 | 130,058 | 32.12 | 192.44 | 294.16 | 44.18 | 6,399 | 3,514 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk

- 1,979 MB in active parts, 98.97 bytes per row.
- logs: 1,059 MB, 105.94 bytes per row.
- traces: 920 MB, 91.99 bytes per row.
- 4,054 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 2.169 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 7 | 1,059 | 105.94 | 600 | 459 | 0 |
| otel_traces | 10,000,000 | 7 | 891 | 89.06 | 646 | 244 | 0 |
| otel_traces_trace_id_ts | 1,250,355 | 5 | 29 | 23.43 | 29 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 8,685 | 8,939 | 6,558 | 116.81 | 30 |
| load_logs | 7,549 | 7,583 | 5,853 | 117.05 | 30 |
| cold | 807 | 807 | 769 | 35.49 | 12 |
| hot | 897 | 911 | 855 | 177.84 | 51 |
| under load, common rate | 1,884 | 1,934 | 1,482 | 195.87 | 93 |
| under load, half of own peak | 2,501 | 2,578 | 1,916 | 286.01 | 95 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 31.4 | 43.2 | 43.2 | 43.2 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 53.7 | 116.5 | 116.5 | 116.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 22.6 | 31.2 | 31.2 | 31.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 42.3 | 57.1 | 57.1 | 57.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 198.8 | 209.9 | 209.9 | 209.9 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 66.2 | 69.4 | 69.4 | 69.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 71.9 | 77.5 | 77.5 | 77.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 62.9 | 67.7 | 67.7 | 67.7 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 37.7 | 38.7 | 38.7 | 38.7 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 694.5 | 722.4 | 722.4 | 722.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 53.8 | 59.9 | 59.9 | 59.9 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 54.6 | 67.1 | 67.1 | 67.1 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 11.7 | 12.0 | 12.0 | 12.0 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 162.0 | 177.1 | 177.1 | 177.1 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 100.2 | 101.8 | 101.8 | 101.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 132.9 | 139.1 | 139.1 | 139.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 535.8 | 548.5 | 548.5 | 548.5 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 80.6 | 88.2 | 88.2 | 88.2 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 11.3 | 29.0 | 29.2 | 29.2 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 19.6 | 51.3 | 51.7 | 51.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 10.3 | 16.8 | 24.6 | 24.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 18.1 | 30.3 | 51.6 | 51.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 127.8 | 162.7 | 166.8 | 166.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 28.4 | 44.8 | 45.4 | 45.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 25.1 | 26.4 | 27.6 | 27.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 21.4 | 24.8 | 25.2 | 25.2 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 17.0 | 19.0 | 20.4 | 20.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 528.1 | 541.3 | 557.6 | 557.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 25.0 | 34.5 | 36.4 | 36.4 | 9 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 28.0 | 35.7 | 37.8 | 37.8 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 8.7 | 10.0 | 11.0 | 11.0 | 1,152 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 132.3 | 149.1 | 193.0 | 193.0 | 81,800 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 71.4 | 84.6 | 97.4 | 97.4 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 91.0 | 95.1 | 120.0 | 120.0 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 444.5 | 471.8 | 570.0 | 570.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 53.3 | 66.0 | 73.2 | 73.2 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 30.6 | 54.1 | 54.1 | 54.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 45.1 | 102.8 | 102.8 | 102.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 18.0 | 22.7 | 22.7 | 22.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 24.6 | 49.5 | 49.5 | 49.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 152.7 | 199.2 | 199.2 | 199.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 44.9 | 68.7 | 68.7 | 68.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 31.9 | 36.5 | 36.5 | 36.5 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 31.3 | 36.8 | 36.8 | 36.8 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 19.9 | 22.6 | 22.6 | 22.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,003.1 | 1,107.7 | 1,107.7 | 1,107.7 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 31.5 | 66.3 | 66.3 | 66.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 45.3 | 61.1 | 61.1 | 61.1 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 11.9 | 25.9 | 25.9 | 25.9 | 1,151 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 253.6 | 537.0 | 537.0 | 537.0 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 141.7 | 257.9 | 257.9 | 257.9 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 179.3 | 360.2 | 360.2 | 360.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 907.1 | 1,385.9 | 1,385.9 | 1,385.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 100.6 | 192.6 | 192.6 | 192.6 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,708 rows/s reached, 115,000 wanted, over the 93 s of the queries. The state added 11,901,602 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 17.1 | 25.4 | 25.4 | 25.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 32.2 | 125.6 | 125.6 | 125.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 17.7 | 31.2 | 31.2 | 31.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 27.9 | 136.9 | 136.9 | 136.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 184.8 | 345.0 | 345.0 | 345.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 51.2 | 266.9 | 266.9 | 266.9 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 43.2 | 90.9 | 90.9 | 90.9 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 40.7 | 76.0 | 76.0 | 76.0 | 6 | 0 | 0 | 0 | 0 |
| request_id | 10 | 22.7 | 54.5 | 54.5 | 54.5 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 1,293.8 | 2,507.2 | 2,507.2 | 2,507.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 40.9 | 114.8 | 114.8 | 114.8 | 6 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 57.1 | 127.0 | 127.0 | 127.0 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 13.0 | 26.1 | 26.1 | 26.1 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 324.2 | 664.4 | 664.4 | 664.4 | 81,801 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 257.7 | 381.2 | 381.2 | 381.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 302.7 | 503.3 | 503.3 | 503.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 1,400.2 | 2,109.4 | 2,109.4 | 2,109.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 109.0 | 199.5 | 199.5 | 199.5 | 10 | 0 | 0 | 0 | 0 |

Background load: 173,959 rows/s reached, 174,582 wanted, over the 95 s of the queries. The state added 18,402,727 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 21,901,602 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 28,402,727 | 10,000,000 | 10,000,000 | 10,000,000 |
