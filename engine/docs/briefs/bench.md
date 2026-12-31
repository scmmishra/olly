# Brief: load generator and benchmark tools (`bench/`, namespace `olly.bench`)

Agent name: `bench`. Folder: `bench/`. Read `docs/AGENT_BRIEF.md` first and follow it. Then read `SPEC.md` section 7 (Gate 3 table), `docs/notes/clickhouse-baseline.md` (the public ClickHouse numbers we compare with; note which datasets and queries they used), `docs/briefs/server.md` (the HTTP endpoints and flags of the server you will drive), `docs/SEMANTICS.md` section "JSON forms" (query JSON), `otlp/` (encoders you reuse to build payloads) and `api/` (`query_to_json`). Scout notes: `docs/notes/codec.md` section 10 (time, `std.rand`), `docs/notes/server.md` sections 1, 4, 10, 11 (http, tasks, CLI, RSS). Check the `http` package for its client API (`blood map --sig 'http.*' | grep -i client`, `blood guide packages`).

## What you build

One tool, `blood build olly.bench.main -o /tmp/ollybench`, with subcommands, plus a runner script. This task covers building and testing the tools. The server binary does not exist yet; a later step runs the full benchmark. So everything must be testable without a server, and must be ready to run against one.

### 1. Deterministic data generator (`bench/gen*.blood`)

Synthetic OpenTelemetry logs and spans that look like the OpenTelemetry demo data used by the public ClickHouse log benchmarks (TextBench, SearchBench), not toy data. Fair entropy matters more than anything here: we report on-disk bytes per row against ClickHouse numbers, so the data must not be easier to compress than real telemetry.

- Row `i` of a stream is a pure function of (`seed`, `i`), so the load generator, the query driver and a verifier can each recompute any row without storing it. Provide `log_record(seed, i, cfg) -> olly.core.Record` and `span_record(seed, i, cfg) -> olly.core.Record`.
- Logs: about 20 services with very different volumes (Zipf-like), each with its own message templates (about 60 in total, mixing short and long lines: HTTP access lines, gRPC calls, SQL statements, cache hits, retries, stack-trace-like multi-line errors, JSON-ish payload lines, free text). Variables in bodies: integers of several widths, durations with decimals, IPv4 addresses, URL paths with ids, hex request ids, UUIDs, user ids from a large space, product ids from a small space. Severity distribution skewed to INFO with a few percent WARN and ERROR, correlated with the template. Resource attributes (about 8: `k8s.namespace.name`, `k8s.pod.name` from a few hundred pods, `k8s.node.name`, `k8s.container.name`, `host.name`, `service.version`, `deployment.environment`, `telemetry.sdk.language`), scope name, and 3 to 8 log attributes depending on the template (`http.method`, `http.status_code` as int, `http.route`, `user.id`, `duration_ms` as float, `error.type`, `thread.id`, `cache.hit` as bool, a rarely present key, and one key whose type differs between services: int in some, string in others). Random 16-byte trace ids and 8-byte span ids on about a third of rows, with several logs sharing one trace id. Include one phrase that is rare (about 1 row in a million) and static, one token that is rare, and a few percent of rows with non-ASCII text.
- Spans: traces of 4 to 12 spans across services with parent links, realistic names (`GET /api/cart`, `oteldemo.CartService/GetCart`, `SELECT orders`), kinds, lognormal-like durations per span name, about 2% error status with a message, and 6 to 10 attributes. The trace id of trace number `t` is a pure function of (`seed`, `t`), so the query driver can ask for trace ids that exist.
- Timestamps: row `i` maps to a time inside `[start_ts, start_ts + span_seconds)`, increasing with `i` plus jitter, so that most rows arrive in order and about 1% arrive out of order by up to a few seconds.
- Report in the tool (`ollybench describe --rows 100000`): mean bytes per row as OTLP protobuf, as OTLP JSON and as NDJSON, the number of distinct templates, and the zstd ratio of the NDJSON text (so we know how compressible the corpus is on its own).
- Tests: determinism (same seed and index give the same record); every generated payload decodes with `olly.otlp` to the same records; distributions hold roughly (service skew, a third with trace ids, the rare phrase rate).

### 2. `ollybench load`

`--url http://127.0.0.1:4318 --signal logs|traces --rows N --batch 5000 --conns 8 --seed S --start-ts NS --span-seconds D [--rate ROWS_PER_SEC] [--format proto|json|ndjson] [--encoding none|gzip|zstd] [--first-row I]`

- Generates unique rows on the fly on several tasks and POSTs them to `/v1/logs` or `/v1/traces` (or `/v1/ndjson`) over keep-alive connections. Generation must not be the bottleneck: measure generator rows/s alone (`ollybench gen-speed`) and report it; aim for well above 1M rows/s in total across tasks. If on-the-fly generation cannot reach that, add a mode that pre-encodes batches into memory in a ring of unique batches large enough that no payload repeats within a run.
- Honors `429`/`503` with `Retry-After` by retrying the same batch (and counts them); any other non-200 is an error and is counted and printed once.
- Optional fixed rate (for "background ingest at 50% of peak").
- Prints one JSON object at the end: rows sent and acknowledged, rejected rows from partial success, wall seconds, rows/s, uncompressed payload MB/s, acknowledgement latency p50/p95/p99/max in ms, retry counts, and the client's own CPU seconds if you can read them.

### 3. `ollybench query`

`--url ... --suite triage|search|trace|agg|all --runs K --concurrency C --seed S --rows N --start-ts NS --span-seconds D`

- Knows the generator, so it picks parameters that exist. Each suite is a list of named queries; each run varies the parameters (a different service, a different trace id, a different window). Suites, mirroring the baseline document's queries:
  - `triage`: newest 100 logs of one service over the whole range; the same with `severity_number >= 17`; the same within a 30-minute window; newest 100 for one `k8s.pod.name`; newest 100 with a filter on a rare attribute value.
  - `search`: case-insensitive substring that sits inside tokens (like the benchmarks' `nnec`) newest 100; the rare static phrase; the rare token with `token`; a hex request id that exists (a variable in the body); a count of rows matching a common substring.
  - `trace`: all spans of one existing trace id (`/query` with `eq trace_id`), and the `/trace/{id}` endpoint.
  - `agg`: count by service and 1-minute bucket over 1 hour and over the whole range; count by severity; avg and p99 of span duration by service; count distinct `user.id` by service; top services by error count.
- For each named query: latency p50/p95/p99/max in ms over the runs, the mean number of result rows or groups, and errors. Output one JSON object.
- Tests: every query the driver can produce parses with `olly.api.parse_query`.

### 4. Runner (`bench/run.py`, Python 3 standard library only)

Orchestrates one full benchmark and writes `bench/results/<name>.json` and a Markdown summary. It takes the paths of the two binaries, a data directory, and sizes (`--log-rows`, `--span-rows`, `--days`). Steps: start the server on a free port with given flags; wait for `/readyz`; load spans then logs at full speed while sampling the server's RSS and CPU once per second (`ps -o rss=,cputime= -p PID`); record ingest results; let the server settle (poll `/stats` until nothing is frozen); record bytes on disk (`du -sk`) and bytes per row; restart the server and run every query suite once "process-cold" (first run after restart) and then hot; run the suites again while a background `ollybench load` runs at 50% of the measured peak rate; record peak and mean RSS for each phase; stop the server with SIGTERM and check it exits 0 within the timeout. The OS page cache cannot be dropped without root on macOS: try `sudo -n purge` and record whether it worked; say so in the output either way. Make every step resumable or skippable by flag (`--skip-load`), because a full run is long.

Write the script and check it for syntax and with a dry run against a fake server you start from Python (`http.server`) that answers the endpoints with canned replies. The real run happens in a later step.

## Notes

- The `http` client may need a TLS or crypto layer provided even for plain http; see the scout notes and the package docs.
- Any trap in a tool is a bug. Tools exit non-zero with a message on failure.
- Disk is tight: generate on the fly; never write the corpus to disk.

Final report as the brief says: the commands, the measured generator speed and corpus statistics (bytes per row in each format, zstd ratio), and anything that could not be tested without the server.
