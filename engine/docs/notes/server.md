# Blood 0.0.28: server and concurrency layer
Verified on an 8-core M1 Pro (macOS, 16 GB) with release builds. Every snippet was compiled and run unless it is marked UNVERIFIED. "SOURCE" means read in the package source or docs, not run. Load numbers come from `oha` on loopback, on a machine that other jobs also used.

## 0. Recommended shape
- One `http.BoundServer` reactor thread, plus one `http.WorkerPool` for every route that parses, reads disk or burns CPU.
- State lives in one `shareable service Engine` with a stateful layer. Handlers reach it through `needs { Engine }`.
- Background loops are `fork`s in the same `scope` as the server.
- gRPC runs as our own accept loop over `http.H2Socket` plus the `grpc` framing helpers. The ready-made `grpc.serve_*` servers cannot reach engine state (section 9).

## 1. HTTP server
`blood pkg add http` edits nothing. It prints the `Dep` and `Grant` lines. Paste them, then run `blood pkg lock`.
```blood
Package {
    name: "mini"
    version: "0.1.0"
    entry: "mini.main"
    deps: [
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
    grants: [
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls"], source: .Blood, caps: [.Fs] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```
A direct dep cannot also have a `Grant`. If you add `Dep { name: "tls", source: .Blood, caps: [.Fs] }`, delete the `["http", "tls"]` grant.

Complete minimal server (single thread, handler runs on the reactor):
```blood
namespace mini
const R_HEALTH: u32 = 0
const R_INGEST: u32 = 1
pub layer Api: http.App {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
        b.add(.Get, "/healthz", R_HEALTH)?
        b.add(.Post, "/ingest/{stream}", R_INGEST)?
    }
    fn handle(mut req: http.Request) -> http.Response {
        if http.unmatched_response(req) is .Some(answer) { return answer }   // 404, or 405 with Allow
        match req.route_id {
            R_HEALTH => http.Response.text(200, "ok\n")
            R_INGEST => {
                let raw: [u8] = req.body_bytes()                 // zero-copy, already de-chunked
                let stream = req.param(0) ?? "?"
                let ct = req.header("content-type") ?? "application/octet-stream"
                let q = std.bytes.to_str(req.query()) ?? ""
                let limit = std.num.parse_u64(std.url.query_param(q, "limit") ?? "10") ?? 10   // percent-decodes
                let out = "{\"stream\":\"$stream\",\"bytes\":${raw.len()},\"limit\":$limit,\"ct\":\"$ct\"}\n"
                http.Response.bytes(200, std.bytes.of_str(out)).with_content_type("application/json")
            }
            _ => http.Response.status(500)
        }
    }
}
pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, Api } {
        let listener = http.listen_on(http.LOOPBACK, 18081)?     // http.ANY_ADDR for 0.0.0.0
        defer { std.sys.Net.close(move listener) ?? () }
        let signals = std.sys.Signals.open([.Int, .Term])?
        defer signals.close() ?? ()
        let opts = http.ServeOptions { config: http.Config { max_body: 67_108_864 }, drain_ms: 5000 }
        http.serve_on_signals(listener, signals, opts, { _ => .Continue })?
    }
}
test "ingest without a socket" {
    provide { Api } { assert http.call(.Post, "/ingest/app?limit=5", "", "abc").status == 200 }
}
```
- TLS: plain HTTP needs **no** `tls` layer. `run_tls*` and `H2Socket` do need `tls.Tls`. Provide `tls.Disabled` for h2c.
- Body limit: `http.Config.max_body`, default 1 MiB. A larger body gets 413. 64 MiB passed and 64 MiB + 1 gave 413. A route policy can only tighten the limit, never raise it (SOURCE).
- Other defaults (SOURCE): `max_head` 8 KiB, `max_headers` 32 (431 above it), `write_ms` 30000, `max_conns` 10000. `idle_ms` 60000 covers the whole request arrival, not the gap between chunks. A slow 64 MB upload must finish in 60 s, or raise it.
- The whole body is buffered before the handler runs. There is no streaming request body for `Exchange` (`BodyPlan.Spool` and `Pipe` are not implemented, SOURCE).
- Reject before buffering with `check_head` (section 3).
- Response helpers: `Response.text/json/bytes/status/empty`, `.with_header(name, value)`, `.with_content_type(ct)`.

## 2. Shared state
Pattern that works: a `shareable service` plus a stateful layer. Worker threads and the reactor call it at the same time.
```blood
pub shareable service Engine { ... }                       // one bodiless `fn` line per op below
pub struct Hot { rows: Vec<Row>, blobs: Vec<Vec<u8>>, index: Map<str, u64> }
pub struct Snap { pub version: u64, pub chunks: Vec<Vec<u8>> }
pub linear struct LogFile { fd: std.os.Fd, len: u64 }      // fine inside a Mutex
pub layer Engine.Live(move dir: str): Engine needs { std.sys.Fs } fails { std.sys.IoError } {
    let log: std.sync.Mutex<LogFile> = open_log(dir)?
    defer close_log(move log)                              // must come before the next fallible `let`
    let hot: std.sync.Mutex<Hot> = std.sync.Mutex.new(Hot { rows: [], blobs: [], index: Map.new() })
    let snap: std.sync.Shared<std.sync.Mutex<std.sync.Shared<Snap>>> = std.sync.Shared.new_mutex(std.sync.Shared.new(Snap { version: 0, chunks: [] }))
    defer drop_snap_cell(move snap)
    fn append(body: [u8]) -> u64 {
        hot.with { mut h =>
            h.rows.push(Row { ts: 1, body: body.to_vec() })
            h.rows.len()
        }
    }
    fn count() -> u64 { hot.with { h => h.rows.len() } }
    fn log_append(body: [u8]) -> u64 fails { std.sys.IoError } {
        log.with { mut l =>
            std.sys.Fs.write_all(l.fd, body)?              // `?` works inside `with`, and unlocks
            l.len += body.len()
            l.len
        }
    }
    fn snapshot() -> std.sync.Shared<Snap> { std.sync.Shared.with_mutex(snap) { mut cur => cur.share() } }
    fn publish(move next: Snap) {
        let fresh = std.sync.Shared.new(move next)
        let old = std.sync.Shared.with_mutex(snap) { mut cur => std.mem.replace(mut cur, fresh.share()) }
        fresh.release()
        old.release()
    }
}
priv fn close_log(move m: std.sync.Mutex<LogFile>) needs { std.sys.Fs } {
    let LogFile { fd, len: _ } = std.sync.Mutex.into_inner(move m)
    std.sys.Fs.close_quiet(move fd)
}
priv fn drop_snap_cell(move c: std.sync.Shared<std.sync.Mutex<std.sync.Shared<Snap>>>) {
    std.sync.Shared.release_mutex_with(move c) { move s => std.sync.Shared.release(move s) }
}
```
Reader: `let s = Engine.snapshot(); defer s.release(); let v = s.with { x => x.version }`.

**Snapshot swap works.** Readers hold the lock only to bump a refcount, then read without a lock. 6 reader threads did about 90 M snapshot take/read/release cycles during 200 publishes spaced 5 ms apart. The worst publish took 122 us. Versions never went backwards.

**Cheap publish:** use `struct Snap { version: u64, segs: Vec<std.sync.Shared<Seg>> }`. Copy the handles with `segs[i].share()` into a `Vec.new_linear()`, push the new segment, swap. Release needs `Shared.release_with(move s) { move x => ... for g in move segs { g.release() } }`. Ran correctly.

**Group commit works.** Handlers send `Commit { data, done: Shared<WaitFlag> }` on a `Channel`, and one thread does `recv`, `ch.drain(mut batch)`, one write, one `Fs.sync(fd, mode)`, then `notify_all`. 64 producers, 3200 commits of 1000 bytes:

| `std.os.SyncMode` | fsyncs | total |
|---|---|---|
| `.Ordered` (macOS `F_BARRIERFSYNC`) | 57 | 37 ms |
| `.Stable` (macOS `F_FULLFSYNC`) | 59 | 264 ms |

The test dropped write and sync errors with `?? ()`. The engine must pass them back to the waiters.

What may go where (each checked by the compiler):

| Type | Shareable | Portable |
|---|---|---|
| `Vec<Vec<u8>>`, `Map<str, Vec<u8>>`, `Box<u64>` | yes | yes |
| `Mutex<T>`, `Atomic<u64>`, `Channel<T>`, `WaitFlag`, `Semaphore`, `CancelSource` | yes | yes |
| `Shared<Mutex<Map<..>>>`, `Vec<Shared<..>>`, `Vec<std.os.Fd>`, `std.os.Fd` | yes | yes |
| `metrics.Counter/Gauge/Histogram/CounterVec/Registry` | yes | yes |
| **your own `linear struct`** (even `{ x: u64 }`) | **no** | yes |
| **`std.ReadMap` (mmap)** | **no** | yes |
| `std.os.BorrowedFd` | yes | **no** |
| `fn(u64) -> u64`, `std.cell.Cell<u64>` | no | fn: no |
- `Mutex<T>` needs `T: Portable`. `Shared<T>`, `fork` captures and `shareable` layer state need `Shareable + Portable`.
- **Do not mark engine structs `linear`.** Use a plain `struct` with linear fields. It is still must-consume, and it stays Shareable.
- **mmap cannot be shared between threads by default.** Several threads cannot read one `ReadMap` through a `Shared` snapshot. Use `pread` into buffers, or a `Mutex<ReadMap>`, or one mapping per thread.
- **`Map` cannot hold linear values** (`Shared`, `Fd`, `CancelSource`): `type_argument: std.Map.new requires Discard`. Use `Vec.new_linear()` with `push_linear`, `swap_remove`, `drain_with`, and keep `Map<K, u64>` as an index into it.

Does NOT exist: `RwLock`, condition variable, arc-swap, `OnceLock`. Use the snapshot pattern, or `WaitFlag` (one-shot).

## 3. Concurrency model
- `http.serve*` and `BoundServer.run*` run **one event-loop thread**. `App.handle` and `Exchange.handle` run on it. A slow inline handler blocks everyone: a `/ping` waited 3496 ms behind one slow inline request.
- Routes with `BodyPlan.Worker` run `http.WorkerHandler.handle` on a `WorkerPool`. With 6 of 6 workers spinning, inline `/ping` still did 79 k req/s with p99 0.4 ms. A 7th worker request waited 5888 ms for a free worker.
- Keep `/healthz`, `/metrics`, cancel and tail subscribe inline. Send ingest and query to workers.
- One pool serves both ingest and query, so heavy queries can starve ingest. `WorkerLane.FromPool` takes one pool per reactor. Cap concurrent queries below the worker count, for example with `Semaphore.try_acquire` and a 503 (UNVERIFIED), or run two servers with separate pools on two ports (UNVERIFIED).
- Overload is built in. With `max_in_flight: 256` and 400 parallel requests, 265 got 200 and 135 got `503` with `Retry-After: 1`.
- `check_head` refuses before the body is read. A 64 MB POST got an immediate 429:
```blood
fn check_head(_meta: http.RequestMeta, req: http.Request) -> http.ExchangeHeadVerdict {
    let n = std.num.parse_u64(req.header("content-length") ?? "0") ?? 0
    if n > budget_left() { return .Reply(http.Response.status(429).with_header("Retry-After", "1")) }
    .Proceed
}
```
  Chunked bodies have no Content-Length, so this check does not see them. Count them after arrival.

Load (oha, 5 s, keep-alive, load average about 2 before the run):

| Case | req/s | p50 / p99 | server cores |
|---|---|---|---|
| GET inline, c=64 | 117,000 | 0.5 / 1.1 ms | 0.93 |
| GET via worker, c=64 | 74,600 | 0.8 / 1.5 ms | 1.63 |
| POST 1 MB inline count, c=16 | 6,300 to 6,460 (~6.4 GB/s) | 2.4 / 3.2 ms | 0.95 |
| POST 1 MB via worker, plus one body copy, c=16 | 6,170 to 6,180 | 2.6 / 2.9 ms | 1.63 |

An earlier run with other jobs active gave about half these numbers. The reactor tops out at one core.

`http.serve_sharded_until` runs N reactors, but it takes the low-level `Handler` trait, which cannot use services (UNVERIFIED). On macOS `SO_REUSEPORT` balancing is not the same as on Linux (UNVERIFIED).

**A trap in any handler kills the process.** An out-of-range `v[i]` in a worker exited the server with status 101. The client got an empty reply, and defers and drain were skipped. Overflow, bad index, `assert`, `/ 0` and a bad `s[a..b]` all trap. Parse untrusted input only with `get_view`, `checked_add` and other calls that return an `Option` or a failure.

## 4. Full server: workers, background loop, shutdown
```blood
pub layer Api: http.Exchange needs { Engine, http.SseHub, std.sys.Stdio } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
        b.add(.Post, "/ingest", R_INGEST, http.RoutePolicy { body_plan: .Worker { max_bytes: .Some(MAX_INGEST) } })?
        b.add(.Get, "/tail", R_TAIL)?
    }
    fn handle(meta: http.RequestMeta, mut req: http.Request, _body: http.CompletedBody) -> http.Outcome {
        ...   // as in section 1, but return .Reply(response)
    }
}
pub layer Work: http.WorkerHandler needs { Engine, http.SseHub, std.tasks.Tasks } {
    fn handle(_meta: http.RequestMeta, mut req: http.Request, _body: http.CompletedBody) -> http.Outcome { ... }
}
priv fn flusher() needs { Engine, std.tasks.Tasks } {
    loop {
        std.tasks.sleep(std.time.millis(200)) catch { std.tasks.Cancelled { .. } => break }
        Engine.flush_tick()
    }
}
priv fn serve(ip: u32, port: u16) needs { Engine, std.tasks.Tasks, std.sys.Net, std.sys.Poll, std.sys.Clock, std.sys.Signals, std.sys.Stdio, std.sys.Random } fails { std.sys.IoError, http.WorkerLimitExceeded } {
    let signals = std.sys.Signals.open([.Int, .Term])?       // open before any fork
    defer signals.close() ?? ()
    let pool = http.WorkerPool.new(http.WorkerConfig { workers: 6, offload: http.OffloadOptions { max_in_flight: 256 } })?
    defer pool.release()
    provide { http.SseHub.Memory(http.SseHubConfig {}), Api, Work, http.WorkerLane.FromPool(pool), http.Ticker.None, http.PipeLane.None } {
        let (server, handle) = http.BoundServer.bind(http.ServerConfig { addr: ip, port, config: http.Config { max_body: MAX_INGEST }, drain_ms: 1000 })?
        defer handle.release()
        scope {
            let stop = std.tasks.scope_token()
            let workers = fork { pool.run() }
            let bg = fork { flusher() }
            try { server.run_on_signals(signals)? } catch {
                std.sys.IoError { path, kind } => std.sys.Stdio.eprintln("server io: $path $kind")
                e => std.sys.Stdio.eprintln("routes: $e")
            }
            stop.cancel()          // before the joins, or shutdown waits for slow handlers
            pool.close()
            workers.join_ok()
            bg.join_ok()
        }
    }
    // final WAL flush goes here
}
pub fn main() -> u8 { provide { std.sys.Host, std.tasks.PoolTasks } { ... provide { Engine.Live(dir) } { serve(ip, port)? } ... } }
```
- Pass state layers at `main`. Only `main` and tests may provide layers that need host services. Helpers say `needs { .. }`.
- `PoolTasks`: `width()` = 8, `carrier_limit()` = 254. Parked threads (sleep, channel, mutex, poll) lend their CPU slot, so long-lived loops are cheap. `WorkerPool` allows at most 3/4 of the carriers (SOURCE).

CPU fan-out from a worker handler, 64 chunks, 2 G hash steps:

| Call | time | speedup |
|---|---|---|
| serial | 4046 ms | 1.0 |
| `std.tasks.par_map(seeds) { s => spin(n, s) }` | 713 ms | 5.7x |
| `std.tasks.par_map_dynamic(seeds, 1) { s => ... }` | 630 ms | 6.4x |

Prefer `par_map_dynamic`: 6 performance and 2 efficiency cores are uneven. Signatures: `par_map<T: ?Discard, U>(items: [T], f: |T| -> U) -> Vec<U>`, `par_map_dynamic<T: Shareable, U: Portable>(items: [T], chunk_len: u64, f)`, `par_for(items, f)`, `par_for_chunks_mut(mut items, chunk_len, |idx, mut chunk|)`, `for_n_unordered(n, max_concurrency, f)`. All need `std.tasks.Tasks`. Callbacks may use only `shareable` services.

## 5. Signals and shutdown
`BoundServer.run_on_signals(signals)` drains on INT/TERM. `Signal.Hup` triggers a route reload (SOURCE). `handle.shutdown()` does the same drain from code (SOURCE).

Measured on SIGTERM:
- New connections are refused at once.
- An in-flight worker request that finishes inside `drain_ms` gets its 200.
- SSE clients are closed at once, with reason `Shutdown`.
- A cooperative 10 s query with `drain_ms: 1000`: the process exited 0 after 1.03 s. The client connection was closed without a reply.
- **A non-cooperative handler blocks exit** until it returns (8.95 s here). `drain_ms` bounds the reactor only. Every long loop must poll cancellation (section 8).

## 6. Streaming responses
SSE for live tail:
```blood
// Exchange.handle, inline route
R_TAIL => {
    if !http.SseHub.subscribe(meta.conn_id, "tail") { return .Reply(http.Response.status(503)) }
    .Sse { head: http.ResponseHead.sse(), config: http.SseConfig { heartbeat_ms: 1000 } }
}
// Any thread, for example the ingest worker
let accepted = http.SseHub.publish("tail", http.SseFrame { event: "log", id: "$v", data })
// Exchange
fn on_close(meta: http.RequestMeta, reason: http.StreamCloseReason) { ... }
```
- `publish` wakes the reactor. It returns how many subscribers accepted the frame. It never blocks.
- Client disconnect: `on_close` fires with `PeerClosed`, and the hub drops the subscription.
- Slow client: with 16 KB frames and a client that did not read, the server closed it after 51 publishes with reason `Overflow`. Ingest was not slowed. Limits: `SseConfig.max_queue_bytes` (default 256 KiB) plus kernel buffers, and `SseHubConfig.max_pending_per_conn` (default 256 frames).
- **The client gets no "dropped" message.** Overflow just closes the socket. If `publish` returns less than `SseHub.subscriber_count(topic)`, a hub queue was full and that frame was dropped without closing (SOURCE). Count that as a live-tail drop. Clients detect gaps from event `id`.
- Filters: use one topic per subscription (topic = subscription id) and match predicates in the engine. `SseHub.push_to(conn_id, frame)` targets one client (UNVERIFIED). Default limits: 4096 topics, 64 topics per connection.

Chunked bodies: return `.Pull { head: http.ResponseHead.new(200), flight: http.FlightId.new(n) }`. The reactor then calls `fn pull(meta, flight, mut out: std.bytes.Bytes) -> http.PullStep` until `.Done`. It applies backpressure. 17 MB took 18 ms. `pull` runs on the reactor thread, so only copy bytes that are ready. Return `.Wait` when nothing is ready and call `ServerHandle.wake()` later (UNVERIFIED). A buffered worker reply is capped at 16 MiB by `WorkerConfig.max_response_bytes` (SOURCE).

## 7. Request decompression
`http` does **not** decode `Content-Encoding`. Call the codec. The last argument caps the output, which stops zip bombs.
```blood
priv fn decode_body(req: http.Request) -> Vec<u8> fails { http.Answered } {
    match req.header("content-encoding") ?? "identity" {
        "identity" | "" => req.body_bytes().to_vec()       // copies; use body_bytes() directly in the hot path
        "gzip" => std.compress.gzip.decompress(req.body_bytes(), MAX_INGEST) catch { _ => fail http.Answered { answer: http.Response.text(400, "bad gzip\n") } }
        "zstd" => std.compress.zstd.decompress(req.body_bytes(), MAX_INGEST) catch { _ => fail http.Answered { answer: http.Response.text(400, "bad zstd\n") } }
        _ => fail http.Answered { answer: http.Response.text(415, "unsupported encoding\n") }
    }
}
// caller: let body = decode_body(req) catch { http.Answered { answer } => return .Reply(answer) }
```
`gzip(1)` and `zstd(1)` output both decoded. Corrupt gzip gave 400. `decompress_into(.., mut out)` reuses a buffer.

## 8. Deadlines and cancellation
`with_timeout` is syntax, not a function in `std.tasks`. It needs `Tasks` and fails `std.tasks.Timeout`. Do not put `?` after its block.
```blood
let r: str = try {
    let v = with_timeout(std.time.millis(100)) { cancellable_scan() }
    "done $v"
} catch { std.tasks.Timeout { .. } => "timeout" }       // measured: returned at 102 ms
```
- CPU loops must poll `std.tasks.scope_cancelled()`. It takes no `needs`. Polling every 64 k steps was enough.
- Sleep, channel receive and `Net` waits stop by themselves on cancel (SOURCE).
- **Client disconnect does not cancel a worker.** After curl gave up, the handler kept using 98% of a core. `on_close` only fired once the worker finished. Always set a server-side deadline.
- Explicit cancel works: keep `Mutex<Map<u64, bool>>` in `Engine`, let `DELETE /cq/{id}` run inline and set the flag, and let the query loop poll it. The query stopped and returned 499 right after the cancel.
- `std.tasks.CancelSource` (`new`, `share`, `cancel`, `is_cancelled`, `close`) is linear, so it cannot be a `Map` value.

## 9. gRPC over h2c
**`grpc.serve_unary_reactor`, `grpc.serve_reactor` and `grpc.ServerConnection` are not usable for us.** They call a `trait` handler. Two compiler rules block access to engine state:
- `old_syntax: impl method cannot declare needs; traits are strictly pure`.
- `type_argument: grpc.serve_unary_reactor requires Discard on type argument 1`, if the handler holds a `Sink`, `Channel` or `Shared`.

Works: own accept loop, `http.H2Socket` in buffered mode, and the `grpc` helpers. This needs direct deps on `http`, `grpc` and `tls`.
```blood
priv fn h2_config() -> http.H2Config {
    http.H2Config { max_body: MAX_MSG + 5, max_buffered: 2 * MAX_MSG, initial_stream_window: 8_388_608, connection_window: 16_777_216 }
}
priv fn unary(m: http.H2Message) -> Vec<u8> needs { Store } fails { grpc.Status } {
    let head = grpc.parse_request_headers(m.headers)?          // .path, .encoding, .timeout_ns, .metadata
    let limits = grpc.EnvelopeLimits { max_recv_message_bytes: MAX_MSG }      // default 4 MiB
    let d = grpc.Deframer.new(head.encoding, limits)           // decodes gzip/deflate/zstd
    let msgs: Vec<Vec<u8>> = []
    d.feed(m.body, mut msgs)?
    d.finish()?
    if msgs.len() != 1 { fail grpc.Status.invalid_argument("expected one message") }
    let reply = call(head.path, msgs[0])?                      // match on "/opentelemetry.proto.collector.logs.v1.LogsService/Export"
    grpc.frame_message(reply, .Identity, limits)?              // empty Vec = OK with no partial success
}
priv fn answer(m: http.H2Message) -> http.H2Message needs { Store } {
    try {
        let body = unary(m)?
        http.H2Message { headers: grpc.response_headers(.Identity, grpc.Metadata.new()), body, trailers: grpc.response_trailers(grpc.Status.ok(), grpc.Metadata.new()) }
    } catch { st => http.H2Message { headers: grpc.trailers_only_headers(st, grpc.Metadata.new()) } }
}
priv fn conn_loop(mut s: http.H2Socket) needs { Store, std.sys.Net, std.sys.Poll, std.sys.Clock, tls.Tls } fails { http.FetchError, http.H2Error } {
    while !std.tasks.scope_cancelled() {
        let ev = s.next(std.sys.Clock.now() + 3_600_000_000_000)? ?? return
        match ev {
            .Message { stream, message } => s.respond(stream, answer(message))?
            .GoAway { .. } => return
            _ => ()
        }
    }
}
```
- Accept task: `std.sys.Net.accept(l)?` then `ch.send(move fd)`. N forked workers do `ch.recv()`, `http.H2Socket.accept(move fd, h2_config())?`, `defer s.close()`, `conn_loop`. An `Fd` cannot be moved into a `fork`, so it goes through a `Channel<std.os.Fd>`.
- One connection holds one worker thread, so N is the connection limit. 16 was used. OTel collectors keep few connections.
- One connection handles calls in order. An fsync inside `answer` stalls that connection.
- Tested with curl h2c: logs and trace `Export` OK, gzip message OK, 8 MB message OK, `ResourceExhausted` (8) OK, unknown method gives 12, SIGTERM exits 0.
- Throughput: small messages, 8 connections x 8 streams: 209 k req/s, p99 0.6 ms. 1 MB messages, 8 connections: 1390 req/s (~1.4 GB/s), p99 8 ms.
- UNVERIFIED: a real OTel SDK or collector as the client, `grpc-timeout` enforcement, and gRPC and HTTP in one process.

## 10. CLI and metrics
`cli` is built in. `blood pkg add cli` fails with `'cli' is reserved`.
```blood
@derive(cli.Command)
pub struct Opts {
    @cli.Command(help: "Data directory", default: "./data")
    data_dir: str,                                   // --data-dir
    @cli.Command(help: "host:port", default: "127.0.0.1:8080")
    listen: str,
    @cli.Command(help: "Memory ceiling in bytes", default: "4294967296")
    max_memory_bytes: u64,                           // --max-memory-bytes N or =N
    @cli.Command(help: "Optional quota")
    max_disk_bytes: Option<u64>,
    @cli.Command(help: "Print and exit")
    dry_run: bool,
}
let o = cli.parse<Opts>(std.os.args())?              // catch { u => cli.report(u) }: --help exits 0, bad flag exits 2
```
`cli` does not parse `host:port`. Split it by hand. The usage line shows the struct name (`opts`).

Metrics (`blood pkg add metrics`, no caps or grants):
```blood
pub struct Meters { reg: metrics.Registry, rows: metrics.Counter, rss: metrics.Gauge, lat: metrics.Histogram }  // not `linear struct`
let reg = metrics.Registry.with_prefix("olly")?
let rows = reg.counter("ingest_rows_total", "Rows accepted")?
let lat = reg.histogram("append_seconds", "Append latency", [0.0001, 0.001, 0.01])?
rows.inc()                                           // lock-free, no `mut`; also lat.observe(x), rss.set(n)
http.Response.bytes(200, std.bytes.of_str(reg.export_prometheus())).with_content_type(metrics.CONTENT_TYPE_PROMETHEUS)
```
Call `.close()` on every handle and on the registry. `reg.counter_vec(name, help, ["signal"])` gives labels (UNVERIFIED).

## 11. Memory
- `std.perf.rss_bytes() -> Option<u64>` and `peak_rss_bytes()` work.
- **Pitfall:** calling `rss_bytes()` inside a layer op (directly or through a helper) fails at `main` with `service_wiring: package does not declare capabilities .Ffi, .Unsafe`. Fix: call it from a plain function such as the flusher loop, and pass the number in: `Engine.set_rss(std.perf.rss_bytes() ?? 0)`.
- `heap_allocs()` and `heap_bytes()` are cumulative and per thread. They are not live bytes. There is no "live heap bytes" API here. Enforce `--max-memory-bytes` with our own byte counters, and use RSS as a check.
- RSS after load: 3.5 MB after the GET run, 55 MB after 1 MB POSTs at c=16. An earlier server that had taken a 64 MB body and had run `/par` held 130 to 200 MB.
- The reactor buffers bodies before admission. The worst case is `max_conns` x `max_body`. Use `check_head` and a lower `max_conns`.

## 12. Compiler errors and fixes
| Error | Fix |
|---|---|
| `service_wiring: this call needs http.Ticker` | Default layers are auto-wired only in `main`. Provide `http.Ticker.None` and `http.PipeLane.None` |
| `type_mismatch: try wraps exactly one failure` | The call has 2 failure types. Use `try { f()? } catch { A {..} => .., e => .. }` |
| `unsupported_pattern: a bare http.RouteConflict is no variant` | It is an enum. Name a variant, or use a last arm `e => ...` |
| `linear_not_consumed` around `provide` or `?` | Something fallible runs while a linear value is live. Create the value later, `defer` its release, or make the call infallible (`eprintln`, not `write_out(..)?`) |
| `linear_not_consumed: ... defer written after a fallible let step` | In a layer, write `defer` straight after each linear `let` |
| `layer_step: a layer let step must be ... one direct fn call` | No method calls in layer `let`s. Wrap them in a helper `fn` |
| `trait_impl: no from_millis for Duration` | `std.time.millis(200)`, `seconds(2)`, `nanos(500)` |

Test-script trap: the first run of a new binary on macOS can take over 0.4 s to start listening. Poll the port instead of sleeping.
