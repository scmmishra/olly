# Olly Engine — Phase 1 Specification & Acceptance Document

- **Status:** Draft v0.1
- **Language:** Blood
- **Deployment Target:** Single-node, local NVMe storage
- **Performance Baseline:** ClickHouse (single-node, identical hardware)

## 1. Purpose & Scope

Olly Engine is the standalone, headless telemetry storage and query execution engine for Olly. It accepts OpenTelemetry-native telemetry, persists it durably to local NVMe storage, serves low-latency analytical and search queries, and streams live events—with zero mandatory external dependencies.

### In Scope (Phase 1)

- Native ingestion of telemetry data (Logs, Traces, Metrics, and Profiles—or staged by signal, with Logs and Traces mandatory for Phase 1 sign-off).
- Durable, crash-safe persistence inside a single local data directory on NVMe.
- A typed, programmatic query and live-tail interface (library API and local RPC/HTTP boundary).
- Automated time-based and disk-quota-based retention.
- Self-observability (internal health, throughput, latency, and resource metrics).
- A reproducible verification and benchmark suite against ClickHouse.

### Explicitly Out of Scope (Deferred to Phase 2+)

- User-facing SQL or query language parser/editor.
- Web UI, dashboards, alerting rules, anomaly detection, and incident correlation.
- MCP server and AI investigation workflows.
- Distributed clustering, replication, sharding, and remote object storage (S3/GCS).
- External authentication/RBAC and multi-tenant billing.

## 2. System Boundary & Deployment Contract

- **Single Artifact:** Olly Engine MUST compile to a single self-contained binary (and embeddable Blood library) with no runtime dependency on external databases, message brokers, or coordination services.
- **Single Data Directory:** All persistent state MUST reside under one configurable filesystem root (`--data-dir`). Copying or deleting this directory while the engine is stopped MUST cleanly clone or remove the entire database.
- **Startup & Shutdown:**
  - Clean startup on an empty directory MUST succeed with zero manual schema/DDL setup.
  - Graceful shutdown (SIGTERM / SIGINT) MUST stop accepting new writes, flush all acknowledged data to durable state, and exit within a configurable timeout.
  - Unclean shutdown (SIGKILL / power loss) MUST recover automatically on next start without manual operator intervention.

## 3. Data Model & Ingestion Contract

### 3.1 Supported Input Formats

- OTLP/HTTP (Protobuf and JSON) and OTLP/gRPC for Logs, Traces, Metrics, and Profiles.
- NDJSON over HTTP for raw structured log ingestion.
- Ingest endpoints MUST accept standard gzip/zstd-compressed HTTP/gRPC request bodies.

### 3.2 Schema-Less Telemetry Semantics

- **Zero Pre-Declared Schema:** Ingestion MUST accept arbitrary, previously unseen resource attributes, scope attributes, and event attributes without prior DDL or migrations.
- **Type Heterogeneity:** If the same attribute key arrives with different value types across events (e.g., status as integer in one service and string in another), the engine MUST NOT reject or drop the record, and MUST preserve queryability deterministically.
- **High Cardinality:** High-cardinality fields (e.g., trace_id, span_id, request_id, user_id, URLs, stack traces) MUST NOT cause unbounded memory growth or ingest stalls.
- **Timestamps:**
  - Nanosecond precision (int64 Unix epoch nanoseconds).
  - Out-of-order and late-arriving events MUST be accepted within a configurable lookback window (default: 24 hours) and rejected with an explicit client error outside that window (or routed per policy).

### 3.3 Acknowledgment, Durability & Backpressure

- **Durability Guarantee:** Once an ingest request returns success (2xx / gRPC OK), the accepted records MUST survive subsequent process crashes or power loss.
- **Partial Batch Handling:** Malformed records inside a batch MUST be reported clearly without crashing the engine; valid records in compliant batches MUST follow OTLP partial-success semantics.
- **Backpressure:** When ingest rate exceeds sustainable disk/CPU capacity or memory approaches the configured ceiling, the engine MUST apply explicit backpressure (429 Too Many Requests / 503 Service Unavailable / gRPC RESOURCE_EXHAUSTED) rather than OOM-killing or silently dropping acknowledged data.

## 4. Query & Live-Tail Contract

Olly Engine exposes a typed programmatic query contract (no SQL string parsing required in Phase 1).

### 4.1 Read Visibility SLA

- Any record acknowledged by the ingest API MUST become visible to standard queries within a configurable bounded window (target: ≤ 1 second under nominal load).

### 4.2 Required Query Capabilities

All queries MUST be scoped by a time range (`[start_ts, end_ts)`) and signal type, and MUST support:

- **Filtering:**
  - Equality, inequality, range comparisons (`=`, `!=`, `<`, `<=`, `>`, `>=`), set membership (IN), and key existence (EXISTS / NOT EXISTS) on core fields and arbitrary dynamic attributes.
  - Boolean composition (AND, OR, NOT).
  - Full-text token search, case-sensitive/insensitive substring search, prefix search, and regular expression matching on log bodies and string attributes.
- **Ordering & Pagination:**
  - Ascending and descending timestamp ordering (ts DESC as the primary interactive path).
  - LIMIT N and deterministic cursor/offset pagination.
- **Point Lookups:**
  - Retrieve all spans belonging to a given trace_id (and optional span_id), plus correlated logs sharing that trace_id.
- **Aggregations:**
  - COUNT, COUNT_DISTINCT (exact or bounded-error), SUM, MIN, MAX, AVG, and quantiles (p50, p90, p95, p99 within defined error bounds).
  - GROUP BY on one or more core or dynamic attributes, plus fixed time-bucket histograms (e.g., 1s, 1m, 5m buckets).
- **Log Pattern / Shape Grouping (Optional Phase 1, Recommended):**
  - Ability to group matching log records by structural message template and return counts + sample events.

### 4.3 Live Tailing

- Subscribers MUST be able to open a streaming subscription with a filter predicate and receive matching newly ingested events in near real time (target: ≤ 250 ms p99 from ingest receipt to stream emission).
- Slow subscribers MUST NOT block or slow down ingestion; if a subscriber's buffer overflows, the engine MUST notify the subscriber of dropped events or disconnect it cleanly.

### 4.4 Query Isolation & Cancellation

- Every query MUST accept a deadline/timeout and support explicit client cancellation, releasing resources promptly on cancel.
- Concurrent heavy analytical or full-text queries MUST NOT degrade ingest availability or push ingest p99 latency past the acceptance threshold.
- A single runaway query MUST NOT exceed its configured memory budget or crash the engine.

## 5. Durability, Integrity & Retention Invariants

- **Zero Silent Corruption:** Any on-disk corruption (bit flips, truncated files, torn writes) MUST be detected on read or recovery and surfaced as an explicit integrity error rather than returning silently corrupted telemetry.
- **Crash Atomicity:** Killing the process at any point during ingest, background maintenance, or retention cleanup MUST leave the database recoverable with zero loss of previously acknowledged records.
- **Time-Based Retention (TTL):** Records older than the configured retention period MUST stop appearing in queries and MUST have their disk space reclaimed within a bounded window (e.g., ≤ 1 hour past expiration).
- **Disk Quota Enforcement:** When total disk usage reaches a configured ceiling (`--max-disk-bytes`), the engine MUST either evict the oldest data first (if configured for ring-buffer retention) or reject new writes with an explicit capacity error while keeping existing data queryable.
- **Disk Full (ENOSPC) Survival:** If the underlying filesystem runs out of space unexpectedly, the engine MUST NOT corrupt existing data, MUST reject new writes cleanly, and MUST resume normal operation once space is restored.

## 6. Operational & Resource Requirements

- **Bounded Memory:** Under sustained continuous ingest and concurrent queries, resident memory (RSS) MUST remain within the configured memory limit (`--max-memory-bytes`) with no unbounded leaks over multi-hour runs.
- **Self-Observability:** The engine MUST expose health (`/healthz`, `/readyz`) and internal metrics (ingest rows/bytes/errors, active queries, query latency histograms, disk usage, retained time span, backpressure rejections, and live-tail drops).
- **Deterministic Reproducibility:** Query results for identical immutable historical time ranges MUST be deterministic across restarts.

## 7. Acceptance Gates (Definition of "Done" for Phase 1)

Phase 1 is complete only when all five gates pass automatically in CI / on the reference NVMe benchmark host.

### Gate 1: Functional Correctness (Reference Oracle)

- Against randomized, realistic multi-service OTLP datasets (including sparse attributes, Unicode, empty strings, mixed types, and out-of-order timestamps), every supported query operator MUST produce results equivalent to a simple brute-force reference evaluator (within documented floating-point / approximate-quantile tolerances).

### Gate 2: Fault Injection & Crash Recovery

- Under an automated fault-injection harness simulating:
  - Process termination (SIGKILL) at randomized points during ingest, background maintenance, and retention deletion,
  - Torn/partial writes and reordered disk flushes between durability barriers,
  - ENOSPC / I/O errors,
  - Out-of-order timestamps and clock skew,
- **Pass criterion:** 0 lost acknowledged records, 0 corrupted records returned, 100% automatic recovery on restart.

### Gate 3: ClickHouse Performance Benchmark (Single NVMe Host)

Benchmarked head-to-head against a tuned single-node ClickHouse (and ClickStack/OTel Collector pipeline for end-to-end ingest) on the same NVMe machine, using the same realistic telemetry corpus (minimum 100M+ log lines / spans, realistic high-cardinality attributes and varied message templates).

**Crucial Rule:** All read benchmarks (3B–3E) MUST be measured both idle and under sustained concurrent background ingestion (at least 50% of peak ingest rate).

| ID | Workload | Acceptance Target vs. ClickHouse |
|---|---|---|
| 3A | End-to-End OTLP Ingest (sustained throughput & CPU/event) | ≥ 2.5x throughput (or ≤ 40% CPU per event) vs. ClickStack; ≥ 1.2x vs. raw ClickHouse native insert |
| 3B | On-Disk Footprint (total bytes in data dir after stabilization) | ≤ 50% of ClickHouse's disk usage (≥ 2x smaller) on structured log corpora |
| 3C | Recent Triage (`WHERE <filter> ORDER BY ts DESC LIMIT 100`) | ≥ 10x faster p95 latency across a multi-day dataset |
| 3D | Cold Full-Text Search (substring/token filter over uncached data) | ≥ 3x faster p95 latency |
| 3E | Point Lookup (`trace_id = X`) | ≥ 5x faster p95 latency (target: < 20 ms p95 on 100M+ spans) |
| 3F | Time-Range Aggregation (GROUP BY + COUNT/AVG/p99) | Within 0.85x – 1.2x of ClickHouse (parity ceiling) |
| 3G | Memory Efficiency (RSS during sustained ingest + concurrent queries) | ≤ 50% of ClickHouse's RSS under identical workload |

(Exact absolute numbers for the reference hardware—e.g., 16 vCPU, 32 GB RAM, Gen4 NVMe—should be pinned once the benchmark host is chosen.)

### Gate 4: 24-Hour Soak & Retention Test

- Sustain continuous mixed OTLP ingestion, concurrent read queries, live-tail subscribers, and active TTL retention eviction for 24 hours.
- **Pass criterion:** Zero crashes, flat RSS (no monotonic growth after warm-up), stable disk usage within retention bounds, and no p99 ingest/query latency drift over time.

### Gate 5: Phase 2 Interface Freeze

- The programmatic Blood API and local RPC/HTTP contract for ingest, query, tail, retention, and stats are documented, versioned, and proven sufficient to build Phase 2's SQL planner, UI, alerting, and MCP server without exposing internal storage formats.
