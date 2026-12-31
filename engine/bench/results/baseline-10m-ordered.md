# Benchmark baseline-10m-ordered

10,000,000 log lines and 2,000,000 spans over 3.0 days, seed 1. Started 2026-12-31T07:56:01+0530 on macOS-26.6.2-arm64-arm-64bit-Mach-O.

## Corpus

| signal | otlp_proto_bytes_per_row | otlp_json_bytes_per_row | ndjson_bytes_per_row | ndjson_zstd_ratio | distinct_templates |
|---|---|---|---|---|---|
| logs | 366.129 | 691.636 | 849.589 | 11.638 | 62 |
| traces | 348.497 | 768.69 | 848.722 | 15.784 | 37 |

## Ingest

| signal | rows/s | payload MB/s | ack p50 ms | ack p99 ms | retries | server CPU s | server CPU us/row | server cores | settle s |
|---|---|---|---|---|---|---|---|---|---|
| traces | 1,183,031 | 413 | 27.587 | 92.751 | 0 | 3.25 | 2.5 | 1.87 | 3.54 |
| logs | 501,144 | 183 | 51.984 | 297.481 | 32 | 27.65 | 2.941 | 1.38 | 2.848 |

CPU us/row includes the time to settle after the load. The other CPU columns do not.

## Server during each phase

| phase | peak RSS MB | mean RSS MB | CPU seconds | peak rows in memory MB | peak WAL MB | machine load, start and end |
|---|---|---|---|---|---|---|
| load_traces | 1,375 | 852 | 3.25 | 653 | 927 | 10.8 and 10.8 |
| load_logs | 1,781 | 1,434 | 27.65 | 1,072 | 5,062 | 10.2 and 13.2 |

The machine load is the 1 minute load average. It includes this benchmark.
