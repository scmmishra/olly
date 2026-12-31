# ClickHouse benchmark clickhouse-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T18:12:30+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none.
- Server settings that the package's config.xml or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13882209228, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184518656, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- `clickhouse-config.xml` lowers the log level and turns off trace_log, text_log and processors_profile_log. The query cache is off, which is the default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 385,511 | 32 | 5040.835 | 5187.012 | 20.28 | 10.655 | 3.91 | 0.0 |
| logs | 348,551 | 31 | 5241.501 | 7376.208 | 112.59 | 12.192 | 3.92 | 5.037 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector peak RSS MB | ClickHouse peak RSS MB |
|---|---|---|---|---|---|---|---|---|
| traces | 100,000 | 121,291 | 27.4 | 1.49 | 0.67 | 0.58 | 667 | 1,123 |
| logs | 500,000 | 146,774 | 28.64 | 7.47 | 5.5 | 1.35 | 2,862 | 2,277 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk and restart

- 1,232 MB in active parts, 102.69 bytes per row.
- logs: 1,048 MB, 104.75 bytes per row.
- traces: 185 MB, 92.4 bytes per row.
- Ready 1.185 s after the start. The stop took 0.198 s.
- The page cache was dropped before the cold run.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB |
|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 8 | 1,048 | 104.75 | 597 | 450 |
| otel_traces | 2,000,000 | 7 | 179 | 89.42 | 130 | 49 |
| otel_traces_trace_id_ts | 250,229 | 4 | 6 | 23.81 | 6 | 0 |

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | machine load, start and end |
|---|---|---|---|---|
| load_traces | 8,182 | 5,854 | 20.28 | 2.5 and 2.9 |
| load_logs | 7,376 | 5,731 | 112.59 | 5.9 and 5.7 |
| cold | 787 | 764 | 5.28 | 4.7 and 4.7 |
| hot | 887 | 818 | 206.2 | 2.8 and 3.3 |
| under_load | 1,470 | 1,253 | 87.88 | 2.6 and 3.6 |

## Query latency in ms

Runs per query: 3 cold, each after its own restart, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run. A query is stopped after 60 s and counts with that time.

| query | cold, first round | cold median | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | timeouts | empty |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 29.5 | 31.0 | 11.9 | 18.5 | 19.1 | 12.4 | 16.3 | 16.3 | 100 | 0 | 0 | 0 |
| service_errors_newest_100 | 77.9 | 77.9 | 20.9 | 48.1 | 50.7 | 19.7 | 49.1 | 49.1 | 100 | 0 | 0 | 0 |
| service_30m_newest_100 | 21.2 | 20.6 | 9.9 | 15.8 | 20.4 | 9.9 | 22.2 | 22.2 | 100 | 0 | 0 | 0 |
| pod_newest_100 | 16.7 | 16.7 | 16.2 | 21.9 | 22.4 | 16.0 | 21.0 | 21.0 | 100 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 122.6 | 122.6 | 115.7 | 130.5 | 133.1 | 134.4 | 146.7 | 146.7 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100, scan from the newest row | 22.7 | 22.5 | 21.6 | 26.4 | 28.6 | 32.0 | 43.2 | 43.2 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100, text index | 186.7 | 186.7 | 146.8 | 155.3 | 156.6 | 190.6 | 319.0 | 319.0 | 100 | 0 | 0 | 0 |
| rare_phrase | 51.8 | 49.7 | 21.0 | 22.4 | 23.6 | 32.0 | 36.2 | 36.2 | 7 | 0 | 0 | 0 |
| rare_token | 35.2 | 35.9 | 21.5 | 22.5 | 24.5 | 22.6 | 29.5 | 29.5 | 6 | 0 | 0 | 0 |
| request_id | 333.0 | 333.0 | 265.4 | 280.1 | 280.1 | 280.2 | 435.0 | 435.0 | 1 | 0 | 0 | 0 |
| count_common_substring, text index | 248.0 | 248.0 | 236.2 | 314.1 | 314.4 | 315.2 | 512.1 | 512.1 | 1 | 0 | 0 | 0 |
| count_common_substring, plain scan | 584.3 | 584.3 | 446.7 | 455.6 | 456.3 | 583.9 | 830.1 | 830.1 | 1 | 0 | 0 | 0 |
| spans_by_trace_id | 40.0 | 39.3 | 25.0 | 43.5 | 54.2 | 25.5 | 34.8 | 34.8 | 8 | 0 | 0 | 0 |
| trace_endpoint | 36.7 | 34.4 | 26.2 | 31.9 | 32.9 | 29.2 | 42.5 | 42.5 | 21 | 0 | 0 | 0 |
| count_by_service_minute_1h | 9.7 | 9.7 | 8.1 | 9.3 | 10.1 | 7.8 | 9.7 | 9.7 | 1,148 | 0 | 0 | 0 |
| count_by_service_minute_all | 124.9 | 124.7 | 123.7 | 130.9 | 140.3 | 137.4 | 185.8 | 185.8 | 81,786 | 0 | 0 | 0 |
| count_by_severity | 73.2 | 71.9 | 71.1 | 88.9 | 90.2 | 69.9 | 79.6 | 79.6 | 4 | 0 | 0 | 0 |
| span_duration_by_service | 42.1 | 41.5 | 31.0 | 33.3 | 57.5 | 52.7 | 58.3 | 58.3 | 17 | 0 | 0 | 0 |
| distinct_users_by_service | 487.4 | 474.0 | 429.5 | 435.4 | 454.7 | 585.4 | 773.7 | 773.7 | 20 | 0 | 0 | 0 |
| error_count_by_service | 50.6 | 50.0 | 49.9 | 52.0 | 54.3 | 81.5 | 92.9 | 92.9 | 10 | 0 | 0 | 0 |

Background load: 61,204 rows/s reached, 60,000 wanted. It added 2,800,863 log lines by the end of the phase. They are later than the range of the queries.

## Rows held at the end of each phase

| phase | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under_load | 12,800,863 | 10,000,000 | 2,000,000 | 2,000,000 |
