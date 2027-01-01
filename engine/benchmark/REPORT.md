# Olly Engine against ClickHouse: 100M logs and 100M spans

Fifth run, on 2027-01-01. Olly ran again after iteration 5, which stores every body as templates and makes a fetch read less. The ClickHouse numbers are those of earlier runs, because the harness and the data did not change. The result files are in `results/`: `olly-ccx23-100m-iter5*` and `ccx23-100m-iter5-*` for the standard corpus, `olly-ccx23-hard-100m-iter5*` for the hard one, and for ClickHouse `*-ccx23-100m-run3*` and `tuned-ccx23-hard-100m*`. `README.md` describes the harness and how to run it again.

## Result

Olly Engine is faster than a tuned ClickHouse on every query, in every state, on both corpora.

Against the tuned ClickHouse, at p95:

| | Standard corpus: faster on | Geometric mean | Lowest | Hard corpus: faster on | Geometric mean | Lowest |
|---|---|---|---|---|---|---|
| Hot | 18 of 18 | 11.2x | 3.8x | 18 of 18 | 6.7x | 1.96x |
| Cold | 18 of 18 | 28.4x | 3.2x | 18 of 18 | 20.8x | 2.03x |
| Under ingest, 115,000 logs/s | 18 of 18 | 24.1x | 4.1x | 18 of 18 | 15.7x | 4.8x |
| Under ingest, half of each engine's own peak | 18 of 18 | 19.8x | 5.7x | 18 of 18 | 8.5x | 2.5x |

| | Standard corpus | Hard corpus |
|---|---|---|
| Log ingest against a direct insert | 2.27x | 1.53x |
| Span ingest against a direct insert | 2.08x | 1.80x |
| Disk, logs | 40% of ClickHouse | 53% |
| Disk, spans | 50% | 53% |
| Memory under ingest | 44% and 48% | 40% and 53% |

The standard corpus has 62 message shapes and suits Olly. The hard corpus is meant as the worst case for Olly and is not real data. See "A harder corpus". Against ClickHouse with the stock OpenTelemetry schema the hot geometric mean on the standard corpus is 22.3x.

In the fourth run Olly lost four queries on the hard corpus when hot, and five at half of peak ingest. It now loses none.

### Gate 3

The gate is scored on the standard corpus. The rule is strict: every query of an item must reach the target at p95 in every state that counts for it.

| Item | Target | Against tuned | Against stock |
|---|---|---|---|
| 3A ingest | 1.2x a direct insert, 2.5x the collector path | **pass**: 2.27x logs, 2.08x spans, 5.8x and 8.7x collector | **pass**: 3.0x and 4.6x |
| 3B disk | at most 50% | **pass**: 40% for logs, 44% with spans | **pass**: 35% and 34% |
| 3C recent triage | 10x faster | fail: 10 of 15, lowest 5.6x | fail: 9 of 15, lowest 5.0x |
| 3D full-text search | 3x faster | **pass**: 15 of 15, lowest 4.1x | **pass**: 15 of 15, lowest 4.9x |
| 3E trace lookup | 5x faster, Olly under 20 ms | fail: 5 of 6, lowest 4.0x | **pass**: 6 of 6 |
| 3F aggregation | at least 0.85x | **pass**: 18 of 18, lowest 4.0x | **pass**: 18 of 18 |
| 3G memory under ingest | at most 50% | **pass**: 44% and 48% | **pass**: 33% and 40% |

Five of seven items pass against the tuned profile, and six against the stock one. The memory item is new: it was at 59% and 57% in the fourth run. In the third run two items passed.

The full tables are in `results/ccx23-100m-iter5-tuned-comparison.md`, `-stock-comparison.md` and `-summary.md`.

## Setup

| | |
|---|---|
| Machines | Hetzner CCX23 in Helsinki: 4 dedicated vCPUs (AMD EPYC-Milan), 15.2 GB, 150 GB local disk, Ubuntu 24.04 |
| Olly Engine | commit `16c6b91`, Blood 0.0.28 |
| ClickHouse | 26.12.13.5, OpenTelemetry Collector 0.167.0. Standard corpus: measured in the third run. Hard corpus: measured with the fourth run |
| Data | 100,000,000 log lines and 100,000,000 spans over 3 days, seed 1, corpus `standard` or `hard`. Identical rows for every system on a corpus |

Each system ran on a machine of its own, all of the same type. Olly ran both corpora on one machine, one after the other, some hours to a day after ClickHouse.

**Two ClickHouse profiles.**
- `stock`: the tables the collector's ClickHouse exporter creates, unchanged.
- `tuned`: the same columns with map attributes, ids stored in binary, spans sorted by trace id, a bloom filter for trace ids on logs, a projection that keeps counts by service, severity and minute, and only the secondary indexes that help. It is faster than stock on most queries, smaller and quicker to load. `tuned-schema.sql` and the README list every choice and what was tried and left out.

**Same questions, same answers.** The SQL of each query is built from the requests the Olly tool sends. `equivalence.py` loads 1M logs and 200k spans into both engines and compares every answer: 18 of 18 agree on both profiles (`results/equivalence-*.md`). One SQL form per query was fixed before the run. The check ran with the Olly of the third run. Olly's own tests compare every query with a reference implementation, and the benchmark compares result counts.

**States.**
- Cold: for each sample the server is stopped, the page cache dropped, the server started, and one query run. 10 samples per query. The p95 of 10 is the slowest.
- Hot: 5 warm-up rounds, then 30 rounds of all queries.
- Under ingest: 30 rounds on a fixed schedule, one every 20 s, while logs arrive. Once at 115,000 logs/s for every engine, and once at half of each engine's own measured peak (standard corpus: Olly 364,887, tuned 160,757, stock 121,209). New rows have later timestamps than the queried range and land in a later partition, so every engine answers from the same 100M + 100M rows. Each phase starts from the loaded state.

## Ingest, disk and memory

Standard corpus.

| | Olly | ClickHouse tuned | ClickHouse stock |
|---|---|---|---|
| Logs, rows/s | 701,707 | 309,150 | 233,096 |
| Spans, rows/s | 1,101,376 | 530,616 | 238,472 |
| Logs through the collector, rows/s | takes OTLP itself | not possible | 121,323 |
| CPU per log row | 5.0 us | 13.2 us | 17.3 us |
| Time to flush and merge after the load | 3 to 12 s | 35 to 40 s | 37 to 40 s |
| Bytes per row, logs | 35.5 | 87.9 | 100.7 |
| Bytes per row, spans | 29.2 | 58.5 | 92.3 |
| Bytes per row, both | 32.4 | 73.2 | 96.5 |
| Highest RSS while loading logs | 1.0 GB | 6.1 GB | 7.6 GB |
| Highest RSS under ingest, common rate | 0.89 GB | 2.02 GB | 2.70 GB |
| Highest RSS under ingest, half of own peak | 1.22 GB | 2.52 GB | 3.08 GB |

- Log ingest was 722,142 rows/s in the fourth run and 725,116 in the third. The three runs used three machines.
- Spans went from 30.7 to 29.2 bytes per row, which is half of the tuned ClickHouse. A parent id is now stored by its place in the trace, and a column that follows from the trace holds one value per trace.
- Memory under ingest went from 1.44 to 1.22 GB at half of peak.
- Olly has 69 segment files after the load. It had 369 in the third run.
- Olly syncs its log before it acknowledges a batch. ClickHouse does not sync an insert, which is its default. Its direct insert also gets ready-made Native files. Both favour ClickHouse.

## Queries

Standard corpus. All times are p95 in ms. "Olly against tuned" compares the first and the third number. "Fourth run" is Olly before iteration 5.

### Hot

| Query | Olly | Stock | Tuned | Olly against tuned | Fourth run |
|---|---|---|---|---|---|
| `service_newest_100` | 1.3 | 23.2 | 20.3 | 15.2x faster | 1.6 |
| `service_errors_newest_100` | 4.7 | 28.0 | 26.6 | 5.6x faster | 6.2 |
| `service_30m_newest_100` | 2.9 | 14.7 | 17.2 | 5.8x faster | 3.6 |
| `pod_newest_100` | 2.4 | 20.7 | 20.2 | 8.3x faster | 2.8 |
| `rare_attribute_newest_100` | 8.5 | 165.5 | 131.1 | 15.5x faster | 9.6 |
| `substring_in_token_newest_100` | 1.7 | 96.6 | 65.9 | 39.7x faster | 2.1 |
| `rare_phrase` | 37.7 | 194.2 | 142.0 | 3.8x faster | 39.1 |
| `rare_token` | 25.1 | 201.7 | 154.3 | 6.2x faster | 36.2 |
| `request_id` | 3.6 | 34.8 | 31.9 | 8.9x faster | 3.3 |
| `count_common_substring` | 825.6 | 5,245 | 5,204 | 6.3x faster | 945.4 |
| `spans_by_trace_id` | 4.4 | 35.7 | 17.5 | 4.0x faster | 3.6 |
| `trace_endpoint` | 3.5 | 49.1 | 24.3 | 6.9x faster | 3.4 |
| `count_by_service_minute_1h` | 0.9 | 23.2 | 25.5 | 28.6x faster | 0.8 |
| `count_by_service_minute_all` | 4.7 | 1,143 | 55.3 | 11.7x faster | 4.5 |
| `count_by_severity` | 0.5 | 685.4 | 20.8 | 40.0x faster | 0.5 |
| `span_duration_by_service` | 252.7 | 859.7 | 1,009 | 4.0x faster | 245.8 |
| `distinct_users_by_service` | 112.5 | 4,306 | 4,473 | 39.7x faster | 107.2 |
| `error_count_by_service` | 0.5 | 543.1 | 17.4 | 37.7x faster | 0.5 |

### Cold, the slowest of 10

| Query | Olly | Stock | Tuned | Olly against tuned | Fourth run |
|---|---|---|---|---|---|
| `service_newest_100` | 3.0 | 203.4 | 233.3 | 77.4x faster | 3.8 |
| `service_errors_newest_100` | 10.4 | 201.5 | 223.8 | 21.4x faster | 14.5 |
| `service_30m_newest_100` | 3.1 | 172.3 | 150.6 | 48.5x faster | 4.6 |
| `pod_newest_100` | 5.1 | 204.3 | 228.8 | 44.5x faster | 6.2 |
| `rare_attribute_newest_100` | 18.6 | 385.0 | 375.2 | 20.1x faster | 17.7 |
| `substring_in_token_newest_100` | 3.9 | 286.7 | 283.5 | 73.3x faster | 4.6 |
| `rare_phrase` | 69.3 | 520.2 | 526.4 | 7.6x faster | 66.4 |
| `rare_token` | 57.9 | 543.3 | 542.4 | 9.4x faster | 82.2 |
| `request_id` | 4.5 | 190.8 | 239.4 | 53.6x faster | 5.4 |
| `count_common_substring` | 1,358 | 6,710 | 6,918 | 5.1x faster | 1,569 |
| `spans_by_trace_id` | 3.9 | 223.4 | 183.2 | 46.6x faster | 4.8 |
| `trace_endpoint` | 7.6 | 233.0 | 239.2 | 31.4x faster | 5.9 |
| `count_by_service_minute_1h` | 1.3 | 204.2 | 205.3 | 161.0x faster | 1.6 |
| `count_by_service_minute_all` | 22.4 | 1,406 | 256.7 | 11.4x faster | 23.1 |
| `count_by_severity` | 4.8 | 1,011 | 212.8 | 44.1x faster | 1.3 |
| `span_duration_by_service` | 470.2 | 1,301 | 1,506 | 3.2x faster | 504.8 |
| `distinct_users_by_service` | 302.6 | 5,038 | 5,173 | 17.1x faster | 308.2 |
| `error_count_by_service` | 1.0 | 757.3 | 219.6 | 209.7x faster | 1.3 |

ClickHouse needs about 170 to 230 ms for any first query after a restart, whatever the query. Olly is ready in 0.25 s and answers a simple query in a few ms. That floor explains the large cold ratios on simple queries. It says more about a restart than about reading cold data.

### Under ingest at 115,000 logs/s

| Query | Olly | Stock | Tuned | Olly against tuned | Fourth run |
|---|---|---|---|---|---|
| `service_newest_100` | 3.2 | 86.3 | 51.2 | 16.2x faster | 4.7 |
| `service_errors_newest_100` | 5.8 | 96.0 | 59.0 | 10.2x faster | 9.6 |
| `service_30m_newest_100` | 3.7 | 29.0 | 21.9 | 5.9x faster | 3.9 |
| `pod_newest_100` | 6.2 | 135.6 | 139.8 | 22.4x faster | 4.3 |
| `rare_attribute_newest_100` | 17.0 | 3,600 | 1,526 | 89.9x faster | 16.6 |
| `substring_in_token_newest_100` | 3.1 | 1,092 | 93.5 | 30.6x faster | 2.6 |
| `rare_phrase` | 65.2 | 887.8 | 268.2 | 4.1x faster | 63.4 |
| `rare_token` | 47.3 | 802.9 | 349.1 | 7.4x faster | 60.7 |
| `request_id` | 2.5 | 115.7 | 70.8 | 27.8x faster | 2.3 |
| `count_common_substring` | 983.0 | 23,741 | 13,124 | 13.4x faster | 1,154 |
| `spans_by_trace_id` | 2.1 | 180.5 | 44.7 | 21.0x faster | 3.7 |
| `trace_endpoint` | 2.7 | 200.0 | 99.5 | 36.5x faster | 2.2 |
| `count_by_service_minute_1h` | 0.7 | 165.6 | 128.3 | 187.9x faster | 2.0 |
| `count_by_service_minute_all` | 9.4 | 5,839 | 149.7 | 15.9x faster | 9.3 |
| `count_by_severity` | 0.7 | 3,823 | 57.5 | 84.6x faster | 0.6 |
| `span_duration_by_service` | 379.6 | 4,461 | 3,884 | 10.2x faster | 368.5 |
| `distinct_users_by_service` | 161.7 | 19,309 | 15,338 | 94.9x faster | 205.9 |
| `error_count_by_service` | 0.6 | 2,747 | 35.6 | 59.7x faster | 0.9 |

The table at half of each engine's own peak is in the summary file. There Olly ingests 364,887 logs/s and the tuned ClickHouse 160,757. Olly is faster on all 18 queries, and the lowest ratio is 5.7x.

## What changed between the runs

Iteration 4, between the third and the fourth run:

- **One index for bodies and trace ids.** A lookup reads one bucket of a few KB per segment. Before, a search loaded the whole text index of a segment, and a token that occurs once opened 130 to 190 row groups by chance. `request_id` went from 50 to 3.3 ms hot and from 295 to 5.4 ms cold.
- **Cold trace lookups went from 32 to 4.8 ms.**
- **Counts come from a table per segment.** A count no longer walks 6,104 row groups. `count_by_severity` went from 7.3 to 0.5 ms.
- **Large segments are joined.** 369 files became 62.
- **A flush leaves half of the cores to queries.** `error_count_by_service` at half of peak ingest went from 75 to 3.4 ms.

Iteration 5, between the fourth and this run:

- **Every body is stored as templates.** A variable may span several tokens: a run of words, the lines after the first, or a quoted string. Bodies that still share no shape go to one catch-all template. Before, a row group with more than 4,096 shapes stored all its bodies as plain strings, which on the hard corpus was every row group.
- **On the hard corpus** `rare_token` went from 407 to 41 ms hot, `rare_phrase` from 434 to 54 ms, `count_common_substring` from 12.7 to 4.2 s, and logs from 118.3 to 78.6 bytes per row.
- **Triage on the hard corpus is 3x to 8x faster.** Those queries decoded whole string columns to check the memory budget. The footer now holds the longest value of a column.
- **A fetch expands only the parts that hold its rows.** Triage on the standard corpus is 11% to 24% faster hot.
- **Flush workers come back** when queries end or when too many rows wait. On the hard corpus the background load now reaches its rate at half of peak, and memory there went from 4.1 to 1.8 GB.

## Where Olly is weak

- **Triage is 5.6x to 15x hot on the standard corpus**, under the 10x target on three of five queries.
- **`spans_by_trace_id` is 4.0x hot against a trace-sorted ClickHouse**, under 5x. It got slower in this run, from 3.6 to 4.4 ms. The cause is not confirmed. Parent ids and the columns that hold one value per trace now need the trace ids of a row group first.
- **`count_common_substring` on the hard corpus is the narrowest win**, at 1.96x hot and 2.03x cold. It takes 4.2 s.
- **`span_duration_by_service` is 3.2x cold and 4.0x hot.** It reads the duration of every span.
- **`rare_phrase` is 3.8x hot on the standard corpus and 2.8x on the hard one.**
- **On the hard corpus ingest is 1.5x to 1.8x ahead and disk is at 53%.** Both are under the targets of the gate, which is scored on the standard corpus.
- **`substring_in_token_newest_100` got slower on the hard corpus**, from 3.0 to 5.2 ms hot. It is still 13x ahead.

## How the method changed

This is the fifth run. The first two are in `results/run1` and `results/run2`, and their numbers should not be compared with these. The third, the fourth and the fifth use the same harness.

| Run | Harness | Headline | Problem |
|---|---|---|---|
| 1 | stock schema, 20M spans, one cold run, queries under ingest read new rows | 10.6x hot | ClickHouse's phase under ingest ran for two hours and was stopped. The slower engine read a larger table |
| 2 | new rows outside the queried range, a common rate, 3 cold rounds | 12.8x hot | still the stock schema only, and cold samples shared a restart |
| 3 | a tuned profile, a restart per cold sample, the same requests for every engine | 5.0x hot against tuned, 10.0x against stock | Olly lost three queries |
| 4 | the harness of run 3. Only Olly ran again, after iteration 4. The hard corpus at 100M for both engines | 10.6x hot against tuned, 3.4x on the hard corpus | Olly lost four queries on the hard corpus |
| 5 | the harness of run 3. Only Olly ran again, after iteration 5 | 11.2x hot against tuned, 6.7x on the hard corpus | see "Limits" |

Between the first three runs, two independent reviewers (Gemini Neon and GPT Astra) read the harness twice, without knowing of each other or of the earlier round. Their findings that changed numbers:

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

- **The standard corpus suits Olly.** It has 62 message shapes, user ids of the form `usr_<number>`, IPv4 addresses only, and small traces that arrive together. The next section measures the other end.
- **Neither corpus is real data.** One is a best case and one is meant as a worst case. Logs of a real system have not been measured.
- **One run of each system**, on machines of the same type. The spec names one 16 vCPU host with 32 GB.
- **ClickHouse was not run again.** Its numbers are up to a day older than Olly's and come from other machines of the same type. A difference of a few percent between two Olly runs can come from the machine.
- **30 samples per query**, 10 when cold. A p95 of 30 is the second slowest value.
- **Cold search during ingest is not measured.** The phase under ingest runs with a warm cache.
- **No query reads rows that just arrived.** The phase measures how ingest slows queries on stored rows.
- **Answers are checked at 1M rows**, not at 100M. At 100M only the result counts are compared.
- **The load generator shares the 4 cores** with the server. For ClickHouse's direct insert the files are ready-made.
- **ClickHouse could be tuned further**: another sort key for logs, a cheaper body index, memory limits. Its query condition cache stays on, which helps it on repeated needles.
- **The tuned span order suits this suite.** A search for a service's recent spans would be slow on it.

## A harder corpus

Both reviewers said the standard corpus suits Olly, so the benchmark has a second corpus, `hard`.

**It is meant as the worst case for Olly, and it is not a copy of real logs.** Olly stores and searches a body by its message shape. The generator takes the lines of the standard corpus and puts 5 to 14 random words in front of each, which gives every line a shape of its own. Real logs vary because many code paths write them, not because of random words, so real data should fall between the two corpora. What else the hard corpus changes:

- about 2,400 message shapes in a sample of 100,000 lines, where the standard corpus has 62
- user ids that are random strings, and 32 and 64 character hex ids at the end of some bodies
- some bodies wrapped in JSON, and some with a stack trace over several lines
- IPv6 addresses next to IPv4
- 24 severity names, so a row group has more than 255 pairs of service and severity
- 5% of the rows arrive up to 5 minutes late

Olly at commit `16c6b91` and the tuned ClickHouse each loaded 100M logs and 100M spans of it, on machines of the same type. The files are `results/olly-ccx23-hard-100m-iter5*` and `results/tuned-ccx23-hard-100m*`. The fourth run is in `results/olly-ccx23-hard-100m-iter4*`, and a run at 10M rows from before iteration 4 in `results/*-ccx23-hard-10m*`.

### Result

**On the worst case Olly is faster on all 18 queries in every state, by 6.7x hot in the geometric mean and by 1.96x at the least.**

| State | Olly faster on | At least 2x faster on | Geometric mean, p95 | Lowest | Fourth run | Before iteration 4, at 10M |
|---|---|---|---|---|---|---|
| Hot | 18 of 18 | 17 | 6.7x | 1.96x | 14 of 18, 3.4x | 12 of 18, 1.1x |
| Cold | 18 of 18 | 18 | 20.8x | 2.03x | 17 of 18, 12.2x | 8 of 18, 0.6x |
| Under ingest, 115,000 logs/s | 18 of 18 | 18 | 15.7x | 4.8x | 16 of 18, 8.2x | 11 of 18, 1.2x |
| Under ingest, half of own peak | 18 of 18 | 18 | 8.5x | 2.5x | 13 of 18, 3.2x | 14 of 18, 1.9x |

| | Olly | ClickHouse tuned | | Fourth run |
|---|---|---|---|---|
| Logs, rows/s | 335,588 | 218,831 | 1.53x | 308,634 |
| Spans, rows/s | 973,896 | 541,504 | 1.80x | 866,395 |
| CPU per log row | 10.7 us | 18.2 us | | 11.8 us |
| Bytes per row, logs | 78.6 | 147.3 | 53% | 118.3 |
| Bytes per row, spans | 35.1 | 66.4 | 53% | 37.4 |
| Highest RSS while loading logs | 2.2 GB | 6.7 GB | | 2.4 GB |
| Highest RSS under ingest, common rate | 1.44 GB | 3.59 GB | 40% | 2.18 GB |
| Highest RSS under ingest, half of own peak | 1.78 GB | 3.37 GB | 53% | 4.10 GB |

Hot p95 in ms:

| Query | Olly | ClickHouse tuned | | Fourth run |
|---|---|---|---|---|
| `service_newest_100` | 2.1 | 23.7 | 11.0x faster | 7.7 |
| `service_errors_newest_100` | 6.4 | 28.0 | 4.4x faster | 49.9 |
| `service_30m_newest_100` | 4.1 | 15.4 | 3.8x faster | 11.4 |
| `pod_newest_100` | 3.3 | 20.2 | 6.2x faster | 13.5 |
| `rare_attribute_newest_100` | 12.4 | 102.5 | 8.2x faster | 59.2 |
| `substring_in_token_newest_100` | 5.2 | 69.9 | 13.5x faster | 3.0 |
| `rare_phrase` | 53.6 | 149.5 | 2.8x faster | 434.2 |
| `rare_token` | 41.2 | 144.7 | 3.5x faster | 406.6 |
| `request_id` | 5.8 | 32.4 | 5.6x faster | 7.2 |
| `count_common_substring` | 4,164 | 8,145 | 2.0x faster | 12,711 |
| `spans_by_trace_id` | 3.6 | 14.7 | 4.1x faster | 3.6 |
| `trace_endpoint` | 4.6 | 26.6 | 5.8x faster | 4.1 |
| `count_by_service_minute_1h` | 1.3 | 21.2 | 16.2x faster | 1.0 |
| `count_by_service_minute_all` | 8.1 | 59.4 | 7.3x faster | 9.2 |
| `count_by_severity` | 0.7 | 23.8 | 34.7x faster | 0.6 |
| `span_duration_by_service` | 250.2 | 807.8 | 3.2x faster | 245.9 |
| `distinct_users_by_service` | 630.1 | 4,044 | 6.4x faster | 618.8 |
| `error_count_by_service` | 0.7 | 22.1 | 30.7x faster | 0.7 |

### What this shows

- **The four queries Olly lost are now wins.** `rare_phrase` and `rare_token` were 2.9x and 2.8x slower than ClickHouse and are 2.8x and 3.5x faster. `service_errors_newest_100` was 1.8x slower and is 4.4x faster. `count_common_substring` was 1.6x slower and is 2.0x faster.
- **The cause was one thing.** A row group with too many message shapes stored its bodies as plain strings. Every body now has a template, and 1.9% of the rows in a test at 10M were in the catch-all template.
- **`count_common_substring` is the narrowest win**, at 4.2 s against 8.1 s. Most of the time left is the expansion of text that varies from row to row.
- **Ingest is 1.5x to 1.8x ahead, not 2x.** A hard log row costs Olly 10.7 us of CPU, against 5.0 us on the standard corpus.
- **Disk is at 53% for logs and for spans**, just over half. Before iteration 5, logs were at 80%. What is left in a hard log row is mostly values that vary: the text inside spans, random user ids and hex ids.
- **The background load at half of peak now reaches its rate**, 174,505 logs/s. In the fourth run it fell short and memory rose to 4.1 GB. ClickHouse ran that phase at 113,792 logs/s.
- **Under ingest at half of peak, trace lookups have a slow tail**: 24 and 26 ms at p95 against 9 and 8 ms at p50. They are still 2.5x and 4.1x ahead.

The standard corpus is the best case and this one is meant as the worst. Olly is ahead on every query on both. On the worst case its lead on ingest and on disk is 1.5x to 1.9x, under the 2x it has on the standard corpus.

## Commands

```sh
export START_TS=1798416000000000000 LOG_ROWS=100000000 SPAN_ROWS=100000000 BACKGROUND_ROWS_PER_SEC=115000,half

# Olly, on a fresh CCX23: the standard corpus, then the hard one
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/16c6b91/engine/benchmark/olly_vm.sh -o olly_vm.sh
OLLY_REF=16c6b91 NAME=olly-ccx23-100m-iter5 bash olly_vm.sh
CORPUS=hard OLLY_REF=16c6b91 NAME=olly-ccx23-hard-100m-iter5 bash olly_vm.sh

# ClickHouse, each on a CCX23. These are the runs of the third and the fourth report
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/498eb0e/engine/benchmark/clickhouse_vm.sh -o clickhouse_vm.sh
CH_PROFILE=stock OLLY_REF=498eb0e NAME=stock-ccx23-100m-run3 bash clickhouse_vm.sh
CH_PROFILE=tuned OLLY_REF=498eb0e NAME=tuned-ccx23-100m-run3 bash clickhouse_vm.sh
CORPUS=hard CH_PROFILE=tuned OLLY_REF=f4f20b9 NAME=tuned-ccx23-hard-100m bash clickhouse_vm.sh

# The comparison on the standard corpus
engine/benchmark/compare.py results/olly-ccx23-100m-iter5.json --stock results/stock-ccx23-100m-run3.json --tuned results/tuned-ccx23-100m-run3.json --name ccx23-100m-iter5
```

Run times on the standard corpus: Olly 27 minutes, tuned ClickHouse 84 minutes, stock ClickHouse 105 minutes. On the hard corpus: Olly 34 minutes, tuned ClickHouse 106 minutes.
