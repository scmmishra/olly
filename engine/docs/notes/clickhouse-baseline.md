# ClickHouse baseline for logs and traces, from public numbers

Compiled 2026-12-31. We did not run ClickHouse. Every measured number below comes from a page or file that was opened for this note.

## How to read this

- **Measured** means the source reports the number.
- **Derived** means we did arithmetic on a source number. The arithmetic is shown.
- **Estimate** means our extrapolation. Estimates appear only in the last table.
- "Not stated" means the source does not give the hardware or the dataset.
- A cloud vCPU on x86 is a hyperthread, which is half a physical core. An AWS Graviton vCPU and an Apple core are full physical cores.
- `Vendor` marks a source that sells a competing product. `CH` marks a source published by ClickHouse.

The target is the local test machine. It is an Apple M1 Pro with 6 performance cores, 2 efficiency cores and 16 GB of RAM (read with `sysctl`).

### The four sources that matter most

| Source | Why it matters | Hardware | URL |
|---|---|---|---|
| SearchBench | 100M and 1B rows of OTel logs, cold and hot, per query | GCP n2-standard-32: 32 vCPU (16 physical cores), 128 GB, pd-ssd | https://github.com/serenedb/searchbench |
| OpenObserve benchmark (`Vendor`) | 1B log rows on a node with 8 vCPU and local NVMe | AWS i8g.2xlarge, 64 GiB | https://github.com/openobserve/openobserve-clickhouse-benchmark |
| VictoriaMetrics ingest benchmark (`Vendor`) | ClickStack end to end on one 8 vCPU node | GCP n2d-standard-8: 8 vCPU, 32 GB, pd-balanced | https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest |
| ClickBench hardware results | ClickHouse on an 8-core Apple laptop, 100M rows | MacBook Air M1, 16 GB, and MacBook Air M2, 24 GB | https://github.com/ClickHouse/ClickBench/tree/main/hardware/results |

---

## A. Ingest throughput

### A1. Bulk INSERT into MergeTree

| Value | Per core | Hardware | Dataset and schema | Version / date | URL |
|---|---|---|---|---|---|
| 1B rows in 2.6 core-hours, merges included | Derived: 107k rows/s and 30 MB/s per vCPU (285 GB raw) | 16 vCPU Graviton4, 64 GiB, S3 disk | OTel logs with `Map` attributes, text index on `Body`, loaded from Parquet | 26.10, 2026-12-07 (`Vendor`) | https://www.datadoghq.com/blog/log-search-engine-benchmark/ |
| 50B rows in under 4 hours | Derived: at least 3.47M rows/s, or 108k rows/s per vCPU | m6i.8xlarge: 32 vCPU, 128 GiB, gp3 at 1,000 MB/s | Same OTel logs, 690 bytes per row uncompressed in ClickHouse, text index on `Body` | 26.3, 2026-05-22 (`CH`) | https://clickhouse.com/blog/elasticsearch-log-analytics-clickhouse |
| 100M rows in 48.9 s | Derived: 2.05M rows/s, 64k per vCPU, 128k per physical core | 32 vCPU, 128 GB, pd-ssd | Same OTel logs, text index with phrase positions. Merges are stopped after the load | 26.8, 2026-09-17 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/load/otel_logs_100m.json |
| 1B rows in 400.7 s | Derived: 2.50M rows/s, 78k per vCPU, 156k per physical core | Same | Same | 26.8, 2026-09-17 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/load/otel_logs_1b.json |
| 10M rows, Native + LZ4, 1M-row batches: 40.75 CPU-s, 43.84 s wall | Derived: 245k rows/s per CPU-second | ClickHouse Cloud, 30 vCPU and 120 GiB per replica, one insert at a time | ClickBench `hits` (web analytics, not logs) | 24.10, 2025-02-26 (`CH`) | https://raw.githubusercontent.com/ClickHouse/FastFormats/main/results/http_native_1000000_unsorted_lz4.json |
| Same with 10k-row batches: 45.65 CPU-s, 131.85 s wall | Derived: 219k rows/s per CPU-second | Same | Same | 24.10, 2025-02 (`CH`) | https://raw.githubusercontent.com/ClickHouse/FastFormats/main/results/http_native_10000_unsorted_lz4.json |
| Same rows as JSONEachRow, 1M-row batches: 148.61 CPU-s | Derived: 67k rows/s per CPU-second, 3.6x the CPU of Native | Same | Same | 24.10, 2025-02-26 (`CH`) | https://raw.githubusercontent.com/ClickHouse/FastFormats/main/results/http_jsoneachrow_1000000_unsorted_lz4.json |
| About 4M rows/s | Derived: about 68k rows/s per core | One Cloud server, 59 cores, 236 GB | PyPI downloads, 65.33B rows, about 14 TiB raw | 2023-10-17 (`CH`) | https://clickhouse.com/blog/supercharge-your-clickhouse-data-loads-part2 |

The Datadog post counts the 1B-row dataset as 285 GB uncompressed. ClickHouse counts the same dataset as 690 GB inside its columns. We do not know the full reason. State which size you use when you quote MB/s.

### A2. Steady pipelines, including the OpenTelemetry Collector

| Value | Per core | Hardware | Dataset and schema | Version / date | URL |
|---|---|---|---|---|---|
| ClickStack maximum: 46k lines/s (45k to 50k over 3 runs) | Derived: at 930 bytes per line, about 43 MB/s for the node | 8 vCPU, 32 GB, pd-balanced. Collector and ClickHouse share the node | Structured Kubernetes logs, 30 to 40 fields, attributes in `Map` columns | ClickStack 2.39.1, 2026-10 (`Vendor`) | https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest |
| At that maximum: collector 3.3 cores, ClickHouse 2.2 cores | Derived: 14k lines/s per collector vCPU, 21k lines/s per ClickHouse vCPU | Same | Same | 2026-10-29 (`Vendor`) | https://victoriametrics.com/blog/structured-log-ingestion-benchmark/ |
| ClickStack total CPU: 0.9 / 1.8 / 4.0 cores at 10k / 20k / 40k lines/s | Derived: 10k to 11k lines/s per vCPU for the whole stack | Same | Same | 2026-10 (`Vendor`) | https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest |
| Collector gateway: about 60k events/s on 3 cores | Derived: 20k events/s per core | 3 cores, 11 GiB | ClickHouse server logs | 2024-03-26 (`CH`) | https://clickhouse.com/blog/building-a-logging-platform-with-clickhouse-and-saving-millions-over-datadog |
| Collector: about 40k log entries/s per core | Stated rule of thumb | Not stated | Not stated | README, read 2026-12-31 | https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/clickhouseexporter/README.md |
| Production OTel collectors: over 800 cores for 2M logs/s | Derived: about 2.5k logs/s per core | Fleet of agents and gateways | ClickHouse Cloud logs | 2025-06-19 (`CH`) | https://clickhouse.com/blog/scaling-observability-beyond-100pb-wide-events-replacing-otel |
| Collector maximum: 1.1M spans/s | Stated: 137.5k spans/s per vCPU | m8i.2xlarge: 8 vCPU, 32 GiB, fed from Kafka | Synthetic spans, JSON columns. ClickHouse used the `Null` engine, so nothing was written | 2025-11-25 | https://clickhouse.com/blog/otel-to-rotel-petabyte-scaling-tracing-4x-greater-throughput |
| ClickHouse used 0.69 vCPU at 10k spans/s | Derived: 14.5k spans/s per vCPU | 4 CPU, 8 GiB | Jaeger spans | 2025-06-09 (`Vendor`) | https://victoriametrics.com/blog/dev-note-distributed-tracing-with-victorialogs/ |
| 52,129 spans/s | Derived: 13k spans/s per OCPU (physical core) | 4 OCPU Xeon 8167M, 60 GB, block storage | 10M Jaeger spans, 11 attributes each | 26, 2026 | https://github.com/jaegertracing/jaeger/blob/main/internal/storage/v2/clickhouse/BENCHMARKING.md |
| SigNoz: about 55k lines/s at 40% CPU | Derived: about 8.6k lines/s per busy vCPU, collectors included | c6a.4xlarge: 16 vCPU, 32 GB, gp2 | 500 GB of generated logs | ClickHouse 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |

### A3. Sizing rules

| Rule | Date | URL |
|---|---|---|
| 1 vCPU per 10 MB/s of sustained uncompressed ingest | Read 2026-12-31 (`CH`) | https://clickhouse.com/docs/clickstack/self-configured/managing/estimating-resources |
| Query CPU: 1 vCPU per 1 QPS and per 10 MB/s of ingest. The assumed targets are P50 of 1.5 s and P99 of 5 s | Read 2026-12-31 (`CH`) | https://clickhouse.com/docs/clickstack/self-configured/managing/estimating-resources |
| 32 cores and 128 GB handle about 20 TB (20B logs) per day. Derived: 231k rows/s, 7.2k rows/s and 7.2 MB/s per core | Read 2026-12-31 | https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/clickhouseexporter/README.md |

**What this shows.** Bulk loads reach 64k to 108k OTel rows/s per vCPU. Steady pipelines reach 14k to 21k rows/s per ClickHouse vCPU. The gap is about 5x. Batch size, index count, row width and background merges all differ between the two groups, and no source isolates each cause. The sizing rules are provisioning advice, not limits.

---

## B. On-disk compression

| Ratio | Bytes per row on disk | Dataset and schema | Codec and indexes | Version / date | URL |
|---|---|---|---|---|---|
| Derived: 13.0x against ClickHouse uncompressed size with the index, 16.3x without it. About 5.4x against the 285 GB raw size Datadog gives | Derived: 53 with index, 42 without | 1B OTel logs: 689.8 GB uncompressed, 42.2 GB compressed, 53.1 GB total | ZSTD(1), text index on `Body` | 26.3, 2026-04 (`CH`) | https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/storage/es_vs_ch/clickhouse_storage_sizes.jsonl |
| 10.9x against raw JSON | Stated: 82 MiB per million lines. Derived: 86 | Structured Kubernetes logs, 930 bytes per line | ClickStack default schema, all indexes included | 2026-10 (`Vendor`) | https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest |
| Derived: 4.6x against 285 GB raw | Derived: 62 | Same 1B OTel logs, 62.4 GB | ZSTD(1), text index with phrase positions | 26.10, 2026-12-07 (`Vendor`) | https://www.datadoghq.com/blog/log-search-engine-benchmark/ |
| Derived: 1.6x against 285 bytes per row | Derived: 177 | 100M of the same logs, 17.67 GB, merges stopped | ZSTD(1), text index with phrase positions | 26.8, 2026-09-17 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/load/otel_logs_100m.json |
| 2.14x against raw NDJSON | Derived: 1,027 | 1B synthetic Kubernetes logs, 27 columns, 2,199 bytes per row, many ID columns | No codec set in the schema, 3 bloom filters, text index | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/RESULTS.md |
| Derived: 2.4x | Derived: 544 | 382M generated logs from 500 GB raw | SigNoz schema, all keys indexed | 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |
| 14.1x against ClickHouse uncompressed size | Not stated | Kubernetes logs, 78.51 GiB to 5.57 GiB, `otel_logs` | Default exporter schema | 2023-01-11 (`CH`) | https://clickhouse.com/blog/storing-log-data-in-clickhouse-fluent-bit-vector-open-telemetry |
| 17x | Not stated | 19 PiB of internal logs | ZSTD(1), bloom filters | 2024-03-26 (`CH`) | https://clickhouse.com/blog/building-a-logging-platform-with-clickhouse-and-saving-millions-over-datadog |
| About 16x | Not stated | 431 PiB of internal logs to 27 PiB | Not stated | 2026-06-30 (`CH`) | https://clickhouse.com/blog/a-quadrillion-rows-across-the-three-cloud-scaling-loghouse |
| 7x to 11x | Not stated | Not stated | Exporter schema | Read 2026-12-31 | https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/clickhouseexporter/README.md |
| Not stated | 60 | Cloudflare HTTP error events | LZ4 | 2022-09-02 | https://blog.cloudflare.com/log-analytics-using-clickhouse/ |
| Traces: 9.72x | Not stated | OTel demo traces, 132.98 GiB to 13.68 GiB | ZSTD(1), bloom filters | 2023-03-28 (`CH`) | https://clickhouse.com/blog/storing-traces-and-spans-open-telemetry-in-clickhouse |
| Traces: 8.6x | Derived: 76 per span | 10M spans, 5.99 GiB to 722 MiB | Jaeger schema | 26, 2026 | https://github.com/jaegertracing/jaeger/blob/main/internal/storage/v2/clickhouse/BENCHMARKING.md |

### Index overhead

| Value | Context | URL |
|---|---|---|
| Text index 10.9 GB on 42.2 GB of data. Derived: 26% extra | 1B OTel logs, 26.3, merged | https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/storage/es_vs_ch/clickhouse_secondary_index_sizes.jsonl |
| Text index 634 MiB on 505 MiB of data. Every row holds a unique UUID | 20M generated logs, 26.9 | https://lucaberton.com/blog/clickhouse-full-text-search-text-index/ |
| The phrase index tripled storage on 26.8. Version 26.9 and later have much lower overhead | 1B OTel logs. This probably explains the 177 bytes per row above | https://www.datadoghq.com/blog/log-search-engine-benchmark/ |
| Token/ngram bloom filter 12.03 MiB on a 56.16 MiB column | 10.37M access logs | https://clickhouse.com/docs/guides/use-cases/observability/build-your-own/schema-design |

The 170x figure that ClickHouse publishes is for one Nginx access log, sorted for compression (https://clickhouse.com/blog/log-compression-170x). Sorted by time, the same log reaches about 50x. Do not use either as a baseline.

The default exporter schema now uses ZSTD(3), not ZSTD(1). It has 8 text indexes on servers that support them (https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/clickhouseexporter/internal/sqltemplates/logs_table.sql). We found no published size for that exact schema.

---

## C. Recent triage query

Target shape: `WHERE service = X [AND severity ...] ORDER BY timestamp DESC LIMIT 100`.

| Latency | Query | Rows | Hardware | Version / date | URL |
|---|---|---|---|---|---|
| **16 ms cold, 10 ms hot** | Q73: one service, 30-minute window, latest 100, no text filter | 100M | 32 vCPU, 128 GB, pd-ssd | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 321 ms cold, 115 ms hot | Q73 | 1B, merges stopped | Same | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_1b.json |
| 137 ms cold, 25 ms hot | Q1: service, 2 tokens, 30-minute window, latest 100 | 1B, merged | m6i.8xlarge, 32 vCPU, gp3 | 26.3, 2026-04 (`CH`) | https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/m6i.8xlarge_1b.json |
| 496 ms cold, 58 ms hot | Q1 | 50B | Same | 26.3, 2026-04 (`CH`) | https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/m6i.8xlarge_50b.json |
| 158 ms cold, 49 ms hot | Q2: service, tokens, `SeverityNumber >= 13`, latest 100 | 1B | Same | 26.3, 2026-04 (`CH`) | https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/m6i.8xlarge_1b.json |
| 40 ms cold, 26 ms hot | `SELECT *`, common token, latest 100. Table sorted by time only | 1B | i8g.2xlarge, local NVMe | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 259 ms cold, 195 ms hot | `SELECT *`, one pod name (bloom filter), latest 100. Table sorted by time only | 1B | Same | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 37 ms | Search spans by service | 10M spans | 4 OCPU, 60 GB | 26, 2026 | https://github.com/jaegertracing/jaeger/blob/main/internal/storage/v2/clickhouse/BENCHMARKING.md |
| 200 ms | First 100 logs with method GET | 382M | 16 vCPU, 32 GB, gp2 | 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |
| P90 under 300 ms, P99 under 1.5 s | All production queries at Trip.com | 40 PB+ platform | Cluster | 2024-06-12 | https://clickhouse.com/blog/how-trip.com-migrated-from-elasticsearch-and-built-a-50pb-logging-solution-with-clickhouse |

**Limits of these numbers.**

- The TextBench data is dense. 1B rows cover 29 minutes, so 100M rows cover about 3 minutes. The time filter in Q73 excludes nothing at 100M rows.
- We found no test over several days of data at 100M rows. Daily partitions and the sort key should make it similar or faster.
- Most of these queries return 4 columns. `SELECT *` with `Map` columns reads more bytes per granule.
- A rare severity makes ClickHouse read more granules before it finds 100 rows. We found no clean test of this.

---

## D. Cold full-text search

### D1. Full scan, no usable index

| Latency | Scan rate | Query | Rows | Hardware | Version / date | URL |
|---|---|---|---|---|---|---|
| **581 ms cold, 181 ms hot** | Derived: 172M rows/s cold (5.4M per vCPU), 552M rows/s hot (17M per vCPU) | Q27: substring `nnec` on lowercased `Body` | 100M OTel logs | 32 vCPU, 128 GB, pd-ssd | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 863 ms cold, 616 ms hot | Derived: 116M rows/s cold | Q26: suffix `tion`, matches many rows | 100M | Same | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 7.65 s cold, 2.93 s hot | Derived: 131M rows/s cold, 341M rows/s hot | Q27 | 1B | Same | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_1b.json |
| **1.70 s first run, 0.85 s hot** | Derived: 118M rows/s hot, 15M per core | `URL LIKE '%metrika%'` | 100M web hits | MacBook Air M1, 8 cores, 16 GB | 2021-04 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json |
| 1.48 s first run, 0.96 s hot | Derived: 104M rows/s hot | Same | 100M | MacBook Air M2, 8 cores, 24 GB | 2023-05 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m2.json |
| 0.584 s | 34.15M rows/s, 5.27 GB/s | `hasAllTokens(Body, ...)` with no index | 19.95M logs | Not stated | Read 2026-12-31 (`CH`) | https://clickhouse.com/docs/guides/use-cases/observability/build-your-own/schema-design |
| 0.62 to 0.83 s | 21.9M to 29.2M rows/s, 7.6 to 10.1 GB/s | `text LIKE '%Kubernetes%'`, index dictionary scan off | 18.25M rows read, 6.29 GB | Not stated | 26.4, 2026-07-24 (`CH`) | https://clickhouse.com/blog/clickhouse-release-26-04 |
| 284 to 898 ms | 20M rows, 1.80 GB for a similar query | `hasToken` with skip indexes off | 20M generated logs | "A laptop", cores not stated | 26.9, 2026-10-02 | https://lucaberton.com/blog/clickhouse-full-text-search-text-index/ |
| About 1 GB/s per core | Author's rule of thumb | ZSTD decompression plus literal search | None | None | 2026-12-07 (`Vendor`) | https://www.datadoghq.com/blog/log-search-engine-benchmark/ |

### D2. With an index

| Latency | Query and index | Rows | Hardware | Version / date | URL |
|---|---|---|---|---|---|
| 15 ms cold, 5 ms hot | Count one token, text index | 100M | 32 vCPU, pd-ssd | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 26 ms cold, 20 ms hot | Latest 100 with token `error`, text index | 100M | Same | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 24 ms cold, 24 ms hot | Count a rare token, text index | 1B | i8g.2xlarge, NVMe | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 1.96 s cold, 1.89 s hot | Count a common token, text index | 1B | Same | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 110 to 150 ms cold, 8 to 12 ms hot | Rare token (about 10 matches), text index | About 27M Hacker News rows | m6i.8xlarge, 32 vCPU | 2025-08-14 (`CH`) | https://clickhouse.com/blog/clickhouse-full-text-search |
| 208 to 234 ms | `LIKE '%Kubernetes%'`, answered from the text index dictionary | 18.25M | Not stated | 26.4, 2026-07-24 (`CH`) | https://clickhouse.com/blog/clickhouse-release-26-04 |
| 77 ms, against 177 ms with no index | `LIKE '%ultra%'`, `ngrambf_v1`. It still read 4.22M of 10.37M rows | 10.37M | Not stated | Read 2026-12-31 (`CH`) | https://clickhouse.com/docs/guides/use-cases/observability/build-your-own/schema-design |
| `tokenbf_v1` kept 8 of 245 granules. The text index kept 2 | Rare token | 2M | Laptop | 26.9, 2026-10-02 | https://lucaberton.com/blog/clickhouse-full-text-search-text-index/ |

**What this shows.**

- `ILIKE '%foo%'` is not always a full scan. With a `splitByNonAlpha` text index, ClickHouse can answer an alphanumeric pattern from the index dictionary. The 26.4 post describes this for `LIKE` and `ILIKE`.
- Compare our engine against both cases: the scan and the indexed query.
- ClickHouse no longer recommends `tokenbf_v1` and `ngrambf_v1` for text search (docs link above).
- The query condition cache can make a repeated query look indexed. One author saw 915 ms fall to 24 ms on the second run (lucaberton.com link above).

---

## E. Trace ID lookup

| Latency | Method | Rows | Hardware | Version / date | URL |
|---|---|---|---|---|---|
| **197 ms** | Bloom filter on `TraceId`, returns 50 spans | About 200M spans, 125 GB | Not stated | 2023-03-28 (`CH`) | https://clickhouse.com/blog/storing-traces-and-spans-open-telemetry-in-clickhouse |
| **110 ms** | Same query, with the `otel_traces_trace_id_ts` lookup table | Same | Not stated | 2023-03-28 (`CH`) | https://clickhouse.com/blog/storing-traces-and-spans-open-telemetry-in-clickhouse |
| 101 ms average | Bloom filter, sorted by service, name and time | 10M spans | 4 OCPU, 60 GB, block storage | 26, 2026 | https://github.com/jaegertracing/jaeger/blob/main/internal/storage/v2/clickhouse/BENCHMARKING.md |
| About 27 ms | Table sorted by `trace_id`. A search query then took about 880 ms | Earlier Jaeger test | Not stated | 2026-06-23 | https://www.cncf.io/blog/2026/06/23/building-jaegers-clickhouse-backend-8-6x-compression-on-10-million-spans/ |
| 305 ms cold, 87 ms hot | `count()`, bloom filter | 1B logs | i8g.2xlarge, local NVMe | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 227 ms first run, 190 ms hot | `SELECT *` latest 100, bloom filter | 1B logs | Same | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 137 ms | Logs for one trace ID | 382M logs | 16 vCPU, 32 GB, gp2 | 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |
| 56 ms first run, 49 ms hot | No index. Scan of an 8-byte `UserID` column | 100M rows | MacBook Air M1 | 2021-04 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json |

**Limits of these numbers.** We found no trace ID test on 100M+ spans that states its hardware. The last row is not a trace ID test. A hex `TraceId` is 32 bytes and compresses badly, so an unindexed scan of it reads much more than 8 bytes per row. ClickHouse reports that a text index on `TraceId` was up to 22% faster than the bloom filter in its tests (https://clickhouse.com/blog/making-clickstack-5x-faster-clickhouse-observability).

---

## F. Time-range aggregation

| Latency | Scan rate | Query | Rows | Hardware | Version / date | URL |
|---|---|---|---|---|---|---|
| **1.59 s cold and hot** | Derived: 628M rows/s, 79M per vCPU | Count per hour | 1B logs | i8g.2xlarge, NVMe | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 1.66 s cold, 1.64 s hot | Derived: 610M rows/s, 76M per vCPU | Count per namespace, top 10 | 1B logs | Same | 26.7, 2026-08 (`Vendor`) | https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js |
| 33 ms hot | Derived: 3.0B rows/s, 379M per core | `sum`, `count`, `avg`, no `GROUP BY` | 100M web hits | MacBook Air M1, 16 GB | 2021-04 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json |
| **620 ms first run, 615 ms hot** | Derived: 163M rows/s, 20M per core | `GROUP BY RegionID` with `sum`, `count`, `avg`, `uniq` | 100M | Same | 2021-04 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json |
| 697 ms first run, 553 ms hot | Derived: 181M rows/s, 23M per core | Same | 100M | MacBook Air M2, 24 GB | 2023-05 | https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m2.json |
| 2.24 s cold, 537 ms hot | Derived: 186M rows/s hot, 23M per vCPU | Same query shape, exact distinct count | 100M | c6a.2xlarge: 8 vCPU, 16 GB | 2026-12-30 | https://github.com/ClickHouse/ClickBench/blob/main/clickhouse/results/20261230/c6a.2xlarge.json |
| 79 ms cold, 67 ms hot | Not derived. The token filter selects a subset | Group by severity and scope, after a token filter | 100M OTel logs | 32 vCPU | 26.8, 2026-09 | https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json |
| 480 ms | Derived: 796M rows/s, 50M per vCPU | Average of one attribute over all rows | 382M logs | 16 vCPU, 32 GB | 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |

**Limits of these numbers.** We found no published latency for `quantile` over log or span rows. The group-by queries on web hits use `uniq` or an exact distinct count, which cost more than `count` and `avg`.

---

## G. Memory

| Value | Context | Hardware | Version / date | URL |
|---|---|---|---|---|
| **1.3 / 1.6 / 2.2 GiB peak at 10k / 20k / 40k lines/s** | Whole ClickStack: ClickHouse, collector, UI and helpers. Excludes page cache. No queries ran | 8 vCPU, 32 GB | 2026-10 (`Vendor`) | https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest |
| 1.12 GiB | ClickHouse at 10k spans/s | 4 CPU, 8 GiB | 2025-06-09 (`Vendor`) | https://victoriametrics.com/blog/dev-note-distributed-tracing-with-victorialogs/ |
| About 6 GB | Whole SigNoz VM at about 55k lines/s, with 3 collectors | 16 vCPU, 32 GB | 22.4.5 | https://signoz.io/blog/logs-performance-benchmark/ |
| 1.70 GiB RSS on an idle machine | Taken from an error message | 7 GB RAM | 25.8, 2025-11-18 | https://altinity.com/blog/a-clickhouse-25-8-detective-story-high-memory-usage-and-how-to-fix-it |
| 6 GiB peak in one background merge of `system.metric_log`. A fix reduced it to 14 MiB | Default settings, idle machine | 7 GB RAM | 25.8, 2025-11-18 | https://altinity.com/blog/a-clickhouse-25-8-detective-story-high-memory-usage-and-how-to-fix-it |
| 1.7 GB RSS, falling to about 800 MB after the mark cache was dropped | One user report, about 60 GB on disk | 16 GB guessed in the thread | 19.x, 2019 | https://github.com/ClickHouse/ClickHouse/issues/7207 |
| 7 GiB peak per server | Bulk load with 4 insert threads and 1M-row blocks | 59 cores, 236 GiB | 2023-10-17 (`CH`) | https://clickhouse.com/blog/supercharge-your-clickhouse-data-loads-part2 |
| 2.48 GiB peak | Building a text index over 20M rows | Laptop | 26.9, 2026-10-02 | https://lucaberton.com/blog/clickhouse-full-text-search-text-index/ |

### Official and vendor guidance

| Guidance | URL |
|---|---|
| 32 GB or more is recommended. Under 16 GB needs extra tuning | https://clickhouse.com/docs/guides/oss/best-practices/tips |
| Up to about 200 GB compressed, use as much RAM as data | https://clickhouse.com/docs/guides/oss/best-practices/tips |
| Memory to storage: 1:100 to 1:130 for long retention, 1:30 to 1:50 for frequent access. Never below 8 GB in total | https://clickhouse.com/docs/guides/oss/best-practices/sizing-and-hardware-recommendations |
| On a 16 GB server, a 12 GB cap for ClickHouse is an example setting | https://altinity.com/blog/deploying-single-node-clickhouse-on-small-servers |

**Limits of these numbers.** We found no published RSS for ClickHouse under log ingest with concurrent queries. Page cache is outside RSS, so compare RSS with RSS.

---

## H. Scaling method

### Step 1. Convert to cores

1. Count physical cores. Divide x86 vCPUs by 2. Count Graviton vCPUs and Apple cores as 1 each.
2. Use rows/s per core for ingest, full scans and aggregation.
3. Do not scale index lookups by cores. They depend on parts, granules and seeks.
4. Apply a range of 0.7x to 1.3x for the difference between cores. We have no direct Apple M1 Pro result.

Public results allow two checks on core scaling (geometric mean of hot ClickBench times, computed from the JSON files with 10 ms added to each time):

| Comparison | Result | Files |
|---|---|---|
| 8 vCPU against 16 vCPU, same CPU family (c6a) | The smaller machine takes 1.32x as long, not 2x | https://github.com/ClickHouse/ClickBench/tree/main/clickhouse/results/20261230 |
| MacBook Air M1 (8 cores) against im4gn.4xlarge (16 Graviton2 vCPU) | The laptop takes 1.26x as long | https://github.com/ClickHouse/ClickBench/tree/main/hardware/results |

So linear core scaling is pessimistic for short queries on small machines. Many ClickBench queries are too short to use every core. Long scans scale closer to linearly.

### Step 2. Adjust for dataset size

ClickHouse stores one primary index entry per granule of 8,192 rows. A filter on the sort key reads only matching granules. A filter on any other column reads everything that skip indexes and partitions cannot exclude.

| Query class | Growth with rows | Evidence (hot times) |
|---|---|---|
| C. Triage on the sort key | Almost flat after merges | TextBench Q1: 25 ms at 1B rows, 58 ms at 50B rows |
| C. Triage with unmerged parts | Close to linear | SearchBench Q73: 10 ms at 100M, 115 ms at 1B, merges stopped |
| D. Substring scan | Linear or slightly worse | SearchBench Q27: 181 ms at 100M, 2.93 s at 1B |
| D. Token count with a text index | Sublinear | TextBench Q4: 28 ms at 1B, 486 ms at 50B |
| E. Trace ID with a bloom filter | Linear in granules, with a small constant | Every granule's filter is checked. No scaling test found |
| F. Aggregation | Linear | Our assumption, supported by TextBench Q6: 91 ms at 1B, 747 ms at 10B |

- TextBench files: https://github.com/ClickHouse/TextBench/tree/main/clickhouse/results
- SearchBench files: https://github.com/serenedb/searchbench/tree/main/clickhouse/results

### Step 3. Check the disk

1. Estimate compressed bytes read, and divide by disk bandwidth.
2. Compare that with the CPU time from step 1. Use the larger value.
3. For 100M rows, one log body column is a few GB compressed at most. On local NVMe the CPU is usually the limit.
4. Do not use ClickBench cold times from c6a or c8g machines. Those machines use network disks. The OpenObserve results come from local NVMe.

### Caveats

- **Row width.** Rows/s changes with bytes per row. The TextBench rows are 285 bytes raw by Datadog's count. The VictoriaMetrics rows are 930 bytes of JSON. Report both rows/s and MB/s.
- **Data entropy.** Public compression ratios run from 2x to 17x on ordinary logs. Random IDs in our generator would push ClickHouse to the low end. Compare on the same corpus only.
- **Shared cores.** The 8 cores must run ingest, merges and queries together. Section A1 numbers assume a dedicated machine.
- **Efficiency cores.** The M1 Pro has 2. Treat the machine as 6.5 to 7.5 full cores. This is our judgement, with no source.
- **macOS.** All log benchmarks above ran on Linux. A macOS page-cache drop and file system can change cold times.
- **Reference host.** For 16 vCPU, 32 GB and Gen4 NVMe: on x86 that is 8 physical cores, so start from the same estimates. On Graviton it is 16, so allow up to 2x on ingest, scans and aggregation.
- **Bias.** Every log benchmark here has an author with an interest. Where possible, each estimate uses sources with opposing interests.

---

## I. Estimates for ClickHouse on 8 cores, 16 GB and NVMe

These are extrapolations, not measurements. Confidence describes the evidence, not ClickHouse.

Assumptions: a recent 26.x release, an `otel_logs` schema with `Map` attributes, merged parts, and no result cache. "Cold" means an empty page cache.

| Workload | 20M rows: best (low to high) | 100M rows: best (low to high) | Confidence | Justification |
|---|---|---|---|---|
| **A1. Bulk Native insert** | 600k rows/s (170k to 1.2M), about 170 MB/s at 285 bytes per row. Load takes about 33 s | Same rate. Load takes about 2.8 min | Medium | 107k rows/s per core ([Datadog](https://www.datadoghq.com/blog/log-search-engine-benchmark/)) x 8 gives 855k. We cut it for more indexes, ZSTD(3) and 16 GB. The low end is the 21k per core seen in a [steady pipeline](https://victoriametrics.com/blog/structured-log-ingestion-benchmark/) x 8 |
| **A2. End to end with the OTel Collector on the same machine** | 70k logs/s (35k to 150k), about 65 MB/s at 930 bytes per line. Load takes about 4.8 min | Same rate. Load takes about 24 min | Medium | [46k lines/s measured on 8 vCPU](https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest), raised because 8 real cores exceed 4 hyperthreaded cores. The high end allows for the [40k per collector core rule](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/clickhouseexporter/README.md) and smaller rows |
| **B. Compression against raw JSON, indexes included** | 9x (2x to 15x), about 80 bytes per row (50 to 550). Total 1.6 GB | Same ratio. Total 8 GB | Medium for typical logs, low for synthetic logs | [10.9x and 86 bytes](https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest), [53 bytes](https://raw.githubusercontent.com/ClickHouse/TextBench/main/clickhouse/results/storage/es_vs_ch/clickhouse_storage_sizes.jsonl). [2.14x](https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/RESULTS.md) and [2.4x](https://signoz.io/blog/logs-performance-benchmark/) on high-entropy data |
| **C. Recent triage, cold** | 25 ms (8 to 150) | 40 ms (10 to 300) | Medium | [16 ms cold at 100M](https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json) on 32 vCPU, and [40 ms cold at 1B](https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js) on 8 vCPU with NVMe. The high end covers `SELECT *` and a rare severity |
| **D1. Cold `ILIKE '%foo%'`, full scan** | 0.4 s (0.15 to 1.3) | 2.0 s (0.8 to 6) | Medium-low | [581 ms at 100M on 16 physical cores](https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json) gives 1.2 s on 8. [An M1 took 1.7 s](https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json) for `LIKE` over 100M URLs. We raised it for longer bodies |
| **D2. Cold token search with a text index** | 20 ms (5 to 100) | 40 ms (10 to 250) | Medium | [15 to 26 ms cold at 100M](https://raw.githubusercontent.com/serenedb/searchbench/main/clickhouse/results/clickhouse_otel_logs_100m.json) and [24 ms at 1B on 8 vCPU](https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js). The high end covers common tokens |
| **E. Trace ID lookup, bloom filter or lookup table** | 35 ms (8 to 150) | 80 ms (15 to 250) | Low | [110 to 197 ms at 200M spans](https://clickhouse.com/blog/storing-traces-and-spans-open-telemetry-in-clickhouse), [101 ms at 10M spans](https://github.com/jaegertracing/jaeger/blob/main/internal/storage/v2/clickhouse/BENCHMARKING.md), [227 to 305 ms cold at 1B logs](https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js) |
| **F. Group by service and time bucket, with count and avg** | 70 ms (30 to 250) | 0.35 s (0.15 to 1.0) | Medium | [0.16 s per 100M for one key on 8 vCPU](https://github.com/openobserve/openobserve-clickhouse-benchmark/blob/main/data.v2.js) (derived), and [0.62 s on an M1](https://github.com/ClickHouse/ClickBench/blob/main/hardware/results/macbook_air_m1.json) with `uniq` added |
| **F. Same query with `quantile`** | 0.15 s (0.05 to 0.5) | 0.7 s (0.25 to 2.0) | Low | About 2x the row above. The factor of 2 is our judgement. We found no direct source |
| **G. ClickHouse RSS, sustained ingest with a few queries** | 2.0 GiB (1.0 to 5) | 2.5 GiB (1.2 to 6) | Low | [2.2 GiB for the whole stack at 40k lines/s](https://github.com/VictoriaMetrics/logs-benchmark/tree/main/results/2026-10-ingest) without queries, and [1.12 GiB at 10k spans/s](https://victoriametrics.com/blog/dev-note-distributed-tracing-with-victorialogs/). We added room for queries. Bulk loads can peak higher: [7 GiB with 4 insert threads](https://clickhouse.com/blog/supercharge-your-clickhouse-data-loads-part2) |

### How to use the estimates

- Claim a win only if our number beats the good end of the ClickHouse range. That is the high end for throughput and compression, and the low end for latency and memory.
- If our number falls inside the range, the public data cannot decide the result.
- For compression, load our own corpus into ClickHouse once. It takes minutes, and it replaces the weakest assumption in this note.

### Sources we could not use

- The Uber logging post (`https://www.uber.com/en-US/blog/logging/`) returned HTTP 406.
- The Zomato and Netflix posts opened, but they describe clusters without per-core load. We did not use them.
- We did not search separately for GitLab, Uptrace or Qryn benchmarks. None appeared in the general searches.
