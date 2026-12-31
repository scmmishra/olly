## ClickHouse size estimate: otel_logs, current schema, ORDER BY (toStartOfFiveMinutes(Timestamp), ServiceName, Timestamp)

1,000,000 rows. Input text 848.8 bytes per row. 313,004 distinct user ids in attributes. All numbers are bytes per row.

| column | raw | 1MB blocks, zstd -1 | 1MB blocks, zstd -3 | granule blocks, zstd -1 | granule blocks, zstd -3 |
|---|---|---|---|---|---|
| Timestamp | 8.00 | 3.95 | 4.21 | 3.92 | 4.17 |
| TraceId | 11.65 | 0.78 | 0.81 | 0.92 | 0.92 |
| SpanId | 6.33 | 3.09 | 3.17 | 3.09 | 3.12 |
| TraceFlags | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| SeverityText | 1.00 | 0.13 | 0.13 | 0.13 | 0.13 |
| SeverityNumber | 1.00 | 0.13 | 0.13 | 0.13 | 0.13 |
| ServiceName | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Body | 154.02 | 32.06 | 32.30 | 32.12 | 32.35 |
| ResourceSchemaUrl | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ResourceAttributes | 153.30 | 1.55 | 1.26 | 1.58 | 1.30 |
| ScopeSchemaUrl | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ScopeName | 20.09 | 0.02 | 0.02 | 0.04 | 0.04 |
| ScopeVersion | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ScopeAttributes | 8.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| LogAttributes | 53.53 | 12.58 | 12.26 | 12.68 | 12.28 |
| EventName | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of k8s.cluster.name | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of k8s.container.name | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of k8s.deployment.name | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of k8s.namespace.name | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of k8s.node.name | 1.00 | 0.24 | 0.16 | 0.23 | 0.17 |
| copy of k8s.pod.name | 2.01 | 0.26 | 0.26 | 0.24 | 0.26 |
| copy of k8s.pod.uid | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| copy of deployment.environment.name | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| **total, data only** | 431.92 | 54.80 | 54.71 | 55.11 | 54.89 |
| **total +25%** | - | 68.50 | 68.39 | 68.88 | 68.61 |

Simplifications:

- One part holds the whole sample. Real tables have several parts until merges finish.
- Primary key marks, checksums and column files' own metadata are not counted.
- Skip indexes and text indexes are not counted. "+25%" adds the text index overhead measured in docs/notes/clickhouse-baseline.md.
- All Map values are strings, as in the exporter. Floats are printed as Python prints them.
- A LowCardinality column is one dictionary per part, and ids of 1 byte (up to 256 values) or 2 bytes. The per-granule headers are left out.
- A String is a varint length and the bytes in one stream. Newer ClickHouse versions can store lengths apart.
- Map and Array lengths are 8-byte numbers, one per row.
- Every block has a 16-byte header. ClickHouse uses 25 bytes.
- Every column uses zstd at the same level. The real tables use LZ4 for the columns without a codec, which are nearly constant here.
- Duration uses zstd alone, without the T64 codec.
- Sparse serialization of mostly empty columns is not modelled. Those columns compress to almost nothing anyway.
- The zstd command line tool stands in for the zstd inside ClickHouse, which can be another version.
