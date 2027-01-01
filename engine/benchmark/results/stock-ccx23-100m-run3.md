# ClickHouse benchmark stock-ccx23-100m-run3, profile stock

100,000,000 log lines and 100,000,000 spans over 3.0 days, seed 1, corpus `standard`. Started 2026-12-31T23:34:11+0000.

- Machine: Hetzner CCX23, 4 dedicated vCPU AMD EPYC-Milan, 15.2 GB, Ubuntu 24.04, 4 CPUs.
- ClickHouse 26.12.13.5, otelcol-contrib version 0.167.0.
- Schema: created by the ClickHouse exporter of the collector, with its indexes. See the `.schema.sql` file.
- Query settings that differ from the default: none, and a time limit of 60 s.
- Server settings that the package or this benchmark set: max_thread_pool_size=10000, max_server_memory_usage=13307953680, max_server_memory_usage_to_ram_ratio=0.9, max_concurrent_queries=1000, uncompressed_cache_size=8184522752, query_condition_cache_size=106700800, concurrent_threads_soft_limit_num=0, concurrent_threads_soft_limit_ratio_to_cores=2, concurrent_threads_scheduler=max_min_fair, async_load_databases=0, keep_alive_timeout=30, total_memory_profiler_step=4194304, total_memory_tracker_sample_probability=0, dictionaries_lazy_load=1, wait_dictionaries_load_at_startup=1, remap_executable=0, mlock_executable=1, mlock_executable_min_total_memory_amount_bytes=5000000000, seccomp=trap, filesystem_isolation=disabled, logger.level=information.
- Durability: ClickHouse does not sync an insert to disk before it acknowledges it. This is its default.

## Ingest, direct insert

| signal | rows/s | wire MB/s | insert p50 ms | insert p99 ms | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|
| traces | 238,472 | 20 | 8402.268 | 11343.039 | 1625.85 | 16.795 | 3.88 | 36.753 |
| logs | 233,096 | 20 | 8763.301 | 11376.88 | 1657.64 | 17.297 | 3.86 | 40.3 |

Native format with LZ4 over HTTP, 500,000 rows per insert, 4 connections. The files were made before. CPU us/row includes the merges after the load. The other CPU columns do not.

## Ingest, OTLP through the collector

| signal | rows | seconds | rows/s | CPU us/row | collector CPU s | ClickHouse CPU s | CPU s of merges after | collector highest RSS MB | ClickHouse highest RSS MB |
|---|---|---|---|---|---|---|---|---|---|
| traces | 15,740,000 | 125 | 126,126 | 32.398 | 212.74 | 270.81 | 26.39 | 5,443 | 3,249 |
| logs | 15,240,000 | 126 | 121,323 | 33.502 | 193.21 | 288.39 | 28.97 | 6,301 | 3,501 |

From the first request until ClickHouse holds every row. CPU us/row is that of the collector and ClickHouse, with the merges after.

## Disk

- 19,305 MB in active parts, 96.52 bytes per row.
- logs: 10,071 MB, 100.71 bytes per row.
- traces: 9,234 MB, 92.34 bytes per row.
- 39,958 MB in the whole data folder (`du`), with the system tables and parts that are not deleted yet.
- Ready 1.642 s after the start.

| table | rows | parts | MB | bytes per row | columns MB | secondary indexes MB | projections MB |
|---|---|---|---|---|---|---|---|
| otel_logs | 100,000,000 | 6 | 10,071 | 100.71 | 5,708 | 4,362 | 0 |
| otel_traces | 100,000,000 | 6 | 8,943 | 89.43 | 6,426 | 2,516 | 0 |
| otel_traces_trace_id_ts | 12,500,444 | 8 | 292 | 23.34 | 292 | 0 | 0 |

## Server during each phase

| phase | peak RSS MB, each second | highest RSS MB, kernel | mean RSS MB | CPU seconds | seconds |
|---|---|---|---|---|---|
| load_traces | 8,757 | 8,807 | 6,999 | 1625.85 | 419 |
| load_logs | 7,571 | 7,640 | 6,277 | 1657.64 | 429 |
| cold | 899 | 900 | 816 | 686.25 | 190 |
| hot | 1,128 | 1,135 | 980 | 1511.25 | 389 |
| under load, common rate | 2,644 | 2,697 | 1,953 | 4190.66 | 1143 |
| under load, half of own peak | 3,028 | 3,080 | 2,110 | 5156.38 | 1371 |

The cold row is over all the restarts: the highest peak, and the sum of the CPU time.

## Queries, cold

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 10 | 177.4 | 203.4 | 203.4 | 203.4 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 10 | 173.3 | 201.5 | 201.5 | 201.5 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 10 | 125.2 | 172.3 | 172.3 | 172.3 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 10 | 166.0 | 204.3 | 204.3 | 204.3 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10 | 337.3 | 385.0 | 385.0 | 385.0 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 10 | 263.8 | 286.7 | 286.7 | 286.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 10 | 487.5 | 520.2 | 520.2 | 520.2 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 10 | 509.9 | 543.3 | 543.3 | 543.3 | 97 | 0 | 0 | 0 | 0 |
| request_id | 10 | 167.8 | 190.8 | 190.8 | 190.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 10 | 6,648.2 | 6,709.5 | 6,709.5 | 6,709.5 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 10 | 199.9 | 223.4 | 223.4 | 223.4 | 10 | 0 | 0 | 0 | 0 |
| trace_endpoint | 10 | 217.3 | 233.0 | 233.0 | 233.0 | 14 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 10 | 179.3 | 204.2 | 204.2 | 204.2 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 10 | 1,383.9 | 1,406.3 | 1,406.3 | 1,406.3 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 10 | 955.3 | 1,011.0 | 1,011.0 | 1,011.0 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 10 | 1,236.4 | 1,301.3 | 1,301.3 | 1,301.3 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 10 | 4,997.4 | 5,038.1 | 5,038.1 | 5,038.1 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 10 | 727.6 | 757.3 | 757.3 | 757.3 | 10 | 0 | 0 | 0 | 0 |

Each sample had its own restart with an empty page cache. With fewer than 20 samples, the p95 is the worst one.

## Queries, hot

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 18.3 | 23.2 | 24.1 | 24.1 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 20.5 | 28.0 | 29.1 | 29.1 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 10.5 | 14.7 | 18.7 | 18.7 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 15.9 | 20.7 | 21.1 | 21.1 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 134.8 | 165.5 | 166.2 | 166.2 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 85.6 | 96.6 | 98.4 | 98.4 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 171.4 | 194.2 | 210.0 | 210.0 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 184.9 | 201.7 | 218.8 | 218.8 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 29.3 | 34.8 | 37.9 | 37.9 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 5,083.8 | 5,245.2 | 5,247.8 | 5,247.8 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 31.8 | 35.7 | 44.4 | 44.4 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 38.5 | 49.1 | 53.1 | 53.1 | 12 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 22.2 | 23.2 | 24.0 | 24.0 | 1,220 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 1,092.8 | 1,142.9 | 1,143.1 | 1,143.1 | 86,399 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 654.1 | 685.4 | 696.3 | 696.3 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 821.9 | 859.7 | 862.1 | 862.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 4,120.5 | 4,306.1 | 4,341.0 | 4,341.0 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 427.4 | 543.1 | 549.1 | 549.1 | 10 | 0 | 0 | 0 | 0 |

## Queries, under load, common rate

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 36.9 | 86.3 | 89.0 | 89.0 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 45.8 | 96.0 | 106.9 | 106.9 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 16.3 | 29.0 | 44.2 | 44.2 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 30.2 | 135.6 | 139.9 | 139.9 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 268.9 | 3,599.5 | 3,968.8 | 3,968.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 109.0 | 1,092.3 | 1,462.3 | 1,462.3 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 317.4 | 887.8 | 1,001.3 | 1,001.3 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 340.9 | 802.9 | 843.8 | 843.8 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 51.4 | 115.7 | 123.2 | 123.2 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 12,753.6 | 23,740.5 | 24,246.2 | 24,246.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 81.6 | 180.5 | 241.0 | 241.0 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 98.3 | 200.0 | 208.9 | 208.9 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 51.1 | 165.6 | 178.8 | 178.8 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 2,716.9 | 5,838.8 | 6,519.3 | 6,519.3 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 2,003.9 | 3,822.9 | 3,892.7 | 3,892.7 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 1,837.6 | 4,461.0 | 4,513.1 | 4,513.1 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 10,842.2 | 19,308.6 | 27,563.4 | 27,563.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 1,104.7 | 2,746.8 | 3,460.9 | 3,460.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 114,992 rows/s reached, 115,000 wanted, over the 1,143 s of the queries. The state added 132,601,743 logs, all later than the range of the queries.

## Queries, under load, half of own peak

| query | samples | p50 ms | p95 ms | p99 ms | max ms | mean results | timeouts | errors | wrong | left out |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 30 | 40.8 | 90.7 | 103.7 | 103.7 | 100 | 0 | 0 | 0 | 0 |
| service_errors_newest_100 | 30 | 48.9 | 97.1 | 113.7 | 113.7 | 100 | 0 | 0 | 0 | 0 |
| service_30m_newest_100 | 30 | 16.5 | 32.9 | 33.9 | 33.9 | 100 | 0 | 0 | 0 | 0 |
| pod_newest_100 | 30 | 31.8 | 224.2 | 251.2 | 251.2 | 100 | 0 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 30 | 257.9 | 3,220.4 | 3,502.8 | 3,502.8 | 100 | 0 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 30 | 116.7 | 1,697.2 | 2,014.7 | 2,014.7 | 100 | 0 | 0 | 0 | 0 |
| rare_phrase | 30 | 361.3 | 993.1 | 1,030.5 | 1,030.5 | 100 | 0 | 0 | 0 | 0 |
| rare_token | 30 | 472.0 | 1,133.8 | 1,177.0 | 1,177.0 | 97 | 0 | 0 | 0 | 0 |
| request_id | 30 | 62.2 | 141.3 | 158.8 | 158.8 | 1 | 0 | 0 | 0 | 0 |
| count_common_substring | 30 | 16,059.4 | 29,675.6 | 31,161.2 | 31,161.2 | 1 | 0 | 0 | 0 | 0 |
| spans_by_trace_id | 30 | 94.1 | 215.5 | 245.8 | 245.8 | 8 | 0 | 0 | 0 | 0 |
| trace_endpoint | 30 | 117.0 | 301.6 | 329.2 | 329.2 | 10 | 0 | 0 | 0 | 0 |
| count_by_service_minute_1h | 30 | 66.0 | 174.0 | 177.8 | 177.8 | 1,219 | 0 | 0 | 0 | 0 |
| count_by_service_minute_all | 30 | 2,851.0 | 6,492.4 | 8,980.1 | 8,980.1 | 86,400 | 0 | 0 | 0 | 0 |
| count_by_severity | 30 | 2,065.5 | 4,593.8 | 5,059.2 | 5,059.2 | 4 | 0 | 0 | 0 | 0 |
| span_duration_by_service | 30 | 2,073.6 | 6,311.4 | 6,832.7 | 6,832.7 | 17 | 0 | 0 | 0 | 0 |
| distinct_users_by_service | 30 | 12,429.8 | 31,498.2 | 32,061.4 | 32,061.4 | 20 | 0 | 0 | 0 | 0 |
| error_count_by_service | 30 | 1,368.7 | 3,251.3 | 3,779.9 | 3,779.9 | 10 | 0 | 0 | 0 | 0 |

Background load: 121,110 rows/s reached, 121,209 wanted, over the 1,371 s of the queries. The state added 167,501,818 logs, all later than the range of the queries.

## Rows held at the end of each state

| state | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| hot | 100,000,000 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, common rate | 232,601,743 | 100,000,000 | 100,000,000 | 100,000,000 |
| under load, half of own peak | 267,501,818 | 100,000,000 | 100,000,000 | 100,000,000 |
