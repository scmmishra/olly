# ClickHouse benchmark stock-10m, profile stock

10,000,000 log lines and 10,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T20:45:50+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13734715543, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 340,896 | 29 | 5523.989 | 7107.653 | 115.0 | 12.393 | 3.92 | 5.539 |
| logs | 351,643 | 31 | 5023.224 | 8059.541 | 110.38 | 12.203 | 3.88 | 6.548 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | seconds | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector highest RSS MB | ClickHouse highest RSS MB |
|---|---|---|---|---|---|---|---|---|---|
| traces | 16,765,000 | 125 | 133,957 | 30.42 | 214.22 | 270.19 | 25.58 | 5,300 | 3,341 |
| logs | 16,580,000 | 126 | 132,047 | 31.256 | 191.96 | 290.26 | 36.0 | 6,281 | 3,608 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk

- 1,980 MB in active parts, 98.98 bytes per row.
- logs: 1,060 MB, 105.96 bytes per row.
- traces: 920 MB, 92.01 bytes per row.
- 3,973 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 2.0 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 8 | 1,060 | 105.96 | 600 | 460 | 0 |
| otel_traces | 10,000,000 | 8 | 891 | 89.07 | 646 | 244 | 0 |
| otel_traces_trace_id_ts | 1,250,408 | 5 | 29 | 23.49 | 29 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 8,641 | 8,786 | 6,735 | 115.0 | 29 |
| load_logs | 7,530 | 7,530 | 5,801 | 110.38 | 28 |
| cold | 846 | 846 | 786 | 48.42 | 15 |
| hot | 919 | 920 | 869 | 177.48 | 50 |
| under load, common rate | 1,949 | 1,950 | 1,606 | 428.94 | 120 |
| under load, half of own peak | 2,695 | 2,781 | 2,162 | 456.27 | 120 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 5 | 64.9 | 71.4 | 71.4 | 71.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 5 | 87.4 | 131.7 | 131.7 | 131.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 5 | 52.2 | 87.7 | 87.7 | 87.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 5 | 85.0 | 101.1 | 101.1 | 101.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 5 | 205.7 | 214.0 | 214.0 | 214.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 5 | 81.6 | 83.8 | 83.8 | 83.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 5 | 92.2 | 97.0 | 97.0 | 97.0 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 5 | 90.6 | 103.4 | 103.4 | 103.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 5 | 63.6 | 68.6 | 68.6 | 68.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 5 | 736.3 | 749.8 | 749.8 | 749.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 5 | 82.0 | 88.3 | 88.3 | 88.3 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 5 | 91.7 | 102.4 | 102.4 | 102.4 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 5 | 44.7 | 49.4 | 49.4 | 49.4 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 5 | 193.4 | 196.9 | 196.9 | 196.9 | 81,803 | 0 | 0 | 0 | 0 |
| count_by_severity | 5 | 130.1 | 132.5 | 132.5 | 132.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 5 | 168.6 | 175.2 | 175.2 | 175.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 5 | 564.3 | 573.9 | 573.9 | 573.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 5 | 112.0 | 116.3 | 116.3 | 116.3 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. The p95 of 5 samples is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 11.5 | 16.9 | 36.6 | 36.6 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 19.9 | 57.6 | 68.8 | 68.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 10.0 | 15.3 | 19.1 | 19.1 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 19.2 | 28.7 | 37.6 | 37.6 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 115.9 | 141.5 | 159.3 | 159.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 24.4 | 35.5 | 36.8 | 36.8 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 19.7 | 25.3 | 26.6 | 26.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 20.7 | 25.1 | 26.4 | 26.4 | 6 | 0 | 0 | 0 | 0 |
| request_id | 30 | 17.0 | 19.3 | 20.6 | 20.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 529.4 | 624.4 | 630.6 | 630.6 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 26.2 | 32.5 | 32.6 | 32.6 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 28.5 | 43.1 | 43.6 | 43.6 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 8.7 | 9.6 | 9.9 | 9.9 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 130.9 | 135.2 | 140.6 | 140.6 | 81,804 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 70.9 | 71.6 | 72.5 | 72.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 90.9 | 93.7 | 116.2 | 116.2 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 441.0 | 493.6 | 545.9 | 545.9 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 52.8 | 65.9 | 78.1 | 78.1 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 37 | 17.8 | 31.3 | 41.4 | 41.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 37 | 31.8 | 94.3 | 145.9 | 145.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 37 | 14.5 | 28.9 | 33.0 | 33.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 37 | 29.4 | 196.7 | 257.7 | 257.7 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 37 | 163.3 | 808.4 | 812.5 | 812.5 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 37 | 32.9 | 269.9 | 296.3 | 296.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 37 | 39.1 | 57.1 | 59.6 | 59.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 37 | 38.3 | 53.4 | 54.3 | 54.3 | 6 | 0 | 0 | 0 | 0 |
| request_id | 37 | 25.1 | 35.1 | 42.4 | 42.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 37 | 1,055.9 | 1,919.5 | 2,086.4 | 2,086.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 36 | 36.1 | 68.9 | 76.3 | 76.3 | 7 | 0 | 0 | 0 | 0 |
| trace_endpoint | 36 | 48.1 | 119.3 | 142.0 | 142.0 | 11 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 36 | 12.2 | 24.5 | 28.5 | 28.5 | 1,150 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 36 | 252.6 | 477.5 | 617.6 | 617.6 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 36 | 136.9 | 196.2 | 205.8 | 205.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 36 | 177.4 | 338.7 | 371.3 | 371.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 36 | 880.2 | 1,066.4 | 1,436.1 | 1,436.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 36 | 102.2 | 202.3 | 248.5 | 248.5 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,970 rows/s reached, 115,000 wanted, for 131 s. It added 15,101,711 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 19 | 23.1 | 44.3 | 44.3 | 44.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 19 | 51.5 | 196.5 | 196.5 | 196.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 19 | 20.8 | 38.8 | 38.8 | 38.8 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 19 | 111.9 | 173.0 | 173.0 | 173.0 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 19 | 487.8 | 1,106.4 | 1,106.4 | 1,106.4 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 19 | 213.5 | 413.0 | 413.0 | 413.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 19 | 57.7 | 120.6 | 120.6 | 120.6 | 7 | 0 | 0 | 0 | 0 |
| rare_token | 19 | 58.9 | 118.1 | 118.1 | 118.1 | 6 | 0 | 0 | 0 | 0 |
| request_id | 19 | 38.4 | 65.9 | 65.9 | 65.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 19 | 2,260.4 | 4,575.4 | 4,575.4 | 4,575.4 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 19 | 44.7 | 131.8 | 131.8 | 131.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 19 | 74.2 | 150.1 | 150.1 | 150.1 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 19 | 14.2 | 30.1 | 30.1 | 30.1 | 1,149 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 19 | 460.1 | 826.2 | 826.2 | 826.2 | 81,802 | 0 | 0 | 0 | 0 |
| count_by_severity | 18 | 271.1 | 511.9 | 511.9 | 511.9 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 18 | 240.2 | 606.8 | 606.8 | 606.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 18 | 1,727.1 | 2,699.4 | 2,699.4 | 2,699.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 18 | 197.4 | 340.0 | 340.0 | 340.0 | 10 | 0 | 0 | 0 | 0 |

Background load: 174,996 rows/s reached, 175,821 wanted, for 131 s. It added 23,002,693 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| hot | 10,000,000 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, common rate | 25,101,711 | 10,000,000 | 10,000,000 | 10,000,000 |
| under load, half of own peak | 48,104,404 | 10,000,000 | 10,000,000 | 10,000,000 |
