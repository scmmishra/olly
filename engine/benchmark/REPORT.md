# Olly Engine against ClickHouse: 100M logs and 100M spans

Fourth run, on 2027-01-01. Olly ran again after iteration 4, which added an index over every body and counts per segment. The ClickHouse numbers are those of the third run, because the harness and the data did not change. The result files are in `results/` (`olly-ccx23-100m-iter4*`, `ccx23-100m-iter4-*`, and for ClickHouse `*-ccx23-100m-run3*`). `README.md` describes the harness and how to run it again.

## Result

On the standard corpus, Olly Engine is faster than a tuned ClickHouse on every query in every state, by 3.0x at the least. It loads about twice as fast and uses 45% of the disk. It meets four of the seven items of Gate 3 of `SPEC.md` against the tuned profile, and six against the stock one.

Against the tuned ClickHouse, at p95:

| | Olly is faster on | Geometric mean | Lowest | Third run |
|---|---|---|---|---|
| Hot | 18 of 18 queries | 10.6x | 3.6x | 16 of 18, 5.0x |
| Cold | 18 of 18 | 26.8x | 3.0x | 17 of 18, 11.3x |
| Under ingest, 115,000 logs/s | 18 of 18 | 20.9x | 4.2x | 17 of 18, 7.3x |
| Under ingest, half of each engine's own peak | 18 of 18 | 17.5x | 3.8x | 15 of 18, 6.5x |

Against ClickHouse with the stock OpenTelemetry schema the hot geometric mean is 21.1x.

**These numbers hold for the standard corpus, which has 62 message shapes.** On a second corpus that is meant as the worst case for Olly, with thousands of shapes, Olly is faster on 14 of 18 queries hot, with a geometric mean of 3.4x. It is 1.6x to 3x slower on two searches and one count, and 1.8x slower on one triage query. Its logs take 80% of ClickHouse's disk there. See "A harder corpus".

### Gate 3

The rule is strict: every query of an item must reach the target at p95 in every state that counts for it.

| Item | Target | Against tuned | Against stock |
|---|---|---|---|
| 3A ingest | 1.2x a direct insert, 2.5x the collector path | **pass**: 2.34x logs, 1.95x spans, 6.0x and 8.2x collector | **pass**: 3.1x and 4.3x |
| 3B disk | at most 50% | **pass**: 41% for logs, 45% with spans | **pass**: 35% and 34% |
| 3C recent triage | 10x faster | fail: 8 of 15, lowest 3.8x | fail: 9 of 15, lowest 3.8x |
| 3D full-text search | 3x faster | **pass**: 15 of 15, lowest 4.2x | **pass**: 15 of 15, lowest 4.3x |
| 3E trace lookup | 5x faster, Olly under 20 ms | fail: 5 of 6, lowest 4.8x | **pass**: 6 of 6 |
| 3F aggregation | at least 0.85x | **pass**: 18 of 18, lowest 4.1x | **pass**: 18 of 18 |
| 3G memory under ingest | at most 50% | fail: 59% and 57% | **pass**: 44% and 47% |

In the third run 3D, 3E and 3F failed against the tuned profile, with a lowest ratio of 0.79x, 3.4x and 0.77x.

The full tables are in `results/ccx23-100m-iter4-tuned-comparison.md`, `-stock-comparison.md` and `-summary.md`.

## Setup

| | |
|---|---|
| Machines | Hetzner CCX23 in Helsinki: 4 dedicated vCPUs (AMD EPYC-Milan), 15.2 GB, 150 GB local disk, Ubuntu 24.04 |
| Olly Engine | commit `f4f20b9`, Blood 0.0.28 |
| ClickHouse | 26.12.13.5, OpenTelemetry Collector 0.167.0, measured in the third run |
| Data | 100,000,000 log lines and 100,000,000 spans over 3 days, seed 1, corpus `standard`. Identical rows in all three runs |

Each system ran on a machine of its own, all of the same type. Olly ran a day after ClickHouse.

**Two ClickHouse profiles.**
- `stock`: the tables the collector's ClickHouse exporter creates, unchanged.
- `tuned`: the same columns with map attributes, ids stored in binary, spans sorted by trace id, a bloom filter for trace ids on logs, a projection that keeps counts by service, severity and minute, and only the secondary indexes that help. It is faster than stock on most queries, smaller and quicker to load. `tuned-schema.sql` and the README list every choice and what was tried and left out.

**Same questions, same answers.** The SQL of each query is built from the requests the Olly tool sends. `equivalence.py` loads 1M logs and 200k spans into both engines and compares every answer: 18 of 18 agree on both profiles (`results/equivalence-*.md`). One SQL form per query was fixed before the run. The check ran with the Olly of the third run.

**States.**
- Cold: for each sample the server is stopped, the page cache dropped, the server started, and one query run. 10 samples per query. The p95 of 10 is the slowest.
- Hot: 5 warm-up rounds, then 30 rounds of all queries.
- Under ingest: 30 rounds on a fixed schedule, one every 20 s, while logs arrive. Once at 115,000 logs/s for every engine, and once at half of each engine's own measured peak (Olly 375,513, tuned 160,757, stock 121,209). New rows have later timestamps than the queried range and land in a later partition, so every engine answers from the same 100M + 100M rows. Each phase starts from the loaded state.

## Ingest, disk and memory

| | Olly | ClickHouse tuned | ClickHouse stock |
|---|---|---|---|
| Logs, rows/s | 722,142 | 309,150 | 233,096 |
| Spans, rows/s | 1,032,990 | 530,616 | 238,472 |
| Logs through the collector, rows/s | takes OTLP itself | not possible | 121,323 |
| CPU per log row | 4.8 us | 13.2 us | 17.3 us |
| Time to flush and merge after the load | 3 to 13 s | 35 to 40 s | 37 to 40 s |
| Bytes per row, logs | 35.7 | 87.9 | 100.7 |
| Bytes per row, spans | 30.7 | 58.5 | 92.3 |
| Bytes per row, both | 33.2 | 73.2 | 96.5 |
| Highest RSS while loading logs | 1.0 GB | 6.1 GB | 7.6 GB |
| Highest RSS under ingest, common rate | 1.19 GB | 2.02 GB | 2.70 GB |
| Highest RSS under ingest, half of own peak | 1.44 GB | 2.52 GB | 3.08 GB |

- Ingest speed is the same as in the third run, which had 725,116 logs/s. CPU per log row went from 4.7 to 4.8 us.
- Logs grew from 34.1 to 35.7 bytes per row. That is the body index.
- Olly had 369 segment files after the load in the third run. Large segments are now joined.
- Olly's spans alone are 52% of the tuned ClickHouse's. The spec names logs for this item, so it passes, but spans are over the line.
- Olly syncs its log before it acknowledges a batch. ClickHouse does not sync an insert, which is its default. Its direct insert also gets ready-made Native files. Both favour ClickHouse.

## Queries

All times are p95 in ms. "Olly against tuned" compares the first and the third number. "Third run" is Olly before iteration 4.

### Hot

| Query | Olly | Stock | Tuned | Olly against tuned | Third run |
|---|---|---|---|---|---|
| `service_newest_100` | 1.6 | 23.2 | 20.3 | 13.1x faster | 1.7 |
| `service_errors_newest_100` | 6.2 | 28.0 | 26.6 | 4.3x faster | 6.0 |
| `service_30m_newest_100` | 3.6 | 14.7 | 17.2 | 4.8x faster | 3.1 |
| `pod_newest_100` | 2.8 | 20.7 | 20.2 | 7.2x faster | 2.9 |
| `rare_attribute_newest_100` | 9.6 | 165.5 | 131.1 | 13.7x faster | 11.7 |
| `substring_in_token_newest_100` | 2.1 | 96.6 | 65.9 | 31.2x faster | 2.6 |
| `rare_phrase` | 39.1 | 194.2 | 142.0 | 3.6x faster | 229.8 |
| `rare_token` | 36.2 | 201.7 | 154.3 | 4.3x faster | 64.7 |
| `request_id` | 3.3 | 34.8 | 31.9 | 9.6x faster | 50.1 |
| `count_common_substring` | 945.4 | 5,245 | 5,204 | 5.5x faster | 916.8 |
| `spans_by_trace_id` | 3.6 | 35.7 | 17.5 | 4.8x faster | 4.1 |
| `trace_endpoint` | 3.4 | 49.1 | 24.3 | 7.1x faster | 4.4 |
| `count_by_service_minute_1h` | 0.8 | 23.2 | 25.5 | 33.4x faster | 1.1 |
| `count_by_service_minute_all` | 4.5 | 1,143 | 55.3 | 12.3x faster | 23.6 |
| `count_by_severity` | 0.5 | 685.4 | 20.8 | 43.6x faster | 7.3 |
| `span_duration_by_service` | 245.8 | 859.7 | 1,009 | 4.1x faster | 247.1 |
| `distinct_users_by_service` | 107.2 | 4,306 | 4,473 | 41.7x faster | 112.6 |
| `error_count_by_service` | 0.5 | 543.1 | 17.4 | 37.7x faster | 7.1 |

### Cold, the slowest of 10

| Query | Olly | Stock | Tuned | Olly against tuned | Third run |
|---|---|---|---|---|---|
| `service_newest_100` | 3.8 | 203.4 | 233.3 | 62.2x faster | 3.6 |
| `service_errors_newest_100` | 14.5 | 201.5 | 223.8 | 15.4x faster | 12.7 |
| `service_30m_newest_100` | 4.6 | 172.3 | 150.6 | 32.5x faster | 4.1 |
| `pod_newest_100` | 6.2 | 204.3 | 228.8 | 37.2x faster | 6.4 |
| `rare_attribute_newest_100` | 17.7 | 385.0 | 375.2 | 21.2x faster | 17.8 |
| `substring_in_token_newest_100` | 4.6 | 286.7 | 283.5 | 61.2x faster | 10.4 |
| `rare_phrase` | 66.4 | 520.2 | 526.4 | 7.9x faster | 472.3 |
| `rare_token` | 82.2 | 543.3 | 542.4 | 6.6x faster | 327.8 |
| `request_id` | 5.4 | 190.8 | 239.4 | 44.6x faster | 294.8 |
| `count_common_substring` | 1,569 | 6,710 | 6,918 | 4.4x faster | 1,693 |
| `spans_by_trace_id` | 4.8 | 223.4 | 183.2 | 38.3x faster | 31.7 |
| `trace_endpoint` | 5.9 | 233.0 | 239.2 | 40.4x faster | 29.0 |
| `count_by_service_minute_1h` | 1.6 | 204.2 | 205.3 | 127.8x faster | 1.8 |
| `count_by_service_minute_all` | 23.1 | 1,406 | 256.7 | 11.1x faster | 44.8 |
| `count_by_severity` | 1.3 | 1,011 | 212.8 | 169.2x faster | 7.1 |
| `span_duration_by_service` | 504.8 | 1,301 | 1,506 | 3.0x faster | 476.3 |
| `distinct_users_by_service` | 308.2 | 5,038 | 5,173 | 16.8x faster | 304.9 |
| `error_count_by_service` | 1.3 | 757.3 | 219.6 | 172.9x faster | 7.0 |

ClickHouse needs about 170 to 230 ms for any first query after a restart, whatever the query. Olly is ready in 0.25 s and answers a simple query in a few ms. That floor explains the large cold ratios on simple queries. It says more about a restart than about reading cold data.

### Under ingest at 115,000 logs/s

| Query | Olly | Stock | Tuned | Olly against tuned | Third run |
|---|---|---|---|---|---|
| `service_newest_100` | 4.7 | 86.3 | 51.2 | 10.9x faster | 3.2 |
| `service_errors_newest_100` | 9.6 | 96.0 | 59.0 | 6.2x faster | 14.0 |
| `service_30m_newest_100` | 3.9 | 29.0 | 21.9 | 5.6x faster | 3.7 |
| `pod_newest_100` | 4.3 | 135.6 | 139.8 | 32.6x faster | 10.3 |
| `rare_attribute_newest_100` | 16.6 | 3,600 | 1,526 | 91.7x faster | 19.6 |
| `substring_in_token_newest_100` | 2.6 | 1,092 | 93.5 | 35.6x faster | 4.0 |
| `rare_phrase` | 63.4 | 887.8 | 268.2 | 4.2x faster | 246.8 |
| `rare_token` | 60.7 | 802.9 | 349.1 | 5.8x faster | 104.6 |
| `request_id` | 2.3 | 115.7 | 70.8 | 30.2x faster | 69.2 |
| `count_common_substring` | 1,154 | 23,741 | 13,124 | 11.4x faster | 1,256 |
| `spans_by_trace_id` | 3.7 | 180.5 | 44.7 | 12.0x faster | 9.4 |
| `trace_endpoint` | 2.2 | 200.0 | 99.5 | 45.5x faster | 10.8 |
| `count_by_service_minute_1h` | 2.0 | 165.6 | 128.3 | 63.3x faster | 1.5 |
| `count_by_service_minute_all` | 9.3 | 5,839 | 149.7 | 16.1x faster | 92.2 |
| `count_by_severity` | 0.6 | 3,823 | 57.5 | 97.3x faster | 28.9 |
| `span_duration_by_service` | 368.5 | 4,461 | 3,884 | 10.5x faster | 383.7 |
| `distinct_users_by_service` | 205.9 | 19,309 | 15,338 | 74.5x faster | 282.2 |
| `error_count_by_service` | 0.9 | 2,747 | 35.6 | 39.1x faster | 27.3 |

The table at half of each engine's own peak is in the summary file. There Olly ingests 375,513 logs/s and the tuned ClickHouse 160,757. Olly is faster on all 18 queries. The lowest ratio is 3.8x, on `service_errors_newest_100` (25 against 96 ms). In the third run Olly was slower there on `request_id` and on `error_count_by_service`. They now take 4.8 and 3.4 ms, against 149 and 58 ms.

## What iteration 4 changed

- **One index for bodies and trace ids.** A lookup reads one bucket of a few KB per segment. Before, a search loaded the whole text index of a segment, and a token that occurs once opened 130 to 190 row groups by chance. `request_id` went from 50 to 3.3 ms hot and from 295 to 5.4 ms cold.
- **Cold trace lookups went from 32 to 4.8 ms.** The 20 ms limit of the gate now holds cold too.
- **Counts come from a table per segment.** A count no longer walks 6,104 row groups. `count_by_severity` went from 7.3 to 0.5 ms.
- **Large segments are joined.** 369 files became 62.
- **A flush leaves half of the cores to queries.** `error_count_by_service` at half of peak ingest went from 75 to 3.4 ms.

## Where Olly is weak

- **Triage is 4x to 14x hot**, under the 10x target on three of five queries. These queries spend their time fetching the rows of the answer.
- **Trace lookup against a trace-sorted ClickHouse is 4.8x hot on `spans_by_trace_id`**, just under 5x. The time is the fetch of the rows, not the lookup.
- **Memory under ingest is 57% to 59% of the tuned ClickHouse**, not 50%. It was 71%.
- **`rare_phrase` and `rare_token` are the narrowest search wins**, 3.6x and 4.3x hot.
- **`span_duration_by_service` is 3.0x cold and 4.1x hot.** It reads the duration of every span.
- **`count_common_substring` takes 0.9 s hot and 1.6 s cold.** ClickHouse takes 5 to 7 s. This iteration did not change it.
- **Spans take 52% of the tuned ClickHouse's disk.**

## How the method changed

This is the fourth run. The first two are in `results/run1` and `results/run2`, and their numbers should not be compared with these. The third and the fourth use the same harness.

| Run | Harness | Headline | Problem |
|---|---|---|---|
| 1 | stock schema, 20M spans, one cold run, queries under ingest read new rows | 10.6x hot | ClickHouse's phase under ingest ran for two hours and was stopped. The slower engine read a larger table |
| 2 | new rows outside the queried range, a common rate, 3 cold rounds | 12.8x hot | still the stock schema only, and cold samples shared a restart |
| 3 | a tuned profile, a restart per cold sample, the same requests for every engine | 5.0x hot against tuned, 10.0x against stock | Olly lost three queries |
| 4 | the harness of run 3. Only Olly ran again, after iteration 4 | 10.6x hot against tuned, 21.1x against stock | see "Limits" |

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
- **ClickHouse was not run again.** Its numbers are a day older than Olly's and come from other machines of the same type.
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

Olly at commit `f4f20b9` and the tuned ClickHouse each loaded 100M logs and 100M spans of it, on two machines of the same type, on the same day. The files are `results/olly-ccx23-hard-100m-iter4*` and `results/tuned-ccx23-hard-100m*`. Before iteration 4 the same comparison ran at 10M rows (`results/*-ccx23-hard-10m*`). The last column below is from that run.

### Result

**On the worst case Olly is faster on most queries, by 3.4x hot in the geometric mean. It loses two searches and one count by 1.6x to 3x.**

| State | Olly faster on | Slower on | At least 2x faster on | Geometric mean, p95 | Before iteration 4, at 10M |
|---|---|---|---|---|---|
| Hot | 14 of 18 | 4 | 11 | 3.4x | 12 of 18, 1.1x |
| Cold | 17 of 18 | 1 | 15 | 12.2x | 8 of 18, 0.6x |
| Under ingest, 115,000 logs/s | 16 of 18, two equal | 0 | 14 | 8.2x | 11 of 18, 1.2x |
| Under ingest, half of own peak | 13 of 18 | 5 | 12 | 3.2x | 14 of 18, 1.9x |

| | Olly | ClickHouse tuned | |
|---|---|---|---|
| Logs, rows/s | 308,634 | 218,831 | 1.41x |
| Spans, rows/s | 866,395 | 541,504 | 1.60x |
| CPU per log row | 11.8 us | 18.2 us | |
| Bytes per row, logs | 118.3 | 147.3 | 80%, over the 50% target |
| Bytes per row, spans | 37.4 | 66.4 | 56% |
| Highest RSS while loading logs | 2.4 GB | 6.7 GB | |
| Highest RSS under ingest, common rate | 2.18 GB | 3.59 GB | 61% |
| Highest RSS under ingest, half of own peak | 4.10 GB | 3.37 GB | 122%, Olly uses more |

Hot p95 in ms:

| Query | Olly | ClickHouse tuned | |
|---|---|---|---|
| `service_newest_100` | 7.7 | 23.7 | 3.1x faster |
| `service_errors_newest_100` | 49.9 | 28.0 | 1.8x slower |
| `service_30m_newest_100` | 11.4 | 15.4 | 1.4x faster |
| `pod_newest_100` | 13.5 | 20.2 | 1.5x faster |
| `rare_attribute_newest_100` | 59.2 | 102.5 | 1.7x faster |
| `substring_in_token_newest_100` | 3.0 | 69.9 | 22.9x faster |
| `rare_phrase` | 434.2 | 149.5 | 2.9x slower |
| `rare_token` | 406.6 | 144.7 | 2.8x slower |
| `request_id` | 7.2 | 32.4 | 4.5x faster |
| `count_common_substring` | 12,711 | 8,145 | 1.6x slower |
| `spans_by_trace_id` | 3.6 | 14.7 | 4.1x faster |
| `trace_endpoint` | 4.1 | 26.6 | 6.5x faster |
| `count_by_service_minute_1h` | 1.0 | 21.2 | 21.7x faster |
| `count_by_service_minute_all` | 9.2 | 59.4 | 6.4x faster |
| `count_by_severity` | 0.6 | 23.8 | 36.7x faster |
| `span_duration_by_service` | 245.9 | 807.8 | 3.3x faster |
| `distinct_users_by_service` | 618.8 | 4,044 | 6.5x faster |
| `error_count_by_service` | 0.7 | 22.1 | 31.0x faster |

### What this shows

- **The searches that were about 100x slower are fixed or close.** Before iteration 4 a body that was not stored as templates had no index. `request_id` is now 4.5x faster than ClickHouse. `rare_token` and `rare_phrase` went from 98x and 28x slower at 10M to 2.8x and 2.9x slower at 100M.
- **`rare_token` and `rare_phrase` still lose, at about 400 ms.** The index finds the right row groups. Olly then expands every body of each of them, because a row group with too many shapes stores its bodies as one plain string column. ClickHouse wins the hot state. Cold, Olly is 1.2x faster, and at the common ingest rate the two are equal.
- **`count_common_substring` loses hot and cold, at 12.7 s against 8.1 s.** It reads every plain body. Iteration 4 did not change it.
- **`service_errors_newest_100` loses hot, at 50 ms against 28 ms.** Its p50 is 11 ms against 21 ms, so a few services are slow. Fetching the rows of the answer costs more when bodies are plain.
- **Counts keep their lead**, at 6x to 37x. A row group now has up to 2,048 runs, so 24 severities no longer break them. `error_count_by_service` was 1.9x slower at 10M and is 31x faster.
- **Ingest is 1.4x to 1.6x ahead, not 2x.** A hard log row costs Olly 11.8 us of CPU, against 4.8 us on the standard corpus.
- **Olly's logs take 80% of ClickHouse's disk.** Its compression depends on message shapes, and this corpus has none to share.
- **At half of its own peak Olly did not keep up.** The background load reached 142,920 logs/s of the 160,489 it should, and the harness marks that phase as a problem. Memory rose to 4.1 GB, above ClickHouse. Slow queries ran the whole time, and a flush gets half of the cores while a query runs. ClickHouse ran that phase at 113,792 logs/s, so the two engines did different amounts of work there.

The standard corpus is the best case and this one is meant as the worst. On the worst case Olly is ahead on 14 of 18 queries and behind on the two searches that need the text of plain bodies, on a count over them, and on one triage query. All four come from the same cause: bodies that are not stored as templates.

## Commands

```sh
export START_TS=1798416000000000000 LOG_ROWS=100000000 SPAN_ROWS=100000000 BACKGROUND_ROWS_PER_SEC=115000,half

# Olly, on a fresh CCX23
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/f4f20b9/engine/benchmark/olly_vm.sh -o olly_vm.sh
OLLY_REF=f4f20b9 NAME=olly-ccx23-100m-iter4 bash olly_vm.sh

# ClickHouse, each profile on a CCX23. These are the runs of the third report
curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/498eb0e/engine/benchmark/clickhouse_vm.sh -o clickhouse_vm.sh
CH_PROFILE=stock OLLY_REF=498eb0e NAME=stock-ccx23-100m-run3 bash clickhouse_vm.sh
CH_PROFILE=tuned OLLY_REF=498eb0e NAME=tuned-ccx23-100m-run3 bash clickhouse_vm.sh

# The hard corpus, each engine on a CCX23
CORPUS=hard OLLY_REF=f4f20b9 NAME=olly-ccx23-hard-100m-iter4 bash olly_vm.sh
CORPUS=hard CH_PROFILE=tuned OLLY_REF=f4f20b9 NAME=tuned-ccx23-hard-100m bash clickhouse_vm.sh

# The comparison
engine/benchmark/compare.py results/olly-ccx23-100m-iter4.json --stock results/stock-ccx23-100m-run3.json --tuned results/tuned-ccx23-100m-run3.json --name ccx23-100m-iter4
```

Run times on the standard corpus: Olly 27 minutes, tuned ClickHouse 84 minutes, stock ClickHouse 105 minutes. On the hard corpus: Olly 51 minutes, tuned ClickHouse 106 minutes.
