# Olly Engine against ClickHouse: 100M logs and 100M spans

Third run, on 2027-01-01 (UTC 2026-12-31). The result files are in `results/` (`*-ccx23-100m-run3*`). `README.md` describes the harness and how to run it again.

## Result

Olly Engine is faster than a tuned ClickHouse on most queries, loads about twice as fast and uses 44% of the disk. It does not meet Gate 3 of `SPEC.md` as the harness scores it: two of seven items pass against the tuned profile.

Against the tuned ClickHouse, at p95:

| | Olly is faster on | Geometric mean |
|---|---|---|
| Hot | 16 of 18 queries | 5.0x |
| Cold | 17 of 18 | 11.3x |
| Under ingest, 115,000 logs/s | 17 of 18, one equal | 7.3x |
| Under ingest, half of each engine's own peak | 15 of 18, one equal | 6.5x |

Against ClickHouse with the stock OpenTelemetry schema the hot geometric mean is 10.0x.

**These numbers hold for the standard corpus, which has 62 message shapes.** On a harder corpus with thousands of shapes, run at 10M rows, the hot geometric mean against the tuned ClickHouse is 1.1x, Olly's token searches are about 100x slower than ClickHouse's, and its logs take 74% of ClickHouse's disk. See "A harder corpus".

### Gate 3

The rule is strict: every query of an item must reach the target at p95 in every state that counts for it.

| Item | Target | Against tuned | Against stock |
|---|---|---|---|
| 3A ingest | 1.2x a direct insert, 2.5x the collector path | **pass**: 2.35x logs, 1.98x spans, 6.0x and 8.3x collector | **pass**: 3.1x and 4.4x |
| 3B disk | at most 50% | **pass**: 39% for logs, 44% with spans | **pass**: 34% |
| 3C recent triage | 10x faster | fail: 8 of 15, lowest 4.2x | fail: 8 of 15, lowest 4.7x |
| 3D full-text search | 3x faster | fail: 8 of 15, lowest 0.79x | fail: 9 of 15, lowest 0.65x |
| 3E trace lookup | 5x faster, Olly under 20 ms | fail: 2 of 6, lowest 3.4x | fail: 5 of 6 |
| 3F aggregation | at least 0.85x | fail: 17 of 18, lowest 0.77x | **pass**: 18 of 18 |
| 3G memory under ingest | at most 50% | fail: 71% | fail: 53% and 58% |

The full tables are in `results/ccx23-100m-run3-tuned-comparison.md`, `-stock-comparison.md` and `-summary.md`.

## Setup

| | |
|---|---|
| Machines | Hetzner CCX23 in Helsinki: 4 dedicated vCPUs (AMD EPYC-Milan), 15.2 GB, 150 GB local disk, Ubuntu 24.04 |
| Olly Engine | commit `56803a1`, Blood 0.0.28 |
| ClickHouse | 26.12.13.5, OpenTelemetry Collector 0.167.0 |
| Data | 100,000,000 log lines and 100,000,000 spans over 3 days, seed 1, corpus `standard`. Identical rows in all three runs |

Olly and the stock ClickHouse ran on one machine, one after the other. The tuned ClickHouse ran on a second machine of the same type.

**Two ClickHouse profiles.**
- `stock`: the tables the collector's ClickHouse exporter creates, unchanged.
- `tuned`: the same columns with map attributes, ids stored in binary, spans sorted by trace id, a bloom filter for trace ids on logs, a projection that keeps counts by service, severity and minute, and only the secondary indexes that help. It is faster than stock on most queries, smaller and quicker to load. `tuned-schema.sql` and the README list every choice and what was tried and left out.

**Same questions, same answers.** The SQL of each query is built from the requests the Olly tool sends. `equivalence.py` loads 1M logs and 200k spans into both engines and compares every answer: 18 of 18 agree on both profiles (`results/equivalence-*.md`). One SQL form per query was fixed before the run.

**States.**
- Cold: for each sample the server is stopped, the page cache dropped, the server started, and one query run. 10 samples per query. The p95 of 10 is the slowest.
- Hot: 5 warm-up rounds, then 30 rounds of all queries.
- Under ingest: 30 rounds on a fixed schedule, one every 20 s, while logs arrive. Once at 115,000 logs/s for every engine, and once at half of each engine's own measured peak (Olly 377,060, tuned 160,757, stock 121,209). New rows have later timestamps than the queried range and land in a later partition, so every engine answers from the same 100M + 100M rows. Each phase starts from the loaded state.

## Ingest, disk and memory

| | Olly | ClickHouse tuned | ClickHouse stock |
|---|---|---|---|
| Logs, rows/s | 725,116 | 309,150 | 233,096 |
| Spans, rows/s | 1,051,139 | 530,616 | 238,472 |
| Logs through the collector, rows/s | takes OTLP itself | not possible | 121,323 |
| CPU per log row | 4.7 us | 13.2 us | 17.3 us |
| Time to flush and merge after the load | 3 to 4 s | 35 to 40 s | 37 to 40 s |
| Bytes per row, logs | 34.1 | 87.9 | 100.7 |
| Bytes per row, spans | 30.6 | 58.5 | 92.3 |
| Bytes per row, both | 32.3 | 73.2 | 96.5 |
| Highest RSS while loading logs | 1.0 GB | 6.1 GB | 7.6 GB |
| Highest RSS under ingest, common rate | 1.44 GB | 2.02 GB | 2.70 GB |
| Highest RSS under ingest, half of own peak | 1.78 GB | 2.52 GB | 3.08 GB |

- Olly's spans alone are 52% of the tuned ClickHouse's. The spec names logs for this item, so it passes, but spans are over the line.
- Olly syncs its log before it acknowledges a batch. ClickHouse does not sync an insert, which is its default. Its direct insert also gets ready-made Native files. Both favour ClickHouse.

## Queries

All times are p95 in ms. "Olly against tuned" compares the first and the third number.

### Hot

| Query | Olly | Stock | Tuned | Olly against tuned |
|---|---|---|---|---|
| `service_newest_100` | 1.7 | 23.2 | 20.3 | 11.7x faster |
| `service_errors_newest_100` | 6.0 | 28.0 | 26.6 | 4.4x faster |
| `service_30m_newest_100` | 3.1 | 14.7 | 17.2 | 5.5x faster |
| `pod_newest_100` | 2.9 | 20.7 | 20.2 | 6.9x faster |
| `rare_attribute_newest_100` | 11.7 | 165.5 | 131.1 | 11.2x faster |
| `substring_in_token_newest_100` | 2.6 | 96.6 | 65.9 | 25.1x faster |
| `rare_phrase` | 229.8 | 194.2 | 142.0 | 1.6x slower |
| `rare_token` | 64.7 | 201.7 | 154.3 | 2.4x faster |
| `request_id` | 50.1 | 34.8 | 31.9 | 1.6x slower |
| `count_common_substring` | 916.8 | 5,245 | 5,204 | 5.7x faster |
| `spans_by_trace_id` | 4.1 | 35.7 | 17.5 | 4.2x faster |
| `trace_endpoint` | 4.4 | 49.1 | 24.3 | 5.5x faster |
| `count_by_service_minute_1h` | 1.1 | 23.2 | 25.5 | 22.6x faster |
| `count_by_service_minute_all` | 23.6 | 1,143 | 55.3 | 2.3x faster |
| `count_by_severity` | 7.3 | 685.4 | 20.8 | 2.8x faster |
| `span_duration_by_service` | 247.1 | 859.7 | 1,009 | 4.1x faster |
| `distinct_users_by_service` | 112.6 | 4,306 | 4,473 | 39.7x faster |
| `error_count_by_service` | 7.1 | 543.1 | 17.4 | 2.4x faster |

### Cold, the slowest of 10

| Query | Olly | Stock | Tuned | Olly against tuned |
|---|---|---|---|---|
| `service_newest_100` | 3.6 | 203.4 | 233.3 | 64.6x faster |
| `service_errors_newest_100` | 12.7 | 201.5 | 223.8 | 17.6x faster |
| `service_30m_newest_100` | 4.1 | 172.3 | 150.6 | 36.4x faster |
| `pod_newest_100` | 6.4 | 204.3 | 228.8 | 35.8x faster |
| `rare_attribute_newest_100` | 17.8 | 385.0 | 375.2 | 21.1x faster |
| `substring_in_token_newest_100` | 10.4 | 286.7 | 283.5 | 27.2x faster |
| `rare_phrase` | 472.3 | 520.2 | 526.4 | 1.1x faster |
| `rare_token` | 327.8 | 543.3 | 542.4 | 1.7x faster |
| `request_id` | 294.8 | 190.8 | 239.4 | 1.2x slower |
| `count_common_substring` | 1,693 | 6,710 | 6,918 | 4.1x faster |
| `spans_by_trace_id` | 31.7 | 223.4 | 183.2 | 5.8x faster |
| `trace_endpoint` | 29.0 | 233.0 | 239.2 | 8.2x faster |
| `count_by_service_minute_1h` | 1.8 | 204.2 | 205.3 | 115.4x faster |
| `count_by_service_minute_all` | 44.8 | 1,406 | 256.7 | 5.7x faster |
| `count_by_severity` | 7.1 | 1,011 | 212.8 | 30.1x faster |
| `span_duration_by_service` | 476.3 | 1,301 | 1,506 | 3.2x faster |
| `distinct_users_by_service` | 304.9 | 5,038 | 5,173 | 17.0x faster |
| `error_count_by_service` | 7.0 | 757.3 | 219.6 | 31.6x faster |

ClickHouse needs about 170 to 230 ms for any first query after a restart, whatever the query. Olly is ready in 0.35 s and answers a simple query in a few ms. That floor explains the large cold ratios on simple queries. It says more about a restart than about reading cold data.

### Under ingest at 115,000 logs/s

| Query | Olly | Stock | Tuned | Olly against tuned |
|---|---|---|---|---|
| `service_newest_100` | 3.2 | 86.3 | 51.2 | 15.9x faster |
| `service_errors_newest_100` | 14.0 | 96.0 | 59.0 | 4.2x faster |
| `service_30m_newest_100` | 3.7 | 29.0 | 21.9 | 5.9x faster |
| `pod_newest_100` | 10.3 | 135.6 | 139.8 | 13.6x faster |
| `rare_attribute_newest_100` | 19.6 | 3,600 | 1,526 | 77.9x faster |
| `substring_in_token_newest_100` | 4.0 | 1,092 | 93.5 | 23.3x faster |
| `rare_phrase` | 246.8 | 887.8 | 268.2 | 1.1x faster |
| `rare_token` | 104.6 | 802.9 | 349.1 | 3.3x faster |
| `request_id` | 69.2 | 115.7 | 70.8 | equal |
| `count_common_substring` | 1,256 | 23,741 | 13,124 | 10.4x faster |
| `spans_by_trace_id` | 9.4 | 180.5 | 44.7 | 4.7x faster |
| `trace_endpoint` | 10.8 | 200.0 | 99.5 | 9.2x faster |
| `count_by_service_minute_1h` | 1.5 | 165.6 | 128.3 | 84.5x faster |
| `count_by_service_minute_all` | 92.2 | 5,839 | 149.7 | 1.6x faster |
| `count_by_severity` | 28.9 | 3,823 | 57.5 | 2.0x faster |
| `span_duration_by_service` | 383.7 | 4,461 | 3,884 | 10.1x faster |
| `distinct_users_by_service` | 282.2 | 19,309 | 15,338 | 54.3x faster |
| `error_count_by_service` | 27.3 | 2,747 | 35.6 | 1.3x faster |

The table at half of each engine's own peak is in the summary file. There Olly ingests 377,060 logs/s and the tuned ClickHouse 160,757, and Olly is slower on `request_id` (188 against 149 ms) and on `error_count_by_service` (75 against 58 ms).

## Where Olly is weak

- **`request_id`: ClickHouse wins** cold (239 against 295 ms) and hot (32 against 50 ms). It is a whole-token search. ClickHouse's text index finds the token directly. Olly reads its text index from disk first when cold, and checks more row groups than it needs when hot.
- **`rare_phrase`: ClickHouse wins the hot p95** (142 against 230 ms). Olly wins the p50 (63 against 132 ms), so Olly has a slow tail on some phrases.
- **Every cold search costs Olly about 300 ms or more**, against 36 to 65 ms hot.
- **Trace lookup against a trace-sorted ClickHouse is 4.2x, not 5x.** Cold, Olly needs about 30 ms with 100M spans, which is over the 20 ms limit of the gate.
- **Memory under ingest is 71% of the tuned ClickHouse**, not 50%.
- **Counts are only 2x to 3x faster** than a ClickHouse that also keeps counts, and under heavy ingest one of them is slower.
- **Triage is 4x to 12x hot**, under the 10x target on three of five queries.
- **`count_common_substring` takes 0.9 s hot and 1.7 s cold.** ClickHouse takes 5 to 7 s.

## How the method changed

This is the third run. The first two are in `results/run1` and `results/run2`, and their numbers should not be compared with these.

| Run | Harness | Headline | Problem |
|---|---|---|---|
| 1 | stock schema, 20M spans, one cold run, queries under ingest read new rows | 10.6x hot | ClickHouse's phase under ingest ran for two hours and was stopped. The slower engine read a larger table |
| 2 | new rows outside the queried range, a common rate, 3 cold rounds | 12.8x hot | still the stock schema only, and cold samples shared a restart |
| 3 | this report | 5.0x hot against tuned, 10.0x against stock | see "Limits" |

Between the runs, two independent reviewers (Gemini Neon and GPT Astra) read the harness twice, without knowing of each other or of the earlier round. Their findings that changed numbers:

- **The stock schema is not a tuned ClickHouse.** It carries 13 text indexes that the queries mostly do not use. With a tuned profile, ClickHouse ingests faster and its disk use fell from 96.5 to 73.2 bytes per row.
- **Stored counts against scans.** Olly keeps counts in its footers. Given a projection with the same counts, ClickHouse answers `count_by_severity` in 21 ms, not 685 ms. Olly's lead there fell from about 90x to 2.8x.
- **`request_id` as a substring search** made ClickHouse scan its index dictionary. As a token search, which is what an operator would write, ClickHouse is faster than Olly.
- **Spans sorted by service** made ClickHouse's trace lookup slow. Sorted by trace id it halved, and Olly's lead fell from 8.7x to 4.2x.
- **Cold was not cold.** Only the first query after a restart started cold. With a restart per sample, Olly's searches cost about 300 ms, not 50 to 140 ms.
- **Under ingest, each engine had run a different number of requests.** Counting only matching rounds flipped seven pass or fail results in a 10M test. Every engine now runs the same 30 rounds.
- **New rows merged into the queried partition** whenever the time of day allowed it, which slowed ClickHouse 5x to 9x within a phase.
- **Picking the faster of two SQL forms after measuring** favoured ClickHouse. One form is now fixed before the run.

## Limits

Known and not fixed. Each can move a result.

- **The corpus suits Olly.** It has 62 message shapes, user ids of the form `usr_<number>`, IPv4 addresses only, and small traces that arrive together. The next section measures how much that matters: a lot.
- **One run of each system**, on two machines of the same type. The spec names one 16 vCPU host with 32 GB.
- **30 samples per query**, 10 when cold. A p95 of 30 is the second slowest value.
- **Cold search during ingest is not measured.** The phase under ingest runs with a warm cache.
- **No query reads rows that just arrived.** The phase measures how ingest slows queries on stored rows.
- **Answers are checked at 1M rows**, not at 100M. At 100M only the result counts are compared.
- **The load generator shares the 4 cores** with the server. For ClickHouse's direct insert the files are ready-made.
- **ClickHouse could be tuned further**: another sort key for logs, a cheaper body index, memory limits. Its query condition cache stays on, which helps it on repeated needles.
- **The tuned span order suits this suite.** A search for a service's recent spans would be slow on it.

## A harder corpus

Both reviewers said the standard corpus suits Olly, so one more run used the `hard` corpus: about 2,400 message shapes in a sample of 100,000 lines where the standard corpus has 62, opaque user ids, 32 and 64 character hex ids inside bodies, some JSON and multi-line bodies, IPv4 and IPv6, and 5% late rows. It ran at 10M logs and 10M spans, Olly and the tuned ClickHouse one after the other on one machine. That is below the size of a scored run, so read it as a sensitivity check.

**On this corpus most of Olly's lead is gone, and search is far slower than ClickHouse.**

| | Olly | ClickHouse tuned | |
|---|---|---|---|
| Logs, rows/s | 378,492 | 304,982 | 1.24x |
| Spans, rows/s | 897,263 | 858,190 | 1.05x, under the 1.2x target |
| Bytes per row, logs | 116.0 | 155.8 | 74%, over the 50% target |
| Bytes per row, spans | 37.7 | 66.5 | 57% |
| Highest RSS under ingest, common rate | 1.61 GB | 2.69 GB | 60% |

| State | Olly faster on | Geometric mean, p95 |
|---|---|---|
| Cold | 8 of 18 | 0.6x, so ClickHouse is faster overall |
| Hot | 12 of 18 | 1.1x |
| Under ingest, 115,000 logs/s | 11 of 18 | 1.2x |
| Under ingest, half of own peak | 14 of 18 | 1.9x |

Hot p95 in ms:

| Query | Olly | ClickHouse tuned | |
|---|---|---|---|
| `rare_phrase` | 1,254 | 45.2 | 28x slower |
| `rare_token` | 2,792 | 28.6 | 98x slower |
| `request_id` | 2,792 | 24.3 | 115x slower |
| `count_common_substring` | 1,409 | 912.2 | 1.5x slower |
| `error_count_by_service` | 30.6 | 16.4 | 1.9x slower |
| `service_errors_newest_100` | 59.4 | 53.9 | 1.1x slower |
| `service_newest_100` | 9.9 | 23.1 | 2.3x faster |
| `spans_by_trace_id` | 4.6 | 17.3 | 3.8x faster |
| `trace_endpoint` | 4.6 | 24.7 | 5.4x faster |
| `count_by_severity` | 2.8 | 16.7 | 6.1x faster |
| `distinct_users_by_service` | 70.7 | 494.7 | 7.0x faster |

What this shows:

- **Olly's search depends on its templates.** With thousands of message shapes a token search takes 2.8 s on 10M rows, where ClickHouse's text index takes 29 ms. The cause is not confirmed. The likely one is that a row group with too many templates is stored as plain strings, and those have no text index, so every row group is scanned.
- **Olly's disk advantage depends on them too.** Logs take 116 bytes per row here, against 34 on the standard corpus.
- **Log ingest halves**, from 725k to 378k rows/s.
- Trace lookups, time buckets and distinct counts keep their lead. They do not depend on the log bodies.

So the results on the standard corpus are an upper bound. On logs with many message shapes, today's Olly is about equal to a tuned ClickHouse overall and much slower at search.

## Commands

```sh
export START_TS=1798416000000000000 LOG_ROWS=100000000 SPAN_ROWS=100000000 BACKGROUND_ROWS_PER_SEC=115000,half

# Olly, on a fresh CCX23
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/56803a1/engine/benchmark/olly_vm.sh -o olly_vm.sh
OLLY_REF=56803a1 NAME=olly-ccx23-100m-run3 bash olly_vm.sh

# ClickHouse, each profile on a CCX23
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/498eb0e/engine/benchmark/clickhouse_vm.sh -o clickhouse_vm.sh
CH_PROFILE=stock OLLY_REF=498eb0e NAME=stock-ccx23-100m-run3 bash clickhouse_vm.sh
CH_PROFILE=tuned OLLY_REF=498eb0e NAME=tuned-ccx23-100m-run3 bash clickhouse_vm.sh

# The comparison
engine/benchmark/compare.py results/olly-ccx23-100m-run3.json --stock results/stock-ccx23-100m-run3.json --tuned results/tuned-ccx23-100m-run3.json --name ccx23-100m-run3
```

Run times: Olly 28 minutes, tuned ClickHouse 84 minutes, stock ClickHouse 105 minutes.
