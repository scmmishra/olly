# ClickHouse against Olly Engine

This folder runs ClickHouse on the same generated data and the same 18 queries as `bench/run.py` runs Olly Engine. Then it compares the two results against Gate 3 of `SPEC.md`.

## Files

| File | What it does |
|---|---|
| `clickhouse_vm.sh` | Installs everything on a fresh Ubuntu machine and runs the benchmark |
| `olly_vm.sh` | The same for Olly Engine. It runs `bench/run.py` |
| `ch_run.py` | The ClickHouse benchmark. Writes `results/<name>.json`, `.md` and `.schema.sql` |
| `equivalence.py` | Checks that ClickHouse and Olly give the same answers |
| `compare.py` | Writes `results/<name>-comparison.md` from one Olly result and one ClickHouse result |
| `chlib.py` | Shared code: HTTP, staging of the data, the SQL of each query |
| `clickhouse-config.xml` | The ClickHouse server settings that differ from the package |
| `otel-collector.yaml` | The collector pipeline |

## How to run

Run the scripts as root on a machine that has no other job. `clickhouse_vm.sh` drops the ClickHouse databases `otel`, `otel_collector` and `stage`.

```sh
# The same values on both VMs
export LOG_ROWS=100000000 SPAN_ROWS=20000000 BACKGROUND_ROWS_PER_SEC=100000
export START_TS=$(( ($(date +%s) - 600 - 3 * 86400) * 1000000000 ))   # run this once, and copy the number to the other VM

# ClickHouse, on one VM
NAME=clickhouse-100m engine/benchmark/clickhouse_vm.sh

# Olly, on another VM of the same type
NAME=olly-100m engine/benchmark/olly_vm.sh

# The comparison, anywhere
engine/benchmark/compare.py olly-100m.json clickhouse-100m.json --name 100m --olly-machine "..." --clickhouse-machine "..."
```

- `START_TS` sets the start of the data. With the same value the rows are identical in both engines. Without it the data end 10 minutes before the run, so the wall clock times of the rows differ.
- `BACKGROUND_ROWS_PER_SEC` sets the logs per second that arrive during the phase under load. Without it each engine gets half of its own peak rate. Then the two rates differ, and `compare.py` says so.

Both VM scripts use the engine folder they lie in, if there is one. It does not need git. To test changes that are not pushed, copy the `engine/` folder without `build/` to the VM and run the script there. A script alone clones `OLLY_REF` from GitHub.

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
5. **Cold.** Three rounds. Each round stops the server, drops the page cache, starts the server and runs every query once, with the same parameters. The reports show the median, and also the first round. The first query after a start pays one-off costs.
6. **Hot.** Every query runs 30 times with different parameters, on one connection.
7. **Under load.** Every query runs 10 times while logs arrive at a fixed rate.

`bench/run.py` measures the cold, hot and under load states of Olly in the same way.

**The queries read the same rows in every state.** The logs of the background load have the current time. That is after the time range of the queries, which ends before the load starts. After each state both runners count the rows in the queried range and report a problem if the number is wrong. The reports show the rows that each engine held.

**Every query has a time limit of 60 seconds.** A timeout counts as an error, and in the latencies it counts as 60 seconds. The report lists it. The ClickHouse runner cancels the query and waits until it has stopped. A form that timed out 3 times in a state does not run again in that state. The report names the runs that were left out.

RSS and CPU come from `/proc`, once per second. Latency is the HTTP round trip with the whole answer read. p50 and p95 use the nearest rank, as `ollybench` does.

### How the data get into ClickHouse

`ollybench load` posts OTLP/JSON to ClickHouse itself. A predefined HTTP handler in `clickhouse-config.xml` parses it into a plain staging table. The staging table is written to Native files. This step is not measured. There is no adapter process, so there is none that could be the bottleneck of the measured insert.

`equivalence.py` checks that the direct path and the collector store the same rows in every column.

### How the queries are made

`ch_run.py` starts `ollybench query` against a small server that only records the requests. So the parameters are exactly those of the Olly benchmark. `chlib.py` turns each recorded request into SQL.

Two queries have two reasonable forms in SQL, and which one is faster depends on the data and the state:

| Query | Forms |
|---|---|
| `count_common_substring` | The text index on `lower(Body)`, or a plain scan (`use_skip_indexes = 0`). At 100M rows the index needed more than 160 s for one of the needles |
| `substring_in_token_newest_100` | `Body ILIKE`, which scans from the newest row, or the text index on `lower(Body)` |

The runner measures both forms in every state (`FORMS` in `chlib.py`). In the cold state each form has a restart of its own. `compare.py` uses the form with the better p95 in each state, or the better median when cold, and says which one it used.

## How the comparison judges

`compare.py` judges each Gate 3 item in each state: cold, hot and under load. An item passes when every one of its queries reaches the target. Hot and under load use the p95. Cold uses the median of the rounds. The table also shows the geometric mean of the ratios, the lowest ratio and the number of queries that pass.

It also compares the mean number of results of every query in every state, and lists the pairs that differ.

## Schema and settings

- The collector's ClickHouse exporter creates the tables. We do not change them. This version of the exporter creates 8 text indexes on the log table, one of them on `lower(Body)`.
- The query settings are the defaults, except for the time limit. The query cache is off, which is the default. The query condition cache is on, which is also the default. It helps ClickHouse when a condition repeats.
- `clickhouse-config.xml` lowers the log level and turns off `trace_log`, `text_log` and `processors_profile_log`. With the package's settings the server used more CPU, and a stop took minutes.

## Known differences in fairness

In favour of Olly, or against ClickHouse:

- Olly accepts OTLP itself. ClickHouse needs a collector, and the collector shares the 4 cores.
- The collector path loads only a sample of the rows, so it has little time to warm up and little to merge.
- `spans_by_trace_id` uses the lookup table, as the exporter's README shows. In one test at 10M logs, the text index alone was about 20% faster.
- The p99 of span durations uses `quantileTDigest`, because it stays within 1% as Olly must. The plain `quantile` was about 30% faster, and up to 4% off.
- The latency of ClickHouse is measured by a Python client. The one of Olly is measured by a compiled client. The Python client adds a part of a millisecond.

In favour of ClickHouse:

- The rows for direct insert are converted to ClickHouse's own format before the measurement. Olly has to decode OTLP during the measurement.
- In the Olly run, the load generator makes the rows during the load and uses a part of the 4 cores. The client of the direct insert only sends files.
- The background load arrives in inserts of about 100,000 rows. Olly gets batches of 5,000 rows.
- The background rows are ready-made Native files. In the Olly run `ollybench` makes them during the queries and uses a part of the 4 cores.
- `compare.py` picks the faster form of two queries afterwards. An operator has to know which one to write.
- In the hot and under load states the second form of a query runs after the first, with the same parameters. It may find data in the caches.

Neither:

- The two engines ran on two VMs of the same type. Two VMs can differ in speed.
- Under load no query reads the rows that have just arrived. The phase measures how much the ingest slows down queries on older rows. It does not measure queries on fresh rows.
- A fast engine finishes the phase in seconds, so it may contain no flush or merge. For a longer phase, give both VM scripts the same `RUN_ARGS="--load-runs 30"`.
- The phase under load lasts as long as its queries take. A slower engine gets more background rows in total. They are outside the queried range, but the engine has to store and merge them.
- The background load of ClickHouse repeats 60 seconds of generated logs with later timestamps. That of Olly does not repeat.
- Cold means that the page cache was dropped and the server was restarted. Three rounds say little about the spread.
- ClickHouse writes its own system tables to the same disk. They are not in the disk numbers.
- `trace_endpoint` is one HTTP request in both engines. For ClickHouse it is a `UNION ALL` of a span query and a log query.
- Distinct counts and the p99 are estimates in both engines. The equivalence check allows 4% and 2%.
