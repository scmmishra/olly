# Benchmark iter3-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T17:52:30+0530 on macOS-26.6.2-arm64-arm-64bit-Mach-O.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 2,134,415 | 745 | 13.067 | 68.577 | 0 | 2.98 | 1.495 | 3.06 | 1.321 |
| logs | 1,548,551 | 566 | 19.109 | 81.538 | 0 | 29.62 | 3.017 | 4.55 | 1.974 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 403 MB on disk, 33.59 bytes per row, after the restart.
- traces: 63 MB in segment files, 31.3 bytes per row.
- logs: 340 MB in segment files, 34.04 bytes per row.
- Ready 0.181 s after the start. The stop took 0.027 s.
- The page cache was not dropped (needs root). Cold means a cold process with a warm page cache.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 482 | 244 | 2.98 | 88 | 50 | 3.7 and 3.7 |
| load_logs | 897 | 798 | 29.62 | 276 | 150 | 3.7 and 4.2 |
| cold | 174 | 127 | 0.57 | 0 | 0 | 4.2 and 4.2 |
| hot | 186 | 183 | 13.02 | 0 | 0 | 4.2 and 4.8 |
| under_load | 722 | 684 | 12.88 | 225 | 122 | 4.6 and 4.6 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 1 cold, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run.

| query | cold | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 1.5 | 0.7 | 1.4 | 1.5 | 0.5 | 0.6 | 0.6 | 100 | 0 | 0 |
| service_errors_newest_100 | 6.0 | 1.8 | 3.7 | 3.8 | 0.6 | 2.4 | 2.4 | 100 | 0 | 0 |
| service_30m_newest_100 | 1.3 | 0.9 | 1.3 | 1.3 | 0.9 | 1.3 | 1.3 | 100 | 0 | 0 |
| pod_newest_100 | 1.8 | 1.4 | 2.2 | 2.3 | 1.9 | 3.5 | 3.5 | 100 | 0 | 0 |
| rare_attribute_newest_100 | 6.5 | 4.8 | 5.3 | 5.3 | 1.0 | 2.4 | 2.4 | 100 | 0 | 0 |
| substring_in_token_newest_100 | 2.1 | 1.3 | 1.4 | 1.5 | 0.7 | 7.9 | 7.9 | 100 | 0 | 0 |
| rare_phrase | 9.4 | 3.2 | 9.9 | 9.9 | 5.7 | 17.1 | 17.1 | 7 | 0 | 0 |
| rare_token | 3.6 | 2.9 | 3.1 | 3.1 | 6.6 | 6.8 | 6.8 | 6 | 0 | 0 |
| request_id | 2.3 | 2.1 | 2.6 | 2.6 | 4.0 | 53.3 | 53.3 | 1 | 0 | 0 |
| count_common_substring | 38.2 | 36.8 | 47.3 | 47.5 | 98.6 | 173.1 | 173.1 | 1 | 0 | 0 |
| spans_by_trace_id | 1.1 | 0.9 | 1.0 | 1.0 | 3.8 | 4.9 | 4.9 | 8 | 0 | 0 |
| trace_endpoint | 1.1 | 1.1 | 1.5 | 1.6 | 5.6 | 9.1 | 9.1 | 21 | 0 | 0 |
| count_by_service_minute_1h | 0.6 | 0.5 | 0.5 | 0.5 | 0.6 | 2.2 | 2.2 | 1,148 | 0 | 0 |
| count_by_service_minute_all | 7.1 | 5.8 | 6.1 | 7.2 | 7.8 | 9.8 | 9.8 | 81,803 | 0 | 0 |
| count_by_severity | 1.0 | 0.7 | 0.8 | 0.8 | 1.3 | 1.3 | 1.3 | 4 | 0 | 0 |
| span_duration_by_service | 2.8 | 2.6 | 2.8 | 2.8 | 3.3 | 3.5 | 3.5 | 17 | 0 | 0 |
| distinct_users_by_service | 14.1 | 14.7 | 15.6 | 15.8 | 29.1 | 55.1 | 55.1 | 20 | 0 | 0 |
| error_count_by_service | 0.8 | 0.7 | 0.8 | 0.8 | 1.5 | 1.7 | 1.7 | 10 | 0 | 0 |

Background load: 773,643 rows/s reached, 774,275 wanted. It added 9,510,000 log lines by the end of the phase, so those queries read more data.
