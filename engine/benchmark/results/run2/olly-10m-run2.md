# Benchmark olly-10m

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T18:11:43+0000 on Linux-6.8.0-163-generic-x86_64-with-glibc2.39.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,147,348 | 400 | 26.81 | 64.293 | 0 | 5.42 | 2.755 | 2.99 | 1.505 |
| logs | 739,953 | 270 | 45.087 | 78.631 | 0 | 45.42 | 4.628 | 3.35 | 1.504 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 403 MB on disk, 33.59 bytes per row, after the restart.
- traces: 63 MB in segment files, 31.31 bytes per row.
- logs: 340 MB in segment files, 34.04 bytes per row.
- Ready 0.102 s after the start. The stop took 0.114 s.
- The page cache was dropped before the cold run.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 466 | 271 | 5.42 | 232 | 131 | 1.3 and 1.8 |
| load_logs | 743 | 692 | 45.42 | 303 | 164 | 1.8 and 4.0 |
| cold | 181 | 149 | 0.72 | 0 | 0 | 4.0 and 4.0 |
| hot | 224 | 176 | 14.62 | 0 | 0 | 3.7 and 3.7 |
| under_load | 442 | 420 | 5.61 | 90 | 49 | 3.3 and 3.3 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 3 cold, each after its own restart, 30 hot, 10 under load. With fewer than 100 runs, p99 is the slowest run. A query that timed out counts with the time until it was stopped.

| query | cold, first round | cold median | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | timeouts | wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 1.3 | 3.0 | 0.8 | 1.8 | 1.9 | 0.9 | 2.0 | 2.0 | 100 | 0 | 0 | 0 |
| service_errors_newest_100 | 11.2 | 12.8 | 2.4 | 6.6 | 7.3 | 2.5 | 8.3 | 8.3 | 100 | 0 | 0 | 0 |
| service_30m_newest_100 | 3.2 | 2.7 | 1.3 | 2.1 | 2.2 | 1.1 | 2.4 | 2.4 | 100 | 0 | 0 | 0 |
| pod_newest_100 | 2.2 | 2.2 | 1.8 | 2.9 | 3.2 | 1.8 | 2.9 | 2.9 | 100 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 10.2 | 10.2 | 8.7 | 10.0 | 10.1 | 8.8 | 12.2 | 12.2 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 3.3 | 3.5 | 1.7 | 1.8 | 1.9 | 1.8 | 3.9 | 3.9 | 100 | 0 | 0 | 0 |
| rare_phrase | 25.0 | 28.0 | 5.3 | 18.4 | 18.5 | 5.4 | 18.9 | 18.9 | 7 | 0 | 0 | 0 |
| rare_token | 9.1 | 9.0 | 5.3 | 5.8 | 6.0 | 5.5 | 7.8 | 7.8 | 6 | 0 | 0 | 0 |
| request_id | 5.5 | 5.0 | 4.0 | 5.6 | 5.9 | 4.1 | 5.6 | 5.6 | 1 | 0 | 0 | 0 |
| count_common_substring | 135.7 | 133.1 | 77.0 | 91.3 | 92.8 | 81.4 | 93.7 | 93.7 | 1 | 0 | 0 | 0 |
| spans_by_trace_id | 2.7 | 2.7 | 1.8 | 2.3 | 3.5 | 1.8 | 2.6 | 2.6 | 8 | 0 | 0 | 0 |
| trace_endpoint | 1.9 | 1.9 | 1.6 | 1.9 | 2.1 | 1.8 | 3.0 | 3.0 | 21 | 0 | 0 | 0 |
| count_by_service_minute_1h | 1.1 | 0.8 | 0.7 | 0.8 | 0.9 | 0.7 | 0.9 | 0.9 | 1,148 | 0 | 0 | 0 |
| count_by_service_minute_all | 21.9 | 25.9 | 13.1 | 16.9 | 20.2 | 16.1 | 19.2 | 19.2 | 81,786 | 0 | 0 | 0 |
| count_by_severity | 1.1 | 1.1 | 0.7 | 1.0 | 1.2 | 0.6 | 1.0 | 1.0 | 4 | 0 | 0 | 0 |
| span_duration_by_service | 10.6 | 10.6 | 5.9 | 6.5 | 7.6 | 5.8 | 8.3 | 8.3 | 17 | 0 | 0 | 0 |
| distinct_users_by_service | 31.6 | 31.6 | 20.6 | 23.0 | 23.5 | 20.5 | 22.6 | 22.6 | 20 | 0 | 0 | 0 |
| error_count_by_service | 0.9 | 0.9 | 0.6 | 1.1 | 1.3 | 0.6 | 0.9 | 0.9 | 10 | 0 | 0 | 0 |

Background load: 59,911 rows/s reached, 60,000 wanted. It added 705,000 log lines by the end of the phase. They are later than the range of the queries.

## Rows held at the end of each phase

| phase | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| hot | 10,000,000 | 10,000,000 | 2,000,000 | 2,000,000 |
| under_load | 10,705,000 | 10,000,000 | 2,000,000 | 2,000,000 |
