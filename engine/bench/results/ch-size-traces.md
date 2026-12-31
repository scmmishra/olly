## ClickHouse size estimate: otel_traces, ORDER BY (ServiceName, SpanName, toDateTime(Timestamp), Timestamp)

1,000,000 rows. Input text 769.0 bytes per row. 123,471 distinct user ids in attributes. All numbers are bytes per row.

| column | raw | 1MB blocks, zstd -1 | 1MB blocks, zstd -3 | granule blocks, zstd -1 | granule blocks, zstd -3 |
|---|---|---|---|---|---|
| Timestamp | 8.00 | 4.88 | 4.96 | 4.96 | 4.90 |
| TraceId | 33.00 | 15.54 | 15.83 | 15.58 | 15.82 |
| SpanId | 17.00 | 8.74 | 8.98 | 8.74 | 9.63 |
| ParentSpanId | 15.00 | 7.23 | 7.43 | 7.23 | 7.95 |
| TraceState | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| SpanName | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| SpanKind | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ServiceName | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ResourceAttributes | 150.32 | 3.28 | 3.03 | 3.32 | 3.07 |
| ScopeName | 21.61 | 0.00 | 0.00 | 0.01 | 0.01 |
| ScopeVersion | 6.74 | 0.00 | 0.00 | 0.00 | 0.00 |
| ScopeAttributes | 8.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| SpanAttributes | 118.77 | 17.02 | 16.90 | 17.07 | 16.93 |
| Duration | 8.00 | 3.50 | 3.73 | 3.45 | 3.60 |
| StatusCode | 1.00 | 0.04 | 0.04 | 0.04 | 0.04 |
| StatusMessage | 2.48 | 0.27 | 0.27 | 0.30 | 0.29 |
| Events | 8.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Links | 8.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| **total, data only** | 409.91 | 60.51 | 61.18 | 60.72 | 62.26 |
| **total +25%** | - | 75.64 | 76.48 | 75.90 | 77.83 |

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
