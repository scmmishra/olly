# ClickHouse against Olly Engine

This folder runs ClickHouse on the same generated data and the same 18 queries as `bench/run.py` runs Olly Engine. Then it compares the two results against Gate 3 of `SPEC.md`.

## Files

| File | What it does |
|---|---|
| `clickhouse_vm.sh` | Installs everything on a fresh Ubuntu machine and runs the benchmark |
| `ch_run.py` | The benchmark. Writes `results/<name>.json`, `.md` and `.schema.sql` |
| `equivalence.py` | Checks that ClickHouse and Olly give the same answers |
| `compare.py` | Writes `results/<name>-comparison.md` from one Olly result and one ClickHouse result |
| `chlib.py` | Shared code: HTTP, staging of the data, the SQL of each query |
| `clickhouse-config.xml` | The ClickHouse server settings that differ from the package |
| `otel-collector.yaml` | The collector pipeline |

## How to run

Run the scripts as root on a machine that has no other job. `clickhouse_vm.sh` drops the ClickHouse databases `otel`, `otel_collector` and `stage`.

```sh
# ClickHouse, 100M logs and 20M spans, on one VM
NAME=clickhouse-100m LOG_ROWS=100000000 SPAN_ROWS=20000000 engine/benchmark/clickhouse_vm.sh

# Olly, on another VM of the same type
NAME=olly-100m LOG_ROWS=100000000 SPAN_ROWS=20000000 engine/benchmark/olly_vm.sh

# The comparison, anywhere
engine/benchmark/compare.py olly-100m.json clickhouse-100m.json --name 100m --olly-machine "..." --clickhouse-machine "..."
```

`START_TS` sets the start of the data. If the Olly run came first, set `START_TS` to `config.start_ts` of its JSON. Then the rows are identical in both engines. Without it only the wall clock times of the rows differ.

`EQUIVALENCE=1` runs the equivalence check first, on 1M logs and 200k spans. By hand, in `engine/`:

```sh
benchmark/equivalence.py --server build/olly --tool build/ollybench
```

The other settings are at the top of `clickhouse_vm.sh`. Results go to `$OLLY_WORK/results`.

## What is measured

1. **OTLP through the collector.** `ollybench load` sends 5% of the rows as OTLP/protobuf to the OpenTelemetry Collector, which writes to ClickHouse. The time runs from the first request until ClickHouse holds every row. The CPU is that of the collector and ClickHouse, with the merges after.
2. **Direct insert.** All rows, as LZ4 files in the Native format, over HTTP. 500,000 rows per insert and 4 connections were the fastest of the sizes we tried on 4 cores.
3. **Merges.** The run waits until no merge has run for 10 seconds. It does not use `OPTIMIZE FINAL`.
4. **Disk.** Bytes of the active parts, per table.
5. **Cold.** ClickHouse is stopped, the page cache is dropped, ClickHouse is started, and every query runs once.
6. **Hot.** Every query runs 30 times with different parameters, on one connection.
7. **Under load.** Every query runs 10 times while logs arrive at half the measured direct insert rate.

RSS and CPU come from `/proc`, once per second. Latency is the HTTP round trip with the whole answer read. p50 and p95 use the nearest rank, as `ollybench` does.

### How the data get into ClickHouse

`ollybench load` posts OTLP/JSON to ClickHouse itself. A predefined HTTP handler in `clickhouse-config.xml` parses it into a plain staging table. The staging table is written to Native files. This step is not measured. There is no adapter process, so there is none that could be the bottleneck of the measured insert.

`equivalence.py` checks that the direct path and the collector store the same rows in every column.

### How the queries are made

`ch_run.py` starts `ollybench query` against a small server that only records the requests. So the parameters are exactly those of the Olly benchmark. `chlib.py` turns each recorded request into SQL.

## Schema and settings

- The collector's ClickHouse exporter creates the tables. We do not change them. This version of the exporter creates 8 text indexes on the log table, one of them on `lower(Body)`.
- The query settings are the defaults. The query cache is off, which is the default. The query condition cache is on, which is also the default. It helps ClickHouse when a condition repeats.
- `clickhouse-config.xml` lowers the log level and turns off `trace_log`, `text_log` and `processors_profile_log`. With the package's settings the server used more CPU, and a stop took minutes.

## Known differences in fairness

In favour of Olly, or against ClickHouse:

- Olly accepts OTLP itself. ClickHouse needs a collector, and the collector shares the 4 cores.
- The collector path loads only a sample of the rows, so it has little time to warm up and little to merge.
- The phase under load lasts as long as its queries take, and logs arrive all the time. ClickHouse takes longer, so its later queries read more rows. In the 10M run the phase added 33M logs to ClickHouse and 4.7M to Olly. The hot times compare equal data.
- `spans_by_trace_id` uses the lookup table, as the exporter's README shows. In one test at 10M logs, the text index alone was about 20% faster.
- `substring_in_token_newest_100` uses `Body ILIKE`, which scans from the newest row. At 10M rows this was about 5 times faster than the indexed `lower(Body) LIKE` on an idle server. Under load the indexed form had a better p95.
- The p99 of span durations uses `quantileTDigest`, because it stays within 1% as Olly must. The plain `quantile` was about 30% faster, and up to 4% off.
- The latency of ClickHouse is measured by a Python client. The one of Olly is measured by a compiled client. The Python client adds a part of a millisecond.

In favour of ClickHouse:

- The rows for direct insert are converted to ClickHouse's own format before the measurement. Olly has to decode OTLP during the measurement.
- In the Olly run, the load generator makes the rows during the load and uses a part of the 4 cores. The client of the direct insert only sends files.
- The background load arrives in inserts of 100,000 rows. Olly gets batches of 5,000 rows.

Neither:

- The two engines ran on two VMs of the same type. Two VMs can differ in speed.
- Each engine gets a background load of half its own peak rate, as Gate 3 says. So the rates differ, and the tables grow at different speeds during that phase.
- The background load repeats 60 seconds of generated logs with later timestamps.
- Cold means that the page cache was dropped and the server was restarted. One run per query says little about its spread.
- ClickHouse writes its own system tables to the same disk. They are not in the disk numbers.
- `trace_endpoint` is one HTTP request in both engines. For ClickHouse it is a `UNION ALL` of a span query and a log query.
- Distinct counts and the p99 are estimates in both engines. The equivalence check allows 4% and 2%.
