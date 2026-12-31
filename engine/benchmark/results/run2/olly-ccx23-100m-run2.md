# Benchmark olly-ccx23-100m-run2

100,000,000 log lines and 20,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T18:26:42+0000 on Linux-6.8.0-163-generic-x86_64-with-glibc2.39.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.763 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.97 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,010,048 | 352 | 30.873 | 60.944 | 0 | 61.78 | 3.103 | 3.11 | 1.508 |
| logs | 713,085 | 260 | 46.585 | 81.641 | 0 | 470.54 | 4.712 | 3.35 | 1.506 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Disk and restart

- 3,971 MB on disk, 33.09 bytes per row, after the restart.
- traces: 619 MB in segment files, 30.96 bytes per row.
- logs: 3,351 MB in segment files, 33.51 bytes per row.
- Ready 0.457 s after the start. The stop took 0.165 s.
- The page cache was dropped before the cold run.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 598 | 531 | 61.78 | 254 | 143 | 2.2 and 4.5 |
| load_logs | 973 | 902 | 470.54 | 329 | 188 | 4.5 and 10.0 |
| cold | 818 | 682 | 6.24 | 0 | 0 | 9.2 and 8.7 |
| hot | 885 | 844 | 135.64 | 0 | 0 | 8.0 and 6.2 |
| under_load | 1,303 | 1,241 | 109.76 | 154 | 83 | 5.4 and 5.4 |

The machine load is the 1 minute load average. It includes this benchmark.

## Query latency in ms

Runs per query: 3 cold, each after its own restart, 30 hot, 20 under load. With fewer than 100 runs, p99 is the slowest run. A query that timed out counts with the time until it was stopped.

| query | cold, first round | cold median | hot p50 | hot p95 | hot p99 | load p50 | load p95 | load p99 | mean results | errors | timeouts | wrong |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| service_newest_100 | 2.9 | 5.5 | 1.2 | 2.3 | 2.6 | 2.5 | 5.7 | 6.0 | 100 | 0 | 0 | 0 |
| service_errors_newest_100 | 34.5 | 32.9 | 2.9 | 6.7 | 6.8 | 3.1 | 9.2 | 13.5 | 100 | 0 | 0 | 0 |
| service_30m_newest_100 | 6.4 | 6.4 | 2.1 | 4.4 | 4.8 | 1.9 | 3.9 | 4.7 | 100 | 0 | 0 | 0 |
| pod_newest_100 | 5.6 | 7.2 | 2.4 | 3.7 | 4.1 | 2.6 | 3.6 | 3.6 | 100 | 0 | 0 | 0 |
| rare_attribute_newest_100 | 20.8 | 28.3 | 10.3 | 11.8 | 12.1 | 11.0 | 13.3 | 14.0 | 100 | 0 | 0 | 0 |
| substring_in_token_newest_100 | 4.5 | 5.2 | 1.5 | 1.9 | 2.1 | 1.5 | 1.8 | 1.9 | 100 | 0 | 0 | 0 |
| rare_phrase | 398.1 | 418.2 | 67.2 | 239.5 | 241.1 | 74.7 | 271.8 | 305.0 | 100 | 0 | 0 | 0 |
| rare_token | 136.6 | 137.9 | 65.0 | 83.3 | 85.9 | 70.5 | 174.2 | 221.9 | 97 | 0 | 0 | 0 |
| request_id | 53.5 | 52.6 | 35.4 | 49.3 | 83.8 | 36.6 | 50.7 | 52.5 | 1 | 0 | 0 | 0 |
| count_common_substring | 2,093.5 | 2,093.5 | 898.9 | 1,028.8 | 1,039.4 | 987.1 | 1,398.6 | 1,401.6 | 1 | 0 | 0 | 0 |
| spans_by_trace_id | 11.6 | 11.7 | 3.7 | 4.9 | 5.5 | 3.9 | 5.3 | 6.0 | 8 | 0 | 0 | 0 |
| trace_endpoint | 7.7 | 8.3 | 4.3 | 6.6 | 6.8 | 3.5 | 4.5 | 4.8 | 19 | 0 | 0 | 0 |
| count_by_service_minute_1h | 1.5 | 1.2 | 1.4 | 1.6 | 1.7 | 1.3 | 1.5 | 1.7 | 1,219 | 0 | 0 | 0 |
| count_by_service_minute_all | 36.2 | 38.5 | 28.1 | 32.2 | 32.4 | 29.7 | 33.0 | 33.2 | 86,416 | 0 | 0 | 0 |
| count_by_severity | 8.5 | 7.5 | 7.1 | 7.7 | 7.9 | 7.7 | 10.0 | 10.5 | 4 | 0 | 0 | 0 |
| span_duration_by_service | 154.7 | 173.8 | 55.7 | 57.0 | 59.0 | 61.3 | 63.4 | 64.3 | 17 | 0 | 0 | 0 |
| distinct_users_by_service | 251.2 | 277.6 | 118.9 | 121.8 | 123.8 | 131.0 | 249.8 | 275.0 | 20 | 0 | 0 | 0 |
| error_count_by_service | 8.1 | 7.5 | 6.9 | 8.3 | 8.9 | 7.4 | 9.4 | 9.5 | 10 | 0 | 0 | 0 |

Background load: 114,819 rows/s reached, 115,000 wanted. It added 4,500,000 log lines by the end of the phase. They are later than the range of the queries.

## Rows held at the end of each phase

| phase | logs | logs in the queried range | spans | spans in the queried range |
|---|---|---|---|---|
| cold | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| hot | 100,000,000 | 100,000,000 | 20,000,000 | 20,000,000 |
| under_load | 104,500,000 | 100,000,000 | 20,000,000 | 20,000,000 |
