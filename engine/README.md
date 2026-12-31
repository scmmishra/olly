# Olly Engine

Olly Engine stores logs and traces on one machine and answers queries over them. It is one binary with one data directory. It needs no other service.

It accepts OTLP/HTTP and NDJSON. It serves queries, trace lookups and a live stream of new rows over HTTP. A Blood program can also embed it as a library.

It is written in Blood. The code was built with Blood 0.0.28.

## Build

```sh
blood build -o olly
```

`blood build --release -o olly` selects a release build. `blood build -h` lists all options.

## Run

```sh
./olly --data-dir ./olly-data
```

The server listens on `127.0.0.1:4318`. It creates the directory if it is missing. Stop it with Ctrl-C or SIGTERM.

`./olly --help` lists the flags. The server has no authentication and no TLS.

## Quick start

Start the server as above. Then use a second terminal.

1. Check that the server is up:

   ```sh
   curl -s http://127.0.0.1:4318/healthz
   ```

2. Open a live stream of new logs in the background:

   ```sh
   curl -sN http://127.0.0.1:4318/tail -d '{"signal":"logs"}' &
   ```

3. Store two log lines. The stream prints them:

   ```sh
   printf '%s\n' '{"message":"payment failed for user_42","level":"error","service":"api"}' '{"message":"request done","level":"info","service":"web"}' | curl -s http://127.0.0.1:4318/v1/ndjson --data-binary @-
   ```

4. Query them back:

   ```sh
   curl -s http://127.0.0.1:4318/query -d '{"signal":"logs","filter":{"icontains":["body","PAYMENT"]}}'
   ```

5. Count rows per service:

   ```sh
   curl -s http://127.0.0.1:4318/query -d '{"signal":"logs","group_by":["service"],"aggs":[{"fn":"count"}]}'
   ```

To send OpenTelemetry data, point an OTLP/HTTP exporter at `http://127.0.0.1:4318`. OTLP/gRPC is not supported.

## Test

```sh
blood check
blood test --timeout 300
```

`--timeout` is in seconds. One crash test in `store/` can pass the default limit of 30 seconds.

To run one folder, name it: `blood test server`. `--release` runs the tests in a release build.

To test the binary itself, run `scripts/smoke.sh ./olly`. It needs `curl` and `python3`.

## Documents

| File | Content |
|---|---|
| [SPEC.md](SPEC.md) | Requirements and acceptance gates |
| [docs/API.md](docs/API.md) | Flags, HTTP API, query language, guarantees, library API and known gaps |
| [docs/SEMANTICS.md](docs/SEMANTICS.md) | Exact meaning of queries |
| [docs/PLAN.md](docs/PLAN.md) | Architecture and design decisions |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | Benchmark results. Not written yet. |
