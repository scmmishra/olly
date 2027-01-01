# ClickHouse benchmark tuned-ccx23-100m-run3, profile tuned

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T23:09:50+0000.

- Machine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: `tuned-schema.sql`. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13826735236, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 530,616 | 39 | 3672.838 | 5628.832 | 736.27 | 8.528 | 3.91 | 39.852 |
| logs | 309,150 | 27 | 6650.429 | 8669.622 | 1254.85 | 13.214 | 3.88 | 35.229 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Disk

- 14,644 MB in active parts, 73.22 bytes per row.
- logs: 8,794 MB, 87.94 bytes per row.
- traces: 5,850 MB, 58.5 bytes per row.
- 32,748 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 2.18 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 100,000,000 | 6 | 8,794 | 87.94 | 5,692 | 3,101 | 0 |
| otel_traces | 100,000,000 | 6 | 5,850 | 58.5 | 5,850 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 4,243 | 4,315 | 3,659 | 736.27 | 188 |
| load_logs | 5,936 | 6,055 | 5,050 | 1254.85 | 323 |
| cold | 871 | 871 | 802 | 607.76 | 171 |
| hot | 1,136 | 1,141 | 957 | 1276.92 | 328 |
| under load, common rate | 1,984 | 2,015 | 1,542 | 2320.49 | 664 |
| under load, half of own peak | 2,449 | 2,518 | 1,911 | 4652.13 | 1214 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 201.6 | 233.3 | 233.3 | 233.3 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 200.6 | 223.8 | 223.8 | 223.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 97.4 | 150.6 | 150.6 | 150.6 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 196.7 | 228.8 | 228.8 | 228.8 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 362.5 | 375.2 | 375.2 | 375.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 252.1 | 283.5 | 283.5 | 283.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 496.4 | 526.4 | 526.4 | 526.4 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 519.3 | 542.4 | 542.4 | 542.4 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 218.0 | 239.4 | 239.4 | 239.4 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 6,818.3 | 6,917.9 | 6,917.9 | 6,917.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 133.1 | 183.2 | 183.2 | 183.2 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 219.5 | 239.2 | 239.2 | 239.2 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 177.0 | 205.3 | 205.3 | 205.3 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 223.8 | 256.7 | 256.7 | 256.7 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 167.3 | 212.8 | 212.8 | 212.8 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 1,439.5 | 1,505.7 | 1,505.7 | 1,505.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 5,142.3 | 5,172.7 | 5,172.7 | 5,172.7 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 194.6 | 219.6 | 219.6 | 219.6 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 16.6 | 20.3 | 41.1 | 41.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 20.1 | 26.6 | 45.6 | 45.6 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 9.5 | 17.2 | 17.2 | 17.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 14.5 | 20.2 | 21.8 | 21.8 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 107.6 | 131.1 | 142.3 | 142.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 55.9 | 65.9 | 73.3 | 73.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 131.5 | 142.0 | 167.1 | 167.1 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 132.0 | 154.3 | 194.3 | 194.3 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 28.5 | 31.9 | 46.2 | 46.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 5,052.7 | 5,204.2 | 5,247.9 | 5,247.9 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 15.9 | 17.5 | 18.5 | 18.5 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 21.1 | 24.3 | 25.4 | 25.4 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 19.5 | 25.5 | 25.7 | 25.7 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 41.0 | 55.3 | 61.0 | 61.0 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 16.6 | 20.8 | 23.5 | 23.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 932.4 | 1,008.7 | 1,009.8 | 1,009.8 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 4,296.6 | 4,473.0 | 4,507.2 | 4,507.2 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 16.2 | 17.4 | 17.7 | 17.7 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 26.9 | 51.2 | 74.7 | 74.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 32.5 | 59.0 | 73.8 | 73.8 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 13.2 | 21.9 | 24.0 | 24.0 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 20.3 | 139.8 | 141.5 | 141.5 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 143.4 | 1,526.4 | 1,782.3 | 1,782.3 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 65.5 | 93.5 | 96.5 | 96.5 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 208.3 | 268.2 | 354.1 | 354.1 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 223.7 | 349.1 | 486.2 | 486.2 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 37.3 | 70.8 | 108.6 | 108.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 8,800.8 | 13,123.6 | 16,365.8 | 16,365.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 22.7 | 44.7 | 45.8 | 45.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 35.6 | 99.5 | 101.9 | 101.9 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 36.3 | 128.3 | 136.1 | 136.1 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 67.5 | 149.7 | 184.0 | 184.0 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 25.4 | 57.5 | 63.1 | 63.1 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 1,800.6 | 3,884.0 | 4,101.1 | 4,101.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 8,633.8 | 15,338.1 | 16,150.1 | 16,150.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 20.1 | 35.6 | 39.6 | 39.6 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,986 rows/s reached, 115,000 wanted, over the 664 s of the queries. The state added 77,601,742 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 39.7 | 87.8 | 105.9 | 105.9 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 44.5 | 96.1 | 138.4 | 138.4 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 14.8 | 43.1 | 43.7 | 43.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 29.5 | 146.4 | 208.1 | 208.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 230.9 | 2,756.1 | 2,848.7 | 2,848.7 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 83.7 | 977.6 | 1,127.0 | 1,127.0 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 259.4 | 994.1 | 1,023.2 | 1,023.2 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 270.7 | 824.0 | 861.2 | 861.2 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 61.0 | 149.0 | 152.6 | 152.6 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 15,445.3 | 32,684.4 | 35,751.3 | 35,751.3 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 30.5 | 51.3 | 51.4 | 51.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 74.6 | 113.6 | 117.8 | 117.8 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 63.8 | 149.5 | 158.8 | 158.8 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 100.1 | 159.4 | 159.4 | 159.4 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 30.0 | 72.7 | 77.5 | 77.5 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 3,961.2 | 5,986.6 | 7,226.6 | 7,226.6 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 16,752.8 | 25,891.6 | 26,810.3 | 26,810.3 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 28.7 | 57.9 | 58.9 | 58.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 160,672 rows/s reached, 160,757 wanted, over the 1,214 s of the queries. The state added 196,902,213 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 177,601,742 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 296,902,213 | 100,000,000 | 100,000,000 | 100,000,000 |
