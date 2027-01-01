<p align="center">
  <img src="assets/logo.svg" alt="Olly logo" width="96" height="96">
</p>

<h1 align="center">Olly</h1>

<p align="center">Dead servers tell tales.</p>

Olly is a logging engine and app. It stores logs and traces on one machine and finds the line you need in milliseconds. It is one binary with one data directory, and it takes OpenTelemetry data over HTTP.

The [engine](engine) works today. The app is a [mock](mocks) for now.

## Run it

You need Blood 0.0.28.

```sh
cd engine
blood build --release -o olly
./olly --data-dir ./olly-data
```

Then point an OTLP/HTTP exporter at `http://127.0.0.1:4318`. The server has no authentication and no TLS.

## Speed

On 100M logs and 100M spans, Olly was faster than a tuned ClickHouse on all 18 benchmark queries. The data is synthetic. The [report](engine/benchmark/REPORT.md) has the numbers, the method and the limits.

## More

- [Engine guide](engine/README.md)
- [API](engine/docs/API.md)
- [olly.shivam.dev](https://olly.shivam.dev)

## License

Copyright 2026 Shivam Mishra. Licensed under the [Apache License 2.0](LICENSE).
