# ClickHouse benchmark clickhouse-ccx23-100m

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T12:29:19+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none.
- Server settings that the package's config.xml or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13695255014, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184518656, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- `clickhouse-config.xml` lowers the log level and turns off trace_log, text_log and processors_profile_log. The query cache is off, which is the default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 314,902 | 26 | 6040.938 | 8289.039 | 248.04 | 12.713 | 3.91 | 4.032 |
| logs | 227,277 | 20 | 8888.475 | 12281.086 | 1706.55 | 17.585 | 3.88 | 35.732 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector peak RSS MB | ClickHouse peak RSS MB |
|---|---|---|---|---|---|---|---|---|
| traces | 1,000,000 | 138,235 | 29.66 | 16.21 | 11.45 | 2.0 | 4,342 | 2,983 |
| logs | 5,000,000 | 130,106 | 31.428 | 64.59 | 83.86 | 8.69 | 6,106 | 3,257 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk and restart

- 11,783 MB in active parts, 98.19 bytes per row.
- logs: 9,946 MB, 99.46 bytes per row.
- traces: 1,837 MB, 91.87 bytes per row.
- Ready 1.462 s after the start. The stop took 0.256 s.
- The page cache was dropped before the cold run.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB |
|---|---|---|---|---|---|---|
| otel_logs | 100,000,000 | 7 | 9,946 | 99.46 | 5,699 | 4,245 |
| otel_traces | 20,000,000 | 13 | 1,779 | 88.94 | 1,290 | 488 |
| otel_traces_trace_id_ts | 2,500,488 | 8 | 59 | 23.43 | 59 | 0 |

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | machine load, start and end |
|---|---|---|---|---|
| load_traces | 8,787 | 6,794 | 248.04 | 16.6 and 9.4 |
| load_logs | 7,625 | 6,438 | 1706.55 | 6.4 and 7.9 |
| cold | 899 | 847 | 41.56 | 4.9 and 4.8 |
| hot | 1,963 | 1,581 | 8910.34 | 3.2 and 4.1 |

## Query latency in ms

Runs per query: 1 cold, 30 hot, 0 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | empty |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 39.1 | 18.1 | 20.5 | 25.1 | - | - | - | 100 | 0 | 0 |
| service_errors_newest_100 | 37.8 | 19.9 | 26.5 | 26.9 | - | - | - | 100 | 0 | 0 |
| service_30m_newest_100 | 17.1 | 9.3 | 13.6 | 13.9 | - | - | - | 100 | 0 | 0 |
| pod_newest_100 | 22.3 | 17.5 | 24.9 | 25.3 | - | - | - | 100 | 0 | 0 |
| rare_attribute_newest_100 | 215.1 | 145.2 | 158.9 | 160.6 | - | - | - | 100 | 0 | 0 |
| substring_in_token_newest_100 | 22.6 | 25.1 | 45.5 | 46.2 | - | - | - | 100 | 0 | 0 |
| rare_phrase | 329.4 | 169.0 | 194.9 | 198.0 | - | - | - | 100 | 0 | 0 |
| rare_token | 261.5 | 155.7 | 173.3 | 184.0 | - | - | - | 97 | 0 | 0 |
| request_id | 2,083.0 | 1,730.9 | 1,782.5 | 1,816.5 | - | - | - | 1 | 0 | 0 |
| count_common_substring | 2,121.4 | 2,102.1 | 167,125.2 | 167,917.6 | - | - | - | 1 | 0 | 0 |
| spans_by_trace_id | 35.5 | 30.9 | 38.4 | 39.9 | - | - | - | 8 | 0 | 0 |
| trace_endpoint | 30.0 | 29.6 | 35.1 | 37.7 | - | - | - | 19 | 0 | 0 |
| count_by_service_minute_1h | 21.2 | 20.6 | 22.0 | 22.0 | - | - | - | 1,219 | 0 | 0 |
| count_by_service_minute_all | 1,003.0 | 1,033.7 | 1,075.5 | 1,166.3 | - | - | - | 86,414 | 0 | 0 |
| count_by_severity | 690.9 | 619.0 | 648.7 | 727.2 | - | - | - | 4 | 0 | 0 |
| span_duration_by_service | 324.1 | 259.9 | 268.5 | 292.9 | - | - | - | 17 | 0 | 0 |
| distinct_users_by_service | 4,456.9 | 3,998.5 | 4,107.9 | 4,162.3 | - | - | - | 20 | 0 | 0 |
| error_count_by_service | 420.3 | 409.1 | 441.2 | 452.6 | - | - | - | 10 | 0 | 0 |
