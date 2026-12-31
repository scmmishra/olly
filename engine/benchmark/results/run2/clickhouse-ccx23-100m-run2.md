# ClickHouse benchmark clickhouse-ccx23-100m-run2

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T18:25:11+0000.

- Machine: olly-ch, AMD EPYC-Milan Processor x 4, 15.2 GB, Linux 6.8.0-163-generic, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none.
- Server settings that the package's config.xml or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13764895927, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184518656, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=1, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- `clickhouse-config.xml` lowers the log level and turns off trace_log, text_log and processors_profile_log. The query cache is off, which is the default.

## Notes

- count_common_substring (text index): 26 runs left out after 3 timeouts
- count_common_substring (text index): 14 runs left out after 3 timeouts

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 332,303 | 28 | 6058.662 | 8338.511 | 237.27 | 12.008 | 3.94 | 1.513 |
| logs | 241,517 | 21 | 8253.63 | 11356.304 | 1605.77 | 16.588 | 3.88 | 34.256 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector peak RSS MB | ClickHouse peak RSS MB |
|---|---|---|---|---|---|---|---|---|
| traces | 1,000,000 | 141,984 | 28.08 | 15.6 | 11.17 | 1.31 | 4,234 | 2,512 |
| logs | 5,000,000 | 137,197 | 30.252 | 61.64 | 79.29 | 10.33 | 6,049 | 3,195 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk and restart

- 11,804 MB in active parts, 98.37 bytes per row.
- logs: 9,967 MB, 99.67 bytes per row.
- traces: 1,837 MB, 91.86 bytes per row.
- Ready 1.647 s after the start. The stop took 0.258 s.
- The page cache was dropped before the cold run.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB |
|---|---|---|---|---|---|---|
| otel_logs | 100,000,000 | 17 | 9,967 | 99.67 | 5,700 | 4,265 |
| otel_traces | 20,000,000 | 14 | 1,778 | 88.92 | 1,290 | 488 |
| otel_traces_trace_id_ts | 2,500,317 | 4 | 59 | 23.53 | 59 | 0 |

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | machine load, start and end |
|---|---|---|---|---|
| load_traces | 8,668 | 6,668 | 237.27 | 5.9 and 5.7 |
| load_logs | 7,611 | 6,321 | 1605.77 | 17.1 and 7.9 |
| cold | 925 | 863 | 42.15 | 4.9 and 4.7 |
| hot | 1,664 | 1,183 | 2230.24 | 2.9 and 4.2 |
| under_load | 2,816 | 2,098 | 3544.61 | 3.1 and 4.7 |

## Query latency in ms

Runs per query: 3 cold, each after its own restart, 30 hot, 20 under load. With fewer than 100 runs, p99 is the slowest run. A query is stopped after 60 s and counts with that time.

| query | cold, first round | cold median | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | timeouts | empty |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 50.8 | 49.4 | 20.2 | 23.2 | 31.2 | 27.9 | 33.3 | 34.9 | 100 | 0 | 0 | 0 |
| service_errors_newest_100 | 46.5 | 48.4 | 23.3 | 31.0 | 31.3 | 30.4 | 35.4 | 36.0 | 100 | 0 | 0 | 0 |
| service_30m_newest_100 | 16.3 | 16.0 | 9.2 | 12.9 | 13.1 | 12.0 | 15.8 | 16.5 | 100 | 0 | 0 | 0 |
| pod_newest_100 | 19.2 | 19.5 | 13.5 | 17.0 | 18.2 | 15.9 | 18.4 | 18.8 | 100 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 174.0 | 174.0 | 131.2 | 146.3 | 148.8 | 113.1 | 148.3 | 176.7 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100, scan from the newest row | 63.4 | 64.6 | 59.7 | 66.7 | 70.3 | 52.8 | 70.4 | 76.3 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100, text index | 237.6 | 234.0 | 179.2 | 209.0 | 222.0 | 324.8 | 407.4 | 1,002.7 | 100 | 0 | 0 | 0 |
| rare_phrase | 347.5 | 336.8 | 169.6 | 176.8 | 192.3 | 347.6 | 578.0 | 590.6 | 100 | 0 | 0 | 0 |
| rare_token | 305.0 | 289.3 | 176.8 | 184.7 | 190.1 | 291.2 | 329.6 | 341.2 | 97 | 0 | 0 | 0 |
| request_id | 2,360.6 | 2,343.8 | 1,934.2 | 2,017.4 | 2,033.9 | 3,820.1 | 5,765.0 | 7,289.4 | 1 | 0 | 0 | 0 |
| count_common_substring, text index | 2,172.9 | 2,172.9 | 60,000.0 | 60,000.0 | 60,000.0 | 8,087.1 | 60,000.0 | 60,000.0 | 1 | 6 | 6 | 0 |
| count_common_substring, plain scan | 5,728.6 | 5,728.6 | 4,390.5 | 4,557.0 | 4,572.4 | 10,909.4 | 18,894.5 | 19,043.2 | 1 | 0 | 0 | 0 |
| spans_by_trace_id | 37.3 | 35.6 | 29.7 | 38.2 | 40.0 | 100.8 | 139.3 | 176.7 | 8 | 0 | 0 | 0 |
| trace_endpoint | 38.3 | 38.3 | 31.8 | 35.8 | 38.0 | 99.8 | 141.1 | 142.6 | 19 | 0 | 0 | 0 |
| count_by_service_minute_1h | 20.7 | 20.3 | 20.5 | 25.8 | 27.5 | 46.1 | 64.1 | 73.8 | 1,219 | 0 | 0 | 0 |
| count_by_service_minute_all | 1,110.8 | 1,110.8 | 1,031.8 | 1,099.5 | 1,210.0 | 3,990.9 | 5,769.6 | 5,853.4 | 86,416 | 0 | 0 | 0 |
| count_by_severity | 624.6 | 635.9 | 622.8 | 647.2 | 665.9 | 2,755.7 | 4,922.2 | 5,165.4 | 4 | 0 | 0 | 0 |
| span_duration_by_service | 334.0 | 324.0 | 259.0 | 298.5 | 315.4 | 861.4 | 1,384.9 | 1,660.5 | 17 | 0 | 0 | 0 |
| distinct_users_by_service | 4,500.9 | 4,463.2 | 4,050.3 | 4,292.4 | 4,302.8 | 9,701.0 | 19,065.4 | 22,253.6 | 20 | 0 | 0 | 0 |
| error_count_by_service | 418.8 | 415.8 | 407.7 | 481.1 | 481.9 | 851.0 | 1,484.2 | 1,697.0 | 10 | 0 | 0 | 0 |

Background load: 114,986 rows/s reached, 115,000 wanted. It added 113,801,701 log lines by the end of the phase. They are later than the range of the queries.

## Rows held at the end of each phase

| phase | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| hot | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| under_load | 213,801,701 | 100,000,000 | 20,000,000 | 20,000,000 |
