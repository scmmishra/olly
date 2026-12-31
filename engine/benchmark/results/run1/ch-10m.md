# ClickHouse benchmark ch-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T12:12:09+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none.
- Server settings that the package's config.xml or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13818274639, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184518656, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- `clickhouse-config.xml` lowers the log level and turns off trace_log, text_log and processors_profile_log. The query cache is off, which is the default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 381,367 | 32 | 4993.667 | 5243.829 | 20.4 | 10.65 | 3.89 | 0.0 |
| logs | 341,162 | 30 | 5318.733 | 7190.902 | 115.1 | 11.823 | 3.93 | 1.513 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector peak RSS MB | ClickHouse peak RSS MB |
|---|---|---|---|---|---|---|---|---|
| traces | 100,000 | 113,556 | 35.6 | 1.62 | 0.75 | 1.19 | 671 | 1,163 |
| logs | 500,000 | 134,944 | 30.84 | 8.06 | 5.95 | 1.41 | 2,759 | 2,329 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk and restart

- 1,237 MB in active parts, 103.08 bytes per row.
- logs: 1,052 MB, 105.22 bytes per row.
- traces: 185 MB, 92.41 bytes per row.
- Ready 1.328 s after the start. The stop took 0.215 s.
- The page cache was dropped before the cold run.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB |
|---|---|---|---|---|---|---|
| otel_logs | 10,000,000 | 13 | 1,052 | 105.22 | 597 | 454 |
| otel_traces | 2,000,000 | 7 | 179 | 89.43 | 130 | 49 |
| otel_traces_trace_id_ts | 250,229 | 4 | 6 | 23.79 | 6 | 0 |

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | machine load, start and end |
|---|---|---|---|---|
| load_traces | 8,335 | 5,668 | 20.4 | 2.9 and 3.0 |
| load_logs | 7,536 | 5,993 | 115.1 | 4.7 and 5.1 |
| cold | 803 | 777 | 5.76 | 5.2 and 5.1 |
| hot | 901 | 824 | 151.99 | 3.4 and 3.3 |
| under_load | 2,984 | 2,315 | 679.08 | 3.0 and 6.4 |

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | empty |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 37.7 | 14.1 | 21.3 | 24.9 | 40.7 | 65.6 | 65.6 | 100 | 0 | 0 |
| service_errors_newest_100 | 87.1 | 23.5 | 52.0 | 53.0 | 23.0 | 45.2 | 45.2 | 100 | 0 | 0 |
| service_30m_newest_100 | 27.1 | 11.9 | 22.1 | 23.1 | 13.9 | 32.8 | 32.8 | 100 | 0 | 0 |
| pod_newest_100 | 22.5 | 20.1 | 29.8 | 31.4 | 32.3 | 79.0 | 79.0 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 150.1 | 130.6 | 147.4 | 150.5 | 527.2 | 960.8 | 960.8 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 25.4 | 25.6 | 42.5 | 42.6 | 1,644.1 | 2,702.8 | 2,702.8 | 100 | 0 | 0 |
| rare_phrase | 64.5 | 26.0 | 29.5 | 30.2 | 57.1 | 90.2 | 90.2 | 7 | 0 | 0 |
| rare_token | 37.7 | 21.6 | 23.3 | 23.8 | 73.4 | 101.5 | 101.5 | 6 | 0 | 0 |
| request_id | 319.1 | 244.1 | 253.9 | 254.9 | 1,203.3 | 1,859.3 | 1,859.3 | 1 | 0 | 0 |
| count_common_substring | 256.0 | 233.6 | 306.4 | 313.6 | 1,459.3 | 2,466.5 | 2,466.5 | 1 | 0 | 0 |
| spans_by_trace_id | 40.6 | 26.4 | 44.6 | 52.2 | 77.7 | 103.0 | 103.0 | 8 | 0 | 0 |
| trace_endpoint | 44.2 | 29.8 | 34.4 | 36.1 | 122.0 | 203.9 | 203.9 | 21 | 0 | 0 |
| count_by_service_minute_1h | 10.1 | 8.4 | 9.8 | 10.2 | 31.2 | 37.1 | 37.1 | 1,149 | 0 | 0 |
| count_by_service_minute_all | 130.3 | 128.0 | 131.3 | 131.5 | 831.2 | 1,792.7 | 1,792.7 | 81,832 | 0 | 0 |
| count_by_severity | 76.7 | 72.7 | 73.8 | 74.5 | 717.4 | 992.3 | 992.3 | 4 | 0 | 0 |
| span_duration_by_service | 42.9 | 33.0 | 37.0 | 65.5 | 114.3 | 230.7 | 230.7 | 17 | 0 | 0 |
| distinct_users_by_service | 507.2 | 438.7 | 440.9 | 440.9 | 8,995.6 | 12,621.0 | 12,621.0 | 20 | 0 | 0 |
| error_count_by_service | 55.4 | 51.5 | 55.8 | 58.3 | 1,092.6 | 1,241.1 | 1,241.1 | 10 | 0 | 0 |

Background load: 170,276 rows/s reached, 170,581 wanted. It added 33,000,000 log lines by the end of the phase, so those queries read more data.
