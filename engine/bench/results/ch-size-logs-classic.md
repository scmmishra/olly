## ClickHouse size estimate: otel_logs, classic schema, ORDER BY (ServiceName, TimestampTime, Timestamp)

1,000,000 rows. Input text 848.8 bytes per row. 313,004 distinct user ids in attributes. All numbers are bytes per row.

| column | raw | 1MB blocks, zstd -1 | 1MB blocks, zstd -3 | granule blocks, zstd -1 | granule blocks, zstd -3 |
|---|---|---|---|---|---|
| Timestamp | 8.00 | 3.95 | 4.19 | 3.91 | 4.16 |
| TraceId | 11.65 | 1.09 | 1.13 | 1.11 | 1.10 |
| SpanId | 6.33 | 3.09 | 3.17 | 3.09 | 3.12 |
| TraceFlags | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| SeverityText | 1.00 | 0.12 | 0.12 | 0.12 | 0.12 |
| SeverityNumber | 1.00 | 0.12 | 0.12 | 0.12 | 0.12 |
| ServiceName | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Body | 154.02 | 30.74 | 31.08 | 30.79 | 31.09 |
| ResourceSchemaUrl | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ResourceAttributes | 153.30 | 1.01 | 0.76 | 1.06 | 0.80 |
| ScopeSchemaUrl | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ScopeName | 20.09 | 0.00 | 0.00 | 0.01 | 0.01 |
| ScopeVersion | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ScopeAttributes | 8.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| LogAttributes | 53.53 | 12.04 | 11.71 | 12.18 | 11.85 |
| TimestampTime | 4.00 | 0.20 | 0.21 | 0.20 | 0.20 |
| **total, data only** | 425.91 | 52.36 | 52.49 | 52.59 | 52.58 |
| **total +25%** | - | 65.45 | 65.61 | 65.74 | 65.73 |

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
