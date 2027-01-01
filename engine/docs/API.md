# Olly Engine API, version v1

This document describes how to run Olly Engine and how to call it. You do not need the engine's source code or its storage format.

Olly Engine stores logs and spans on one machine. It answers queries over HTTP and through a Blood library.

Query meaning is defined in [SEMANTICS.md](SEMANTICS.md). This document summarises it and links to it.

1. [Version and stability](#1-version-and-stability)
2. [Running the binary](#2-running-the-binary)
3. [HTTP API](#3-http-api)
4. [Query language](#4-query-language)
5. [Data model](#5-data-model)
6. [Guarantees](#6-guarantees)
7. [Blood library API](#7-blood-library-api)
8. [Phase 2 fit](#8-phase-2-fit)
9. [Known gaps](#9-known-gaps)

## 1. Version and stability

This contract is `v1`. The binary reports version `0.1.0`.

The `v1` in the paths `/v1/logs`, `/v1/traces` and `/v1/ndjson` is part of those paths. The other routes carry no version. No response carries the contract version.

A client may rely on:

- the flags and exit codes in section 2
- the routes, status codes, headers and body formats in section 3
- the query JSON and result JSON in section 4
- the field mapping in section 5
- the guarantees in section 6
- the `olly.engine.Engine` service, its types, and the library calls named in section 7

These parts may change without a new contract version:

- the files inside the data directory, including their names and formats
- the namespaces `olly.store`, `olly.wal`, `olly.seg`, `olly.query` and `olly.oracle`, except `olly.store.Store.Live` as used in section 7
- the text of `message` fields
- the order of keys in JSON objects
- new keys in results, new metrics, and new fields in `/stats`

A client must ignore result keys, metrics and stats fields that it does not know.

## 2. Running the binary

```sh
olly --data-dir ./olly-data
```

### Flags

| Flag | Type | Default | Meaning |
|---|---|---|---|
| `--data-dir` | path | required | Directory that holds all persistent state. The server creates it if it is missing. |
| `--listen` | `ADDR:PORT` | `127.0.0.1:4318` | IPv4 address, or `localhost`, and port. Port 0 asks the system for a free port. |
| `--max-memory-bytes` | integer | `1073741824` | Ceiling for row data held in memory. It must be greater than 0. It does not limit the whole process. See section 6. |
| `--max-disk-bytes` | integer | `0` | Ceiling for bytes on disk. 0 means no ceiling. |
| `--disk-full` | `evict` or `reject` | `evict` | What happens at the disk ceiling. `evict` deletes the oldest data. `reject` refuses writes. |
| `--retention` | seconds | `0` | Age at which rows expire. 0 keeps rows forever. |
| `--lookback` | seconds | `86400` | Largest accepted distance between a timestamp and now, in the past and in the future. |
| `--sync` | `stable` or `ordered` | `stable` | How the write-ahead log (WAL) is synced. See section 6. |
| `--shutdown-timeout` | seconds | `10` | Time that open requests get to finish on shutdown. |
| `--workers` | integer | `0` | Worker threads for ingest, queries and trace lookups. 0 means two per CPU. |
| `--max-queries` | integer | `0` | Queries that may run at once. 0 means half the workers, and at least 1. |
| `-h`, `--help` | | | Prints the flags and exits. |
| `-V`, `--version` | | | Prints the version and exits. |

When the server is ready it writes one line to standard error, for example `olly listening on 127.0.0.1:4318`.

### Exit codes

| Code | When |
|---|---|
| 0 | The server stopped after SIGTERM or SIGINT. Also after `--help` and `--version`. |
| 1 | A storage or network error stopped the server, or prevented its start. Another process using the data directory also gives 1. |
| 2 | A flag is missing or has a bad value. `--workers` above the limit of the machine also gives 2. |

### Signals

SIGTERM and SIGINT start a shutdown:

1. The server stops accepting connections and refuses new ingest with 503.
2. It closes tail streams.
3. It lets open requests finish until `--shutdown-timeout` has passed.
4. It cancels queries that are still running.
5. It waits for the memtable flushes that are running.
6. It exits.

Shutdown does not move rows from the WAL to segments. Those rows are already durable. The next start reads them back.

After SIGKILL or a power loss, start the server again. Recovery needs no manual step.

### Data directory

One directory holds all state. Stop the server before you copy or delete it. A copy is a full clone. Deleting it removes all data.

The server locks the directory. If a second process uses the same directory, that process exits with code 1. The operating system releases the lock when a process dies.

## 3. HTTP API

The examples use `http://127.0.0.1:4318`. The server speaks plain HTTP. It has no TLS, no authentication and no CORS headers.

| Method and path | Purpose |
|---|---|
| `POST /v1/logs` | Store OTLP logs |
| `POST /v1/traces` | Store OTLP spans |
| `POST /v1/ndjson` | Store logs, one JSON object per line |
| `POST /query` | Query rows or groups |
| `POST /query/{id}/cancel` | Cancel a running query |
| `GET /trace/{trace_id}` | Spans and logs of one trace |
| `POST /tail` | Stream new rows |
| `GET /healthz` | Process health |
| `GET /readyz` | Write readiness |
| `GET /metrics` | Metrics in Prometheus text format |
| `GET /stats` | Engine statistics as JSON |

### Limits and errors for all routes

| Limit | Value | Result when passed |
|---|---|---|
| Ingest body as sent | 67,108,864 bytes | 413 |
| Ingest body after decompression | 268,435,456 bytes | 413 |
| `/query` and `/tail` body | 1,048,576 bytes | 413 |
| Query or trace answer | 268,435,456 bytes | 422 `memory_exceeded` |
| Request line and headers | 8 KiB | 414 when the URL is too long, otherwise 431 |
| Header lines | 100 | 431 |
| Open connections | 1024 | The server closes the new connection |
| Requests on the workers, running and waiting | 4 per worker | 503 with `Retry-After: 1` |
| Time for a whole request to arrive | 60 seconds | 408 (from the `http` package source, not tested) |

An unknown path gives 404. A wrong method gives 405 with an `Allow` header.

The HTTP layer writes the answers for 404, 405, 414, 431, an oversized body as sent, and a full worker queue. Those answers are not in the JSON error format below. Check the status code before you parse a body.

JSON errors from `/query`, `/trace`, `/tail`, cancel and `/v1/ndjson` have this form:

```json
{"error": {"code": "bad_query", "message": "unknown key \"x\""}}
```

### POST /v1/logs and POST /v1/traces

These routes accept OTLP/HTTP. The body is an `ExportLogsServiceRequest` or an `ExportTraceServiceRequest`.

| Request header | Values |
|---|---|
| `Content-Type` | `application/x-protobuf` or `application/json`. Required. Parameters such as `charset` are ignored. |
| `Content-Encoding` | `gzip`, `x-gzip`, `zstd` or `identity`. Optional. |

The answer uses the format of the request.

| Status | When |
|---|---|
| 200 | The server decoded the body and stored every accepted record. Some or all records may be rejected. |
| 400 | The body is not valid protobuf, JSON, gzip or zstd. Nothing is stored. |
| 413 | The body is too large, before or after decompression, or the decoded rows alone pass `--max-memory-bytes` (see Backpressure in section 6). |
| 415 | `Content-Type` or `Content-Encoding` is not supported. |
| 429 | The memory ceiling is reached. The answer carries `Retry-After: 1`. |
| 503 | A storage error occurred, the server is shutting down, or the worker queue is full. |
| 507 | The disk ceiling is reached in `reject` mode, or the filesystem is full. |

If the status is 429, 503 or 507, the server did not store the batch. The client may send it again. Section 6 names one exception.

**Full success.** The protobuf body is empty. The JSON body is `{}`.

**Partial success.** If the server rejects at least one record, it still answers 200. The message is the reason for the first rejection.

```json
{"partialSuccess": {"rejectedLogRecords": "1", "errorMessage": "timestamp is outside the accepted window"}}
```

Traces use `rejectedSpans`. The count is a string, as OTLP/JSON requires. In protobuf the same data is in the `partial_success` field. A batch whose records are all rejected is also a 200.

**Errors.** The body is a `google.rpc.Status`, in protobuf or JSON:

```json
{"code": 3, "message": "invalid JSON at byte 1: expected str"}
```

| HTTP status | `code` |
|---|---|
| 400, 413 after decompression or for too many rows, 415 | 3 (invalid argument) |
| 429, 507 | 8 (resource exhausted) |
| 503 | 14 (unavailable) |

If the `Content-Type` is not supported, the error is JSON.

```sh
curl -s http://127.0.0.1:4318/v1/logs \
  -H 'Content-Type: application/json' \
  -d '{"resourceLogs":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"api"}}]},"scopeLogs":[{"logRecords":[{"timeUnixNano":"'$(date +%s)000000000'","severityNumber":9,"severityText":"INFO","body":{"stringValue":"hello"},"traceId":"5b8efff798038103d269b633813fc60c","spanId":"eee19b7ec3c1b174"}]}]}]}'
```

```sh
curl -s http://127.0.0.1:4318/v1/traces \
  -H 'Content-Type: application/json' \
  -d '{"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"api"}}]},"scopeSpans":[{"spans":[{"traceId":"5b8efff798038103d269b633813fc60c","spanId":"eee19b7ec3c1b174","name":"GET /","kind":2,"startTimeUnixNano":"'$(date +%s)000000000'","endTimeUnixNano":"'$(date +%s)500000000'","status":{"code":1}}]}]}]}'
```

Both commands print `{}`.

### POST /v1/ndjson

The body holds one JSON object per line. Each line becomes one log row. Empty lines are ignored.

The server does not check `Content-Type`. `Content-Encoding` works as for OTLP.

| Key | Fills | Accepted value |
|---|---|---|
| `ts`, `timestamp`, `time`, `@timestamp` | `ts` | RFC 3339 string or number |
| `body`, `message`, `msg` | `body` | String. Any other type is stored as its JSON text. |
| `severity`, `level`, `severity_text` | `severity_text` | String |
| `severity_number` | `severity_number` | Integer from 0 to 255 |
| `service`, `service.name` | `service` | String |
| `trace_id` | `trace_id` | String of 32 hex digits |
| `span_id` | `span_id` | String of 16 hex digits |

Rules for keys:

- Every other key becomes an attribute.
- If two keys name the same slot, the first one fills it. The later one becomes an attribute.
- If a value has a type its slot cannot hold, the key becomes an attribute.
- A nested object is flattened with dots. `{"http":{"status":500}}` gives the attribute `http.status`. `{"service":{"name":"api"}}` fills `service`.
- An array is stored as a string that holds its JSON text.
- `null` values are skipped.
- A `trace_id` or `span_id` string that is not a valid id is dropped.

Rules for time:

- If a line has no timestamp, the row gets the time at which the server decoded the body.
- A number may have a fraction.
- The server guesses the unit of a number from its size:

| Number | Unit |
|---|---|
| below 100,000,000,000 | seconds |
| from 100,000,000,000 | milliseconds |
| from 100,000,000,000,000 | microseconds |
| from 100,000,000,000,000,000 | nanoseconds |

If a line has no `severity_number`, the server derives it from the severity text, ignoring case:

| Text | `severity_number` |
|---|---|
| `trace` | 1 |
| `debug` | 5 |
| `info` | 9 |
| `warn`, `warning` | 13 |
| `error` | 17 |
| `fatal`, `critical` | 21 |
| anything else | 0 |

The answer for status 200:

```json
{"accepted": 2, "rejected": 1, "error": "malformed line at column 0: expected an object"}
```

`error` is the reason for the first rejected line, or an empty string. A bad line does not affect the other lines. A body with only bad lines is still a 200.

The other status codes are those of the OTLP routes. A wrong `Content-Type` never gives 415 here. Error codes in the body:

| Status | `code` |
|---|---|
| 400 | `bad_payload` |
| 413 after decompression or for too many rows | `too_large` |
| 415 | `unsupported_encoding` |
| 429 | `busy` |
| 503 | `io` or `closed` |
| 507 | `disk_full` |

```sh
printf '%s\n' \
  '{"message":"payment failed for user_42","level":"error","service":"api","http":{"status":500}}' \
  '{"message":"request done","level":"info","service":"web","latency_ms":12.5}' |
  curl -s http://127.0.0.1:4318/v1/ndjson --data-binary @-
```

Use `--data-binary`. With `-d`, `curl` removes line breaks from files and standard input.

### POST /query

The body is a query. Section 4 describes it. The server does not check `Content-Type`.

If `aggs` is missing or empty, the answer holds rows:

```json
{"rows": [{"ts": 1798682195919533000, "seq": 0, "service": "api", "severity_number": 17,
           "severity_text": "error", "body": "payment failed for user_42",
           "attributes": {"http.status": 500}}],
 "next_cursor": "1798682195919533000:0"}
```

If `aggs` has an entry, the answer holds groups:

```json
{"groups": [{"key": ["api", 1798682160000000000], "values": [1, 12.5]}]}
```

`key` follows the order of `group_by`. `values` follows the order of `aggs`.

| Status | `code` | When |
|---|---|---|
| 200 | | The query finished. |
| 400 | `bad_query` | The query is not valid. |
| 408 | `timeout` | The query passed its deadline. |
| 413 | none | The body is larger than 1 MiB. |
| 422 | `memory_exceeded` | The query passed its memory budget or 1,000,000 groups, or the answer is too large. |
| 499 | `cancelled` | The query was cancelled. |
| 500 | `integrity` | Stored data that the query read is damaged. |
| 500 | `io` | A file could not be read. |
| 503 | `busy` | `--max-queries` queries are running. The answer carries `Retry-After: 1`. |
| 503 | none | The worker queue is full. The answer carries `Retry-After: 1`. |

An error answer never holds partial results.

```sh
curl -s http://127.0.0.1:4318/query \
  -d '{"signal":"logs","filter":{"eq":["service","api"]},"limit":10}'
```

### POST /query/{id}/cancel

This route asks the running query with this id to stop. The client chooses the id with the `id` key of the query.

| Status | When |
|---|---|
| 202 | The server passed the request on. It gives no sign whether a query had this id. |
| 400 | The id is not an integer from 1 to 18446744073709551615. |

The cancelled query answers 499 to its own client. The engine checks for a cancel between units of work, not inside one.

If two running queries share an id, both stop. If the query has not started yet, the cancel has no effect.

Closing the connection does not cancel a query.

```sh
curl -s -i -X POST http://127.0.0.1:4318/query/7/cancel
```

### GET /trace/{trace_id}

This route returns the spans and the logs of one trace. `trace_id` is 32 hex digits.

| Query parameter | Default | Meaning |
|---|---|---|
| `start` | 0 | First timestamp, in unix nanoseconds |
| `end` | no limit | Timestamp after the last one, in unix nanoseconds |

```json
{"spans": [{"ts": 1798682195898842000, "seq": 3, "service": "api", "name": "GET /", "kind": 2,
            "status_code": 1, "duration": 1500000,
            "trace_id": "5b8efff798038103d269b633813fc60c", "span_id": "eee19b7ec3c1b174",
            "attributes": {"http.status_code": 200}}],
 "logs": []}
```

Rows have the form of `/query` rows, oldest first. Each list holds at most 10,000 rows. If a list has 10,000 rows, the answer also holds `"spans_truncated": true` or `"logs_truncated": true`. More rows may exist then. Use `/query` with a cursor to read them.

An unknown trace id gives 200 with two empty lists. A bad id, `start` or `end` gives 400 `bad_query`. The other errors are those of `/query`. A lookup uses one query slot. Each of its two queries has a deadline of 60 seconds.

```sh
curl -s http://127.0.0.1:4318/trace/5b8efff798038103d269b633813fc60c
```

### POST /tail

This route streams rows that arrive after the stream opens. The body is a query. Only `signal` and `filter` are used. The server still checks the other keys.

The answer is a Server-Sent Events stream with status 200 and `Content-Type: text/event-stream`.

| Event | Fields |
|---|---|
| Row | `id` is the `seq` of the row. `data` is one row object, in the form of `/query` rows. There is no `event` field. |
| Dropped rows | `event: dropped`. `data` is `{"dropped":N}`, where N counts rows dropped since the last notice. |
| Heartbeat | A comment line, sent every 5 seconds to an idle stream. |

```
id: 0
data: {"ts":1798682195919533000,"seq":0,"service":"api","severity_number":17,"severity_text":"error","body":"payment failed for user_42","attributes":{"http.status":500}}

event: dropped
data: {"dropped":195904}
```

| Status | When |
|---|---|
| 200 | The stream is open. |
| 400 | The query is not valid. |
| 413 | The body is larger than 1 MiB. |
| 503 | The server is shutting down. |

Rows arrive in the order in which the engine stored them, not in `ts` order. The server moves waiting rows to clients about every 25 ms.

The server drops rows for a stream in these cases:

- 65,536 matching rows wait for the stream, or the waiting rows take 32 MiB of memory. The newest rows are dropped.
- The JSON of one row is larger than 4 MiB.
- The HTTP layer cannot queue more events for the client.

One batch can pass these limits. The client then loses rows even if it reads quickly.

If more than 8 MiB of events wait for a client, the server closes the stream. A slow client does not block ingest.

There is no resume. The server ignores `Last-Event-ID`. After a reconnect, use `/query` to read the rows between the two streams.

```sh
curl -sN http://127.0.0.1:4318/tail \
  -d '{"signal":"logs","filter":{"eq":["service","api"]}}'
```

### GET /healthz

The answer is 200 with the text `ok` while the process runs. It does not read the disk.

```sh
curl -s http://127.0.0.1:4318/healthz
```

### GET /readyz

| Status | Text | When |
|---|---|---|
| 200 | `ready` | Writes work, as far as the engine knows. |
| 503 | `read only` | A write failed, or the disk ceiling refused it, and the cause is not gone yet. |
| 503 | `shutting down` | The server is stopping. |

The `read only` state ends when a write succeeds. It also ends without a write:

- After a failed write, the engine writes and removes a small test file about every 200 ms. The state ends when that works.
- After a refusal at the disk ceiling, the state ends when there is room below the ceiling again.

```sh
curl -s http://127.0.0.1:4318/readyz
```

### GET /metrics

The answer is Prometheus text, version 0.0.4. Counters start at 0 when the process starts.

```sh
curl -s http://127.0.0.1:4318/metrics
```

Engine counters:

| Metric | Meaning |
|---|---|
| `olly_ingest_batches_total` | Batches stored |
| `olly_ingest_rows_logs_total` | Log rows stored |
| `olly_ingest_rows_traces_total` | Spans stored |
| `olly_ingest_bytes_total` | Bytes of stored batches as the WAL holds them |
| `olly_rejected_busy_total` | Batches the engine refused at the memory ceiling |
| `olly_rejected_disk_full_total` | Batches refused at the disk ceiling or on a full filesystem |
| `olly_ingest_io_errors_total` | Batches that failed with another storage error |
| `olly_wal_syncs_total` | Commits synced to the WAL. One commit can hold many batches. |
| `olly_flushes_total` | Memtables written to segments |
| `olly_flush_errors_total` | Flushes that failed |
| `olly_integrity_errors_total` | Damaged files or file parts found at startup, and queries that failed because of damage |
| `olly_deleted_segments_total` | Segments deleted by retention or the disk ceiling |
| `olly_compacted_segments_total` | Small segments that were merged into larger ones |
| `olly_queries_total` | Queries started. A trace lookup counts as two. |
| `olly_query_errors_total` | Queries that failed in the engine |
| `olly_tail_dropped_total` | Rows dropped because a tail queue was full |

Engine gauges:

| Metric | Meaning |
|---|---|
| `olly_memtable_rows` | Rows held in memory |
| `olly_memtable_bytes` | Bytes of rows held in memory |
| `olly_frozen_generations` | Memtables waiting for a flush |
| `olly_compaction_waiting` | 1 while small segments wait to be merged, or are being merged |
| `olly_segments` | Live segments |
| `olly_segment_rows` | Rows in live segments |
| `olly_wal_bytes` | Bytes of WAL files |
| `olly_segment_bytes` | Bytes of segment files |
| `olly_active_queries` | Queries running now |
| `olly_tail_subscribers` | Open tail subscriptions in the engine |
| `olly_min_ts` | Oldest `ts` held, over both signals. 0 when empty. |
| `olly_max_ts` | Newest `ts` held, over both signals. 0 when empty. |
| `olly_read_only` | 1 while `/readyz` answers `read only`, otherwise 0 |

HTTP server metrics:

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `olly_http_ingest_requests_total` | counter | `signal`, `format` | Ingest requests |
| `olly_http_ingest_bytes_total` | counter | `signal`, `format` | Body bytes as sent. A request refused before its body was read adds 0. |
| `olly_http_ingest_errors_total` | counter | `signal`, `format` | Ingest requests with a status other than 200 |
| `olly_http_ingest_rejected_rows_total` | counter | `signal`, `format` | Records rejected by the decoder |
| `olly_http_ingest_refused_total` | counter | `status` | Ingest requests answered with `429`, `503` or `507` |
| `olly_http_queries_refused_total` | counter | | Queries refused because of `--max-queries` |
| `olly_http_queue_refused_total` | counter | | Requests of any route that got 503 because the worker queue was full |
| `olly_http_query_errors_total` | counter | `kind` | Queries that failed |
| `olly_http_query_seconds` | histogram | `kind` | Query time in seconds, from 0.001 to 30 |
| `olly_http_tail_streams` | gauge | | Open tail streams |
| `olly_http_tail_events_total` | counter | | Rows sent to tail streams |
| `olly_http_tail_dropped_rows_total` | counter | | Rows dropped for tail streams, for any reason |
| `olly_http_tick_failures_total` | counter | | Rounds of background work that failed |
| `process_resident_memory_bytes` | gauge | | Memory of the process, read about once per second |

`signal` is `logs` or `traces`. `format` is `protobuf`, `json` or `ndjson`. `kind` is `rows`, `groups` or `trace`.

Requests that the HTTP layer answers are not in these metrics. These are 404, 405, 414, 431 and an oversized body as sent. A full worker queue is counted only in `olly_http_queue_refused_total`.

### GET /stats

The answer holds the engine counters and gauges as one JSON object. The names are the metric names without `olly_` and `_total`. `rss_bytes` is `process_resident_memory_bytes`. `read_only` is a boolean.

```json
{"ingest_batches": 3, "ingest_rows_logs": 3, "ingest_rows_traces": 1, "ingest_bytes": 306,
 "rejected_busy": 0, "rejected_disk_full": 0, "ingest_io_errors": 0, "wal_syncs": 3,
 "flushes": 0, "flush_errors": 0, "integrity_errors": 0, "deleted_segments": 0, "compacted_segments": 0,
 "queries": 4, "query_errors": 0, "tail_dropped": 0, "memtable_rows": 4, "memtable_bytes": 306,
 "frozen_generations": 0, "compaction_waiting": 0, "segments": 0, "segment_rows": 0, "wal_bytes": 568, "segment_bytes": 0,
 "active_queries": 0, "tail_subscribers": 1, "rss_bytes": 14680064, "min_ts": 1798682195898842000,
 "max_ts": 1798682195919533000, "read_only": false}
```

```sh
curl -s http://127.0.0.1:4318/stats
```

## 4. Query language

A query is one JSON object. Only `signal` is required. An unknown key or a repeated key gives `bad_query`.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `signal` | string | required | `logs` or `traces` |
| `start` | integer | 0 | First timestamp, in unix nanoseconds |
| `end` | integer | no limit | Timestamp after the last one, in unix nanoseconds |
| `filter` | object | all rows | See below |
| `order` | string | `desc` | `desc` returns the newest rows first. `asc` returns the oldest first. |
| `limit` | integer | 100 | Most rows to return. There is no upper limit apart from the memory budget and the answer size. |
| `cursor` | string | none | `next_cursor` of the previous page |
| `group_by` | array | empty | Group keys. Ignored when `aggs` is empty. |
| `aggs` | array | empty | Aggregates. If it has an entry, the answer holds groups. |
| `timeout_ms` | integer | 60000 | Deadline. 0 means the default. The server cuts larger values to 86,400,000. |
| `max_memory_bytes` | integer | see below | Memory budget. 0 means the default. |
| `id` | integer | none | Id for `/query/{id}/cancel`. |

Choose an `id` below 9223372036854775808. The server gives ids from that number upwards to queries without one. Use a different id for each running query.

The default memory budget is 268,435,456 bytes, or a quarter of `--max-memory-bytes` if that is smaller. A query may ask for more than the default. The budget covers results and aggregation state. It does not cover the buffers that hold decoded data.

### Fields

| Name | Logs | Traces |
|---|---|---|
| `ts` | Timestamp, ns | Start time, ns |
| `duration` | 0 | Duration, ns |
| `trace_id`, `span_id` | Ids | Ids |
| `parent_span_id` | Always missing | Parent id |
| `service` | Service name | Service name |
| `name` | Severity text | Span name |
| `body` | Log body | Status message |
| `num1` | Severity number | Kind |
| `num2` | 0 | Status code |

| Alias | Signal | Same as |
|---|---|---|
| `resource.service.name` | both | `service` |
| `severity_number` | logs | `num1` |
| `severity_text` | logs | `name` |
| `kind` | traces | `num1` |
| `status_code` | traces | `num2` |
| `span_name` | traces | `name` |
| `status_message` | traces | `body` |

Any other name is an attribute key, used exactly as written. Resource attributes start with `resource.`. Scope attributes start with `scope.`.

If an attribute has the same key as a field or alias, the plain name means the field. Write `attr:` in front of the key to name the attribute, for example `"attr:name"`. This works wherever a field name is allowed.

### Filters

A filter is an object with exactly one operator. Combine filters with `and` and `or`.

| Operator | Form | True when |
|---|---|---|
| `eq`, `ne` | `{"eq": ["service", "api"]}` | The value is equal, or not equal |
| `lt`, `lte`, `gt`, `gte` | `{"gte": ["http.status_code", 500]}` | The value compares as asked |
| `in` | `{"in": ["severity_text", ["ERROR", "FATAL"]]}` | The value equals one of the list |
| `exists` | `{"exists": "trace_id"}` | The field is not missing |
| `contains`, `icontains` | `{"contains": ["body", "timeout"]}` | The string holds the text |
| `prefix`, `iprefix` | `{"prefix": ["body", "GET "]}` | The string starts with the text |
| `token` | `{"token": ["body", "error"]}` | One whole token equals the text, ignoring ASCII case |
| `regex` | `{"regex": ["body", "user_[0-9]+"]}` | The pattern matches somewhere in the string |
| `and`, `or` | `{"and": [F, F]}` | All, or at least one, of the filters are true |
| `not` | `{"not": F}` | The filter is false |

For NOT EXISTS, write `{"not": {"exists": "key"}}`. An empty `and` is true. An empty `or` is false.

Rules that clients need most:

- **Missing values.** Every comparison and search on a missing field is false. This includes `ne`. `{"not": {"eq": ["env", "dev"]}}` also returns rows without `env`. `{"ne": ["env", "dev"]}` does not.
- **Empty strings.** `service`, `name`, `body` and the ids are missing when they are empty.
- **Mixed types.** Integers and floats compare as numbers. A comparison between a number, a string and a boolean is false, except `ne`, which is true.
- **Booleans** support only `eq`, `ne` and `in`. Other comparisons are false.
- **Strings** compare by bytes.
- **Case.** `icontains`, `iprefix` and `token` ignore the case of the ASCII letters A to Z only.
- **Tokens.** A token is a longest run of ASCII letters, ASCII digits, `_` and non-ASCII bytes. If the text of `token` holds any other character, the result is false.
- **Searches** (`contains`, `prefix`, `token`, `regex` and the `i` forms) match string values only.
- **Ids** support `eq`, `ne`, `in` and `exists`. The value is hex: 32 digits for `trace_id`, 16 for the others. Anything else is `bad_query`.
- **Numbers in JSON.** A number without `.`, `e` or `E` that fits 64 bits is an integer. Any other number is a float.

[SEMANTICS.md](SEMANTICS.md) has the full rules.

### Row results

Each row holds `ts`, `seq` and `attributes`. A string or id field that is empty is left out.

| Signal | Other keys |
|---|---|
| logs | `service`, `severity_number`, `severity_text`, `body`, `trace_id`, `span_id` |
| traces | `service`, `name`, `kind`, `status_code`, `status_message`, `duration`, `trace_id`, `span_id`, `parent_span_id` |

`attributes` is sorted by key. NaN and infinities are written as `null`.

`ts`, `seq`, `duration` and integer attributes are JSON integers of up to 64 bits. JavaScript's `JSON.parse` rounds integers above 2^53. Current timestamps are above that. Use a parser that keeps 64-bit integers.

### Cursors and paging

Rows are ordered by `ts`, then by `seq`. The pair is unique, so the order is always the same.

`next_cursor` is present when the page holds exactly `limit` rows. The next page may be empty. If `next_cursor` is missing, there are no more rows.

To read the next page, send the same query with `cursor` set to `next_cursor`. The cursor has the form `<ts>:<seq>`. It does not expire, and it survives a restart.

Pages are not one snapshot. A row that arrives between two pages appears if its position is after the cursor. To avoid most of this, set `end` to a fixed time in the past.

`limit: 0` returns no rows and no `next_cursor`. There is no offset.

### Aggregates and groups

| `fn` | `field` | Result |
|---|---|---|
| `count` | optional | Rows in the group, or rows where the field is not missing |
| `count_distinct` | required | Number of distinct values. The engine compares 64-bit hashes of the values. |
| `sum`, `min`, `max`, `avg` | required | Over number values only |
| `quantile` | required, with `q` from 0 to 1 | Exact up to 4096 values per group. Above that, the relative error is at most 1%. |

A group key is a field name or a time bucket such as `{"bucket": 60000000000}`. The width is in nanoseconds. A bucket is labelled with its start. Buckets start at multiples of the width since the unix epoch.

```sh
curl -s http://127.0.0.1:4318/query -d '{
  "signal": "logs",
  "group_by": ["service", {"bucket": 60000000000}],
  "aggs": [{"fn": "count"}, {"fn": "quantile", "field": "latency_ms", "q": 0.99}]
}'
```

- `limit`, `cursor` and `order` have no effect on groups.
- Groups are sorted by key. Missing values come first, then booleans, numbers and strings.
- A row without the field goes into a group whose key entry is `null`.
- Without `group_by` there is exactly one group, even when no row matches.
- With `group_by`, a group with no rows is not in the result. Empty time buckets are left out.
- Aggregates skip values that are missing, NaN or of another type. If no value is left, the result is `null`.
- All results are 64-bit floats. Integers above 2^53 lose precision.
- `min` and `max` do not work on strings.
- A query with more than 1,000,000 groups fails with `memory_exceeded`.

## 5. Data model

Logs and spans share one row shape. Each signal has its own rows.

| Row field | OTLP log record | OTLP span |
|---|---|---|
| `ts` | `time_unix_nano`, or `observed_time_unix_nano` when it is 0 | `start_time_unix_nano` |
| `seq` | Set by the engine | Set by the engine |
| `duration` | 0 | `end - start`, or 0 when negative |
| `num1` | `severity_number` | `kind` |
| `num2` | 0 | `status.code` |
| `trace_id`, `span_id` | Same names | Same names |
| `parent_span_id` | Missing | `parent_span_id` |
| `service` | Resource attribute `service.name`, if it is a string | Same |
| `name` | `severity_text` | `name` |
| `body` | `body` | `status.message` |

A log body that is not a string is stored as its JSON text. An id with the wrong length, or with only zero bytes, is stored as missing.

If a log record has neither `time_unix_nano` nor `observed_time_unix_nano`, its `ts` is 0. The server then rejects it, unless the lookback reaches back to 1970.

### Attributes

| Source | Key in Olly Engine |
|---|---|
| Resource attribute `k` | `resource.k` |
| Scope name and version | `scope.name`, `scope.version` |
| Scope attribute `k` | `scope.k` |
| Record or span attribute `k` | `k` |

| OTLP value | Stored as |
|---|---|
| string, bool, int, double | String, boolean, 64-bit integer, 64-bit float |
| array, kvlist | String that holds the JSON text |
| bytes | String that holds a base64 JSON string |
| empty | Not stored |

If a key appears twice in one row, the first value wins. The same key may have different types in different rows. Invalid UTF-8 is replaced with U+FFFD.

### Not stored

Span events, span links, `trace_state`, flags, dropped counts, schema URLs and the log `event_name` are not stored.

### Ingest limits

| Limit | Value | Result when passed |
|---|---|---|
| Timestamp distance from now | `--lookback`, in both directions | The record is rejected |
| Attribute key length | 4096 bytes, prefix included | The record is rejected |
| Attributes per row | 65,535 | The record is rejected |
| Distinct attribute keys per request | 65,535 | The record is rejected |
| Nesting of a value | 32 levels | The record is rejected |
| Decoded rows per request | 1 GiB | Further records are rejected |
| `service` and `name` | 65,535 bytes | The text is cut on a character boundary |

In an OTLP request, a resource or scope attribute can break the limit for key length, distinct keys or nesting. The whole request then fails with 400.

## 6. Guarantees

### Durability

A 200 means that the accepted records are in the WAL and that the WAL is synced.

| `--sync` | Process crash | Power loss |
|---|---|---|
| `stable` | No acknowledged record is lost | No acknowledged record is lost |
| `ordered` | No acknowledged record is lost | The newest acknowledged records may be lost |

All accepted records of a request are stored together. If the answer is 429, 503 or 507, no record of the request is visible.

There is one exception. If a WAL write fails and the engine also cannot undo it, the records may appear after a restart.

If the connection breaks before the answer arrives, the client cannot know the result. If it sends the batch again, rows may be stored twice. The engine does not remove duplicates.

### Visibility

Records are visible to queries before the server sends the 200. A query sees the rows that were stored when it started.

### Order and `seq`

Each stored row gets a `seq`. Both signals share one sequence. A `seq` is never used twice, also after a restart.

Rows of one request get consecutive numbers in request order. Numbers follow the order of commits, not of timestamps. Gaps are possible after a failed write. A restart can leave a gap of more than 16 million numbers.

### Lateness window

The server accepts a timestamp from `now - lookback` to `now + lookback`, both included. It rejects other records and counts them in the partial success. Out-of-order timestamps inside the window are accepted.

If `--retention` is shorter than `--lookback`, the server accepts rows that are already expired. No query returns them.

### Retention

If `--retention` is set, queries never return a row older than `now - retention`.

The engine deletes files about every 200 ms, one whole segment at a time. It deletes a segment when its newest row has expired. A segment usually covers at most one hour. If one flush spans more than 256 different hours, segments cover more.

If `--retention` is set, rows stay in the memtable for at most 15 minutes, or a quarter of the retention if that is shorter. Then the memtable is flushed. So the space of expired rows is freed within the hour also at a low ingest rate.

### Disk ceiling

`--max-disk-bytes` covers WAL files and segments.

- **`evict`.** The engine deletes the segments with the oldest newest row until the total is below the ceiling. It checks about every 200 ms, so the total can pass the ceiling for a short time. It cannot evict rows that are only in the WAL.
- **`reject`.** If a batch would pass the ceiling, the server answers 507. Existing rows stay queryable. The check uses the size of the rows in memory.

Files that recovery set aside as damaged are not counted. The engine never deletes them.

### Backpressure

The server answers 429 when row data in memory would pass `--max-memory-bytes`. If the request has a `Content-Length`, the server can refuse it before it reads the body.

A batch whose decoded rows alone are larger than `--max-memory-bytes` gets 413 `too_large`. A retry cannot work. Split such a batch. If `--max-memory-bytes` is smaller than the largest body, a body with a larger `Content-Length` can still get 429 before it is read.

`--max-memory-bytes` limits one thing: the bytes of the batches in the memtables with their indexes, of flushed batches that a running query still reads, and of the batches that wait for a commit. A merge of small segments counts with about 500 bytes per row, and starts only when that fits. It does not limit the memory of the process. These come on top: request bodies and their decoded form, query memory, caches, live-tail queues (up to 32 MiB per stream in the engine), and the buffers of a flush. `process_resident_memory_bytes` shows what the process really uses.

### Open files

The engine keeps at most 128 segment files open, however many segments exist. A read of a file that is not open opens it again and closes the one that was not read for the longest time. Up to 64 of the 128 can be deleted segments that a query still reads. If more deleted segments are being read, their files stay on disk until those queries end. Queries that read at the same time can each open one more file.

Two WAL files and the files of running flushes come on top. A flush writes segments on all cores, so that is one file per core and flush. Each HTTP connection takes one more descriptor. The server accepts up to 1024 connections and does not raise the limit of the system. With a limit of 256 (the macOS default), set a higher one with `ulimit -n` if you expect more than about 80 connections.

### Full disk

If the filesystem is full, the server answers 507 and stores nothing of the batch. Queries keep working. The next write tries again, so ingest resumes when space is back. No restart is needed.

### Crash recovery

At startup the engine reads the data directory and restores every acknowledged row. An incomplete last write was never acknowledged, and recovery removes it.

If recovery finds a damaged file, it does this:

1. It keeps every row of a WAL file that it can verify.
2. It does not load a segment that it cannot open.
3. It renames the damaged file to end in `.corrupt`.
4. It counts the damage in `integrity_errors`.
5. It starts.

Queries then return no error for the lost rows. Watch `olly_integrity_errors_total` after each start.

A WAL file with fewer bytes than its header is what a crash leaves when it hits the creation of the file. Recovery removes it and does not count it. If such a file is not the newest one, it is damage.

The WAL format has version 2. This version cannot read WAL files of version 1. It counts each one that holds rows as damaged and renames it. Before an upgrade, flush all rows to segments with the old version.

If a query reads a damaged part of an open segment, it fails with 500 `integrity`. It does not return damaged rows. Each such query adds 1 to `integrity_errors`.

## 7. Blood library API

The HTTP server is a layer over the service `olly.engine.Engine`. A Blood program can use the same service in its own process.

### The service

```blood
pub shareable service Engine {
    fn ingest(signal: olly.core.Signal, move rows: olly.core.RowBuf) -> IngestAck fails { IngestError }
    fn query_rows(q: olly.core.Query) -> olly.core.RowsResult fails { olly.core.QueryError }
    fn query_groups(q: olly.core.Query) -> olly.core.GroupsResult fails { olly.core.QueryError }
    fn query_groups_json(q: olly.core.Query, mut out: std.bytes.Bytes) fails { olly.core.QueryError }
    fn cancel(query_id: u64)
    fn tail_open(q: olly.core.Query) -> u64 fails { olly.core.QueryError }
    fn tail_take(id: u64, max: u64) -> TailBatch
    fn tail_close(id: u64)
    fn tick() -> TickReport fails { std.sys.IoError }
    fn flush() fails { std.sys.IoError }
    fn stats() -> Stats
}
```

| Op | Behaviour |
|---|---|
| `ingest` | Returns after the batch is durable and visible. `IngestAck` holds `rows` and `first_seq`. Row `i` got `first_seq + i`. It does not check the lateness window. |
| `query_rows` | Runs a query without `aggs`. With `aggs` it fails with `BadQuery`. |
| `query_groups` | Runs a query with `aggs`. Without `aggs` it fails with `BadQuery`. |
| `query_groups_json` | The same, but appends the answer of `POST /query` to `out`. It is faster for many groups. |
| `cancel` | Stops the running queries with this `Query.id`. An id of 0 cannot be cancelled. |
| `tail_open` | Opens a subscription and returns its id. It uses only `signal` and `filter`. |
| `tail_take` | Returns up to `max` waiting rows. It never blocks. `TailBatch` holds `rows`, `dropped` and `closed`. |
| `tail_close` | Ends a subscription. |
| `tick` | Flushes the oldest frozen memtable, then applies retention and the disk ceiling. When nothing was left to flush, it merges some small segments. **The caller must call it a few times per second, and again at once when it returned `flushed_generations` or `compacted_segments` above 0.** Two tasks that call it flush two memtables at the same time. More callers do not flush faster. The engine starts no background work itself. |
| `flush` | Writes all rows in memory to segments. |
| `stats` | Returns the counters and gauges of section 3. |

If `Query.timeout_ms` is 0, the library query has no deadline. The default of 60 seconds exists only in the HTTP server.

### Config

| Field | Type | Default | Meaning |
|---|---|---|---|
| `data_dir` | `str` | required | Root of all persistent state |
| `max_memory_bytes` | `u64` | 1 GiB | Ceiling for row data in memory |
| `memtable_bytes` | `u64` | 128 MiB | The memtable is flushed at this size |
| `memtable_rows` | `u64` | 1,000,000 | The memtable is flushed at this row count |
| `compact_rows` | `u64` | 4,194,304 | Neighbouring segments are merged while the result has at most this many rows. Results of up to an eighth of it are written anew, larger ones are joined without a read of their rows. With a TTL the result also spans at most one hour. 0 turns it off |
| `max_disk_bytes` | `u64` | 0 | Disk ceiling. 0 means none. |
| `evict_oldest` | `bool` | `true` | `false` rejects writes at the disk ceiling |
| `ttl_ns` | `i64` | 0 | Retention in nanoseconds. 0 keeps rows forever. |
| `stable_sync` | `bool` | `true` | `false` is `--sync ordered` |
| `query_memory_bytes` | `u64` | 256 MiB | Default memory budget of a query. Pass it to `Engine.Live` as well. |
| `tail_queue` | `u64` | 65,536 | Rows that may wait in one subscription. 32 MiB of waiting rows is a second limit that cannot be changed. |

The binary lowers `memtable_bytes` and `query_memory_bytes` to a quarter of `--max-memory-bytes` when that is smaller. The library does not.

### Errors

| Type | Variants |
|---|---|
| `olly.engine.IngestError` | `Busy(str)`, `DiskFull(str)`, `Io(str)`, `Closed`, `TooLarge(str)` |
| `olly.core.QueryError` | `Timeout`, `Cancelled`, `MemoryExceeded`, `BadQuery(str)`, `Integrity(str)`, `Io(str)` |
| `olly.api.BadQuery` | Struct with `msg` |
| `olly.otlp.BadPayload` | Struct with `msg` |
| `std.sys.IoError` | From `Store.Live`, `tick` and `flush` |

After any `IngestError`, no row of the batch is visible. Section 6 names one exception after a restart.

### Helpers

| Call | Purpose |
|---|---|
| `olly.core.RowBuilder` | Builds a `RowBuf`. `push_record` adds a `Record`. |
| `olly.otlp.decode_logs_proto`, `decode_logs_json` | OTLP logs to rows |
| `olly.otlp.decode_traces_proto`, `decode_traces_json` | OTLP spans to rows |
| `olly.otlp.decode_ndjson` | NDJSON to rows |
| `olly.api.parse_query` | Query JSON to `olly.core.Query` |
| `olly.api.query_to_json` | `olly.core.Query` to query JSON |
| `olly.api.rows_to_json`, `groups_to_json`, `error_json` | Results and errors to JSON |

The decoders take `olly.otlp.Limits { now_ns, lookback_ns }`. They apply the lateness window.

### Layers

`main.blood` provides the engine like this:

```blood
provide { std.tasks.PoolTasks } {
    provide { olly.store.Store.Live(config), olly.engine.Engine.Live(query_memory_bytes) } { olly.server.serve(settings)? }
}
```

An outer `provide { std.sys.Host }` gives file and clock access. `Store.Live` needs `std.tasks.Tasks` too, because a flush writes segments on several threads. `Store.Live` opens the directory and recovers it. The engine closes when the inner `provide` block ends.

`Store.Live` does not lock the data directory. `main.blood` takes the lock itself. A program that embeds the engine must make sure that only one process opens the directory.

### Example

This program stores one log row and prints it. It was built and run against this version.

```blood
namespace demo

pub fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks } {
        let cfg = olly.engine.Config { data_dir: "./olly-data" }
        let budget = cfg.query_memory_bytes
        try {
            provide { olly.store.Store.Live(cfg), olly.engine.Engine.Live(budget) } { demo()? }
            0
        } catch {
            std.sys.IoError { path, kind } => report("$path: $kind")
            olly.api.BadQuery { msg } => report(msg)
            olly.otlp.BadPayload { msg } => report(msg)
            // `IngestError` and `QueryError` are enums. Name their variants to tell them apart.
            _ => report("the engine refused the call")
        }
    }
}

priv fn demo() needs { olly.engine.Engine, std.sys.Clock, std.sys.Stdio } fails {
    std.sys.IoError, olly.api.BadQuery, olly.otlp.BadPayload, olly.engine.IngestError, olly.core.QueryError
} {
    let rows = olly.core.RowBuilder.new()
    let limits = olly.otlp.Limits { now_ns: std.sys.Clock.wall().ns, lookback_ns: 86_400_000_000_000 }
    let done = olly.otlp.decode_ndjson("{\"message\":\"hello\",\"service\":\"api\"}", limits, mut rows)?
    if done.accepted > 0 { let _ = olly.engine.Engine.ingest(olly.core.Signal.Logs, rows.finish())? }

    let q = olly.api.parse_query("{\"signal\":\"logs\",\"filter\":{\"eq\":[\"service\",\"api\"]}}")?
    let out = std.bytes.Bytes.new()
    olly.api.rows_to_json(q.signal, olly.engine.Engine.query_rows(q)?, mut out)
    std.sys.Stdio.eprintln(out.into_str_lossy())
    let _ = olly.engine.Engine.tick()?
}

priv fn report(msg: str) -> u8 needs { std.sys.Stdio } {
    std.sys.Stdio.eprintln("demo: $msg")
    1
}
```

The example was built in a workspace with `olly` and `demo` as members. Its `demo/package.blood`:

```blood
Package {
    name: "demo"
    entry: "demo.main"
    deps: [Dep { name: "olly", source: .Path { path: "../olly" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }]
}
```

Blood allows `grants` only in the root file. Move the `grants` block of `olly/package.blood` to `workspace.blood`, then run `blood pkg lock`.

## 8. Phase 2 fit

This section compares the contract with the needs of four planned components. None of them is fully covered.

### SQL planner

It would use `query_rows` and `query_groups`, or `POST /query`. Time ranges, filters, `GROUP BY` and the listed aggregates map directly.

Missing:

- `ORDER BY` on anything other than `ts`, and any `ORDER BY` on groups
- `LIMIT` on groups, so a top-N query must read all groups
- `HAVING`
- `OFFSET`
- a list of columns to return, so every row query reads all attributes
- expressions, casts and functions in filters, group keys and aggregates
- `min` and `max` on strings
- a filter per aggregate
- joins and subqueries
- a way to list fields and their types
- row count estimates or a query plan
- streamed results
- filters on `seq`

Filters have no NULL. A planner must translate SQL's three-valued logic. For example, `NOT (a = 1)` in SQL skips rows without `a`, but `not` with `eq` returns them.

### UI

It would use `/query` for rows and histograms, `/trace/{trace_id}` for a trace, `/tail` for live rows, and `/stats` for status.

Missing:

- CORS headers and an answer to `OPTIONS`, so a browser on another origin cannot call the engine
- authentication and TLS
- a list of field names, value types and frequent values. A client that knows a key can count its values with `group_by`.
- 64-bit integers as strings, which JavaScript needs for `ts` and `seq`
- a total number of matching rows. A second query with `count` gives it.
- empty time buckets in histograms
- a sign that a trace was cut at 10,000 rows
- span events and span links
- a list of traces. A client can query spans without `parent_span_id`, but there is no summary per trace.
- log pattern grouping
- `GET /tail`. The browser `EventSource` API sends only GET, so a UI must read the stream with `fetch`.

### Alerting

It would run `/query` with aggregates on a schedule. Without `group_by`, a query with no matching rows still returns one group with a count of 0.

Missing:

- a scheduler, stored rules, alert state and notifications
- aggregates over the live stream
- a way to find late rows. A rule that checks a closed time window misses rows that arrive later.
- groups for series that stopped sending data
- a reserved query slot. When `--max-queries` is reached, a rule query gets 503 like any other.
- the metrics signal

`/tail` can feed simple match rules. It has no resume and it can drop rows, so it is not enough for rules that must not miss a row.

### MCP server

It would use `/query`, `/trace/{trace_id}` and `/stats` as tools. Error messages are plain text that a model can read.

Missing:

- a list of field names and types, which a model needs before it can write a filter
- a machine-readable schema of the query JSON
- a way to choose fields or shorten long bodies, so answers can be too large for a model
- log pattern grouping
- `LIMIT` and `ORDER BY` on groups
- authentication

## 9. Known gaps

### Against SPEC.md

| SPEC.md | State in the code |
|---|---|
| 3.1 OTLP/gRPC | Not implemented. Only OTLP/HTTP works. |
| 3.1 Metrics and profiles | Not implemented. The spec allows this for Phase 1. |
| 4.2 Log pattern grouping (optional) | Not implemented. |
| 5 Integrity errors | Damage found at startup appears only in `integrity_errors`. Queries over the missing range give no error. |
| 5 Expired data reclaimed within 1 hour | Holds for segments of at most one hour. A flush whose rows span more than 256 different hours makes longer segments. |
| 5 Disk ceiling | `evict` can pass the ceiling between checks. `.corrupt` files are not counted. |
| 6 Memory within `--max-memory-bytes` | The ceiling covers rows in memory only, not the whole process. |
| 7, Gate 5 Versioned contract | `/query`, `/trace`, `/tail` and the operations routes have no version in the path. |
| 7, Gate 5 Retention interface | Retention can be set only with a flag at startup. No route shows or changes it. |

### Against docs/briefs/server.md

| Brief | Code |
|---|---|
| `/readyz` is 200 when the engine accepts writes | It reports the result of the last write, until a test write or free space shows that the cause is gone. |
| Lists 400 and 413 for bad bodies | An unsupported `Content-Type` or `Content-Encoding` gives 415. |
| No default deadline | Queries without `timeout_ms` get 60 seconds. The longest deadline is one day. |
| `memory_exceeded` comes from the engine | The server also uses it for answers above 256 MiB. |
| Backpressure rejections by status in the metrics | A 503 from a full worker queue has a counter of its own, without the signal and the format. |
| `Engine.Live` has no parameter | It takes `query_memory_bytes`. |

### Other gaps

- SEMANTICS.md does not list the query key `id`.
- The server supports IPv4 only.
- A client that disconnects does not stop its query.
- `/metrics` has no `# HELP` lines.
