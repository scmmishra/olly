# Brief: HTTP server and binary (`server/`, namespace `olly.server`, and `main.blood`)

Agent name: `server`. Folders: `server/` and the file `main.blood`. Read `docs/AGENT_BRIEF.md` first and follow it. Then read `SPEC.md` sections 2, 3, 4.3, 4.4 and 6, `engine/service.blood` (the `Engine` service you call; do not edit it), `docs/SEMANTICS.md` section "JSON forms", `api/` (query JSON, result JSON, error JSON), `otlp/` (the decoders), and all of `docs/notes/server.md` (verified patterns for everything below: http server, worker pool, shared state, SSE, signals, decompression, CLI, metrics, memory).

## What you build

The single binary: `olly --data-dir DIR [--listen ADDR:PORT] [--max-memory-bytes N] [--max-disk-bytes N] [--disk-full evict|reject] [--retention SECONDS] [--lookback SECONDS] [--sync stable|ordered] [--shutdown-timeout SECONDS] [--workers N] [--max-queries N]`. Flags map onto `olly.engine.Config`.

Everything talks to storage through `needs { olly.engine.Engine }`. The real layer `Engine.Live` is being written by other agents. Build and test against a test double you write in `server/fake_engine_tests.blood` (a small in-memory `Engine` layer: `ingest` keeps the batches, `query_rows` returns stored rows through `olly.core.row_matches`, the other ops return fixed values and record that they were called). `main.blood` provides the real stack. Until `Engine.Live` exists in the main checkout, `main.blood` cannot compile; write it last, against this expected shape, and say in your report if it could not be compiled:

```
provide { std.sys.Host, std.tasks.PoolTasks } {
    provide { olly.store.Store.Live(cfg), olly.engine.Engine.Live } { olly.server.serve(opts)? }
}
```

## Endpoints

| Route | Behaviour |
|---|---|
| `POST /v1/logs`, `POST /v1/traces` | OTLP/HTTP. `Content-Type: application/x-protobuf` or `application/json`. `Content-Encoding: gzip` or `zstd` (decompress with a size cap; a body that is too large or malformed is 400/413). Decode with `olly.otlp` using `Limits { now_ns, lookback_ns }`, then `Engine.ingest`. Success is 200 with an OTLP `ExportLogsServiceResponse` / `ExportTraceServiceResponse` in the request's format; when some records were rejected it carries `partial_success { rejected_log_records | rejected_spans, error_message }`. A batch with zero accepted rows is still 200 with the partial-success message, per OTLP. |
| `POST /v1/ndjson` | NDJSON logs, same pipeline. Response JSON `{"accepted": n, "rejected": n, "error": "..."}`. |
| `POST /query` | Body is the query JSON. Rows or groups by whether `aggs` is present. Errors use `olly.api.error_json` with status 400 (`bad_query`), 408 (`timeout`), 499 (`cancelled`), 422 (`memory_exceeded`), 500 (`integrity`, `io`). |
| `POST /query/{id}/cancel` | `Engine.cancel(id)`. 202. |
| `GET /trace/{trace_id}?start=&end=` | Runs two queries (spans and logs with that trace id, ascending, limit 10000) and returns `{"spans": [...], "logs": [...]}`. Bad hex is 400. |
| `POST /tail` | Body is a query JSON (signal and filter are used). Server-Sent Events stream: each matching new row is one `data:` JSON event; when rows were dropped an event `event: dropped` with the count; a slow client is disconnected. |
| `GET /healthz` | 200 when the process is up. Inline, never touches disk. |
| `GET /readyz` | 200 when the engine accepts writes, 503 when `Stats.read_only` or shutting down. |
| `GET /metrics` | Prometheus text: every field of `olly.engine.Stats`, plus server metrics: ingest request count/bytes/errors by signal and format, backpressure rejections by status, query count and latency histogram by kind, tail subscribers and drops, process RSS. |
| `GET /stats` | `olly.engine.Stats` as JSON. |

Error mapping for ingest: `IngestError.Busy` is 429 with `Retry-After: 1`; `DiskFull` is 507; `Io` and `Closed` are 503. For OTLP protobuf requests the error body is a protobuf `google.rpc.Status` with a message; for JSON requests the JSON form.

## Requirements

1. **Threads.** Ingest, query and trace routes run on the worker pool (`BodyPlan.Worker`). Health, metrics, stats, cancel and tail subscribe stay inline. Queries must not starve ingest: cap concurrent queries with a semaphore (`--max-queries`, default workers / 2, at least 1) and answer 503 with `Retry-After` when the cap is hit.
2. **No traps.** A trap kills the process. Every parse of client input uses calls that return an option or a failure. Review each index and each arithmetic on client-controlled numbers.
3. **Background loops** in the server's scope: one calls `Engine.tick()` about every 200 ms (log and count failures, keep going); one pumps live tail: for each open subscription call `Engine.tail_take` about every 25 ms and publish to that subscriber's stream, closing subscriptions whose client is gone (use what `http.SseHub` offers; the notes describe it). Target: under 250 ms p99 from ingest to emission.
4. **Shutdown.** On SIGTERM/SIGINT stop accepting writes (new ingest gets 503), let in-flight requests finish within `--shutdown-timeout`, stop the loops, and exit 0. Long loops poll for cancellation.
5. **Limits.** `max_body` 64 MiB; decompressed size cap 256 MiB; reject earlier with 429 from `check_head` when `Stats` shows memory pressure.
6. Keep handlers thin: parse, call, render. No storage logic in `server/`.

## Tests (`server/*_tests.blood`)

Use `http.call`-style in-process tests against the fake engine where the http package allows it (see the notes), covering: each endpoint's happy path; OTLP protobuf and JSON with and without gzip/zstd; partial success responses; each ingest error mapping; each query error mapping; malformed bodies and oversized bodies; bad trace ids; metrics text contains the expected series; readiness flips with `read_only`. Then, if the real engine has landed by the time you finish, build the binary and run one end-to-end smoke script with `curl` (ingest OTLP JSON, query it back, tail it, SIGTERM, restart, query again) and report the result. Kill only processes you started.

Final report as the brief says, with the route list, the flags, and what could not be tested.
