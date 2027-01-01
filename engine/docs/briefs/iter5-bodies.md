# Spec: iteration 5, bodies

One agent implements this whole spec. Read `docs/AGENT_BRIEF.md` first, then this file to the end, before you write code.

## Goal

Olly must be at least 2x ahead of a tuned ClickHouse on every query, on ingest and on disk, on two corpora. After iteration 4 it is, on the standard corpus. On the hard corpus it loses four queries and is under 2x on ingest and on disk (`benchmark/REPORT.md`, "A harder corpus"). Every one of those comes from one cause: a row group with too many message shapes stores its bodies as plain strings.

This iteration removes that cause, and makes a fetch of a few rows read only what it needs.

Two parts, six phases, in this order. Each phase ends green and measured before the next one starts. Start part B only when part A is done.

Part A, bodies and fetch:

1. Measure.
2. A variable may be a span of several tokens.
3. One catch-all template for the bodies that do not repeat.
4. A fetch reads the parts it needs.

Part B, bytes and ingest:

5. Addresses as bytes, and span columns that follow from the trace.
6. A flush that encodes once and keeps up under queries.

## Where things stand

The VM numbers are from `benchmark/REPORT.md`: 4 vCPUs, 100M logs and 100M spans, Olly at commit `f4f20b9`. Check each claim in the code before you build on it.

**Shapes.** `build/ollybench sample --corpus hard --signal logs --rows 16384 --total-rows 10000000 | python3 scripts/body_shapes.py` counts the message shapes of one row group of 16,384 log lines under different rules:

| Rule | Standard: shapes | Standard: rows in shapes of 16+ rows | Hard: shapes | Hard: rows in shapes of 16+ rows |
|---|---|---|---|---|
| A token with a digit is a variable (the first pass, `core/split.blood`) | 2,413 | 61% | 13,294 | 0% |
| Every token may be a variable (the most the merge pass can reach, `seg/merge.blood`) | 612 | 91% | 7,633 | 17% |
| And tokens joined by one space or `, ` are one span | 441 | 95% | 3,241 | 58% |
| And a quoted string is one span (measured with a one-off script, not in `body_shapes.py`) | not measured | not measured | 891 | 86% (94% in shapes of 4+) |

- **The cap is 4,096 templates in a full row group** (`template_cap` in `seg/writer.blood`). The hard corpus has 7,633 at best, so `put_body` stores every body of the row group as a plain string column.
- **What makes the shapes:** a run of 5 to 14 words, a URL path of any depth, a user agent, an IPv6 address with any number of groups, a JSON wrapper. The merge pass joins only templates with the same separators and the same number of tokens, so each length is a shape of its own.
- **Even the standard corpus has 612 shapes per row group for 62 real ones**, and 149 of them have one row.

**What plain bodies cost on the hard corpus.**
- **Search.** The body index finds the row groups. To find the rows, Olly expands all bodies of each one. `rare_token` takes 407 ms hot and `rare_phrase` 434 ms. ClickHouse takes 145 and 150 ms.
- **Counting.** `count_common_substring` reads every body: 12.7 s hot. ClickHouse takes 8.1 s. On the standard corpus the same query takes 0.9 s, because templates decide most rows.
- **Disk.** Logs take 118.3 bytes per row. ClickHouse takes 147.3. On the standard corpus Olly takes 35.7.
- **Ingest.** A hard log row costs 11.8 us of server CPU, against 4.8 us on the standard corpus. `put_body` splits the bodies, merges templates, fails the cap, rebuilds every body and then runs the string column path, which tries templates again. Hard logs load at 308,634 rows/s. ClickHouse loads 218,831.

**Fetch.**
- `open_chunk` in `seg/reader.blood` copies a whole chunk and hashes all of it, also when a query needs 8 rows. A chunk has one checksum, in the footer.
- Triage on the standard corpus is 4x to 14x ahead hot and needs 10x. `spans_by_trace_id` is 4.8x ahead and needs 5x. The index lookup is no longer the cost. The fetch is.
- `service_errors_newest_100` on the hard corpus takes 50 ms hot at p95 and 11 ms at p50. ClickHouse takes 28 ms.

**Under ingest with slow queries.** On the hard corpus at half of its own peak, the background load reached 142,920 logs/s of 160,489, and RSS rose to 4.1 GB. Queries ran the whole time, and the gate (`seg/gate.blood`) gives a flush half of the cores while a query runs.

**Other bytes.**
- `put_ipv4` gives up on a column when one value is not IPv4. The hard corpus mixes IPv4 and IPv6.
- Hex values of one even length up to 254 characters are already stored as bytes (`hex_chars` in `seg/slots.blood`). The 32 and 64 character ids of the hard corpus miss that only because their bodies are plain.
- A stream of variables becomes a word list only with at most 255 different values of at most 64 bytes (`MAX_WORDS`, `MAX_WORD`). A stream of user agents or of word runs does not fit.
- Spans take 30.7 bytes per row on the standard corpus and 37.4 on the hard one. ClickHouse takes 58.5 and 66.4, so 2x needs 29.2 and 33.2.

**What a reviewer simulated.** These numbers come from scripts over 16,384 sampled rows, not from the engine. Treat them as a guide and check them with the phase 1 report.
- Making every word run and every quoted string a span, on all templates, makes the standard corpus worse: bodies go from 19.8 to 24.9 bytes per row, and `count_common_substring` scans 9x the bytes. A quoted request line or a quoted UUID becomes opaque text and loses its number and hex forms. So spans must only be used where templates do not already work.
- Spans in stages, word lists of up to 4,096 values and a trigram filter per stream give, on the hard corpus, about 350 templates per row group, 4.5% of rows without a shared shape, bodies of 48 bytes per row against 67 as plain text, and a `count_common_substring` that scans 22% of the bytes.
- Sorting spans by trace id costs more than it saves on the standard corpus (+0.2 bytes per row), because the sparse attributes of an operation no longer lie in runs. It is not in this plan.
- Packing random ids by their alphabet is larger than what zstd does with them. It is not in this plan.

## Targets

You measure on the Mac with short runs (see "How to work"). The VM run comes after you, and is not your job. "Now" is your own baseline run of the unchanged code.

| Measure | Target |
|---|---|
| Row groups of the hard corpus that store bodies as plain strings | none |
| Rows of the hard corpus in the catch-all template | at most 10% |
| Templates per row group, standard corpus | at most 300 |
| `rare_token`, `rare_phrase`, hard corpus, hot p50 | at most a fifth of now |
| `count_common_substring`, hard corpus, hot p50 | at most a quarter of now |
| `service_errors_newest_100`, hard corpus, hot p95 | at most a third of now |
| The five triage queries and the two trace lookups, standard corpus, hot p95 | at most half of now |
| Log bytes per row, hard corpus | at most 100 |
| Span bytes per row | at most 29.2 standard, 33.2 hard |
| Log ingest rows/s, hard corpus | at least 1.45x now |
| Background load at half of peak, hard corpus | reaches its rate, and RSS stays below now |

Limits that must hold at the end:

- Standard corpus: logs at most 35.7 bytes per row, ingest not slower than now.
- No query's hot p50 more than 10% above now, on either corpus.
- Every query answer equal to the oracle. Zero rows in the `errors` and `wrong` columns of the benchmark.
- All crash tests pass.

Hard logs at 2x would be 73.7 bytes per row. This plan is not expected to reach that: about 46 bytes per row of a hard log are attributes and ids, many of them random. Report the bytes per column at the end, so the next step is clear.

If a target cannot be reached, say what you measured and what blocks it, and go on.

## How to work

- Working copy: `.work/iter5`. Create it with `rsync -a --exclude build --exclude .blood engine/ .work/iter5/` from the repository root. Work only there. Do not edit the main checkout. Do not run `git` commands that change anything. Do not run `hcloud`. The orchestrator merges and commits.
- You own every folder in the copy. Report any new package dependency.
- Scratch data and binaries go under `build/` in your copy. Never use `/tmp`.
- Segment format 6, bumped once. Old segment files need not be readable. The WAL and the batch in memory do not change: the first pass of `core/split.blood` stays as it is, and the flush refines its templates.
- After each phase: run `blood test --release --timeout 600` (all 342 tests and your new ones must pass), run the smoke benchmark if the phase changes a number, then save a snapshot: `tar -czf .work/iter5-snapshots/phase<N>.tgz --exclude .blood --exclude build -C .work iter5` from the repository root. If you are cut off, the snapshot is what survives.
- **Keep benchmarks short and quick.** A final benchmark runs after you on a VM. Build with `blood build -o build/olly && blood build olly.bench.main -o build/ollybench`. Smoke run: `python3 bench/run.py --server build/olly --tool build/ollybench --data-dir build/scratch/bench --name iter5-phase<N> --log-rows 2000000 --span-rows 500000 --days 1 --seed 1`, and the same with `--corpus hard`. Run one 10M + 2M run per corpus before you start and one at the very end. No other long runs. Do not repeat a run to polish a number. If the Mac is noisy, say so and move on.
- `blood test` refuses `--timeout` together with `--seeds`. Run many-seed tests without `--timeout`.
- Keep the code small. When a new path replaces an old one, delete the old one, its tests, its comments and its constants in the same phase. Update `docs/PLAN.md` section 8, `docs/SEMANTICS.md` only if a rule of a query changes (none should), and the layout comments.
- Nothing may be keyed to a benchmark query, a corpus, or the name of a field or a service. A rule for bodies must be stated in terms of bytes, tokens and counts.

## Part A

### Phase 1: measure

Add to `seg/bench` a report per corpus, and keep it: for a flushed segment, the row groups with plain bodies, the templates per row group before and after the merge pass, the rows per template (1, 2 to 3, 4 to 15, 16 and more), and bytes per row of every column, the indexes and the footer. Run it on both corpora before you change anything. Phases 2, 3 and 5 are judged by it.

Also measure, for the fetch of 100 rows and of one trace on the standard corpus: bytes read, bytes hashed, bytes expanded, and the share of the time in each.

### Phase 2: a variable may be a span

Today a variable is one token. Let a variable also be a span of bytes that holds separators, so that shapes that differ only in the length of a run become one.

The templates:

1. **Two marks.** `VAR_MARK` (0xFF) stays a variable of one token. A new `SPAN_MARK` (0xFE) is a span. UTF-8 text holds neither byte. Every rule that is exact for one token stays as it is, and the number and hex forms are never tried on a span.
2. **Spans in stages, in `seg/merge.blood`.** First the merge that exists. A template that has many rows after it is final. Only the others go on: a run of tokens joined by one space or by `, ` becomes a span, and so does everything after the first line break. Only the templates that still have few rows go on again: a quoted string becomes a span. State each rule and each threshold in terms of bytes and counts. Add a kind of span only when the phase 1 report shows that it removes shapes.
3. **A span starts and ends at a token boundary.** Static text next to a mark is then still a separator.
4. **A span may swallow variables** that the first pass made. Put their values back into the span, so a body reads back byte for byte.
5. **The result depends on the texts and their order alone**, as now.

The variable streams, in `seg/slots.blood`:

6. **A word list may hold up to 4,096 values of up to 512 bytes**, with two index bytes above 255 values. A stream of user agents or of word runs then becomes a small dictionary.
7. **A trigram filter per stream** of text or words above a set size, in the head of the stream. A search skips a stream that cannot hold the needle.

The search:

8. **Derive every rule of `query/text.blood` again** from `docs/SEMANTICS.md`: when a template decides a row, when it is enough to search the variables, when a row must be rebuilt. A token search must find a token inside a span, so a hit counts when the bytes on both sides are not token bytes. A needle of several tokens may lie whole inside a span.
9. **Search the spans before a rebuild.** A piece of the needle that a template does not hold in its static text must be in a variable of the row. Narrow the rows by a search of the variable streams for that piece, and rebuild only what is left. Without this, every template with a span is rebuilt, and on the hard corpus that is every row.
10. **The body index holds every token and every trigram inside a span**, with the flag of a variable (`body_part` in `seg/textindex.blood`).

Test each search rule with its nearest unsound case: a token at the start, in the middle and at the end of a span, a needle that covers a separator inside a span, a needle that starts in static text and ends in a span, a span next to a one-token variable, mixed case, bytes from 0x80 on, an empty span, a body that holds the bytes of a mark.

Proof: the phase 1 report on both corpora. The differential tests with many seeds. The search queries of the smoke benchmark, and on the standard corpus bytes per row and `count_common_substring`, which must not get worse.

### Phase 3: one catch-all template for the bodies that do not repeat

Remove the choice between templates and a plain string column for a whole row group. No new format is needed.

1. **A row group always stores bodies as templates.** A template stays when it has enough rows, by one constant. The bodies of all other templates go to one template that is a single `SPAN_MARK`: the whole body is its one variable.
2. **That template has a text stream of its own**, cut into frames as text streams already are, so a fetch of one body expands one frame.
3. **Bound the template list by bytes.** What does not fit goes to the catch-all template, so a hostile row group cannot fill the footer or the template blob.
4. **Delete the plain body path**: `template_cap` and the fallback in `put_body`, `BodyCol.is_template` and `BodyCol.text`, `Segment.read_text`, and every branch that asks whether a row group has templates. The string column path keeps its own rule for attributes and no longer sees bodies.
5. A count that only the catch-all template and templates that match every row decide needs no template ids: add the stored counts and the hits of the stream.

Proof: the phase 1 report: no row group with plain bodies, at most 10% of hard rows in the catch-all template. The hard search and count queries of the smoke benchmark. Bytes per row.

### Phase 4: a fetch reads the parts it needs

1. **A checksum per part**, in the part table. The checksum of a chunk in the footer stays and covers the part table, so it still names the content of the chunk. `share_chunk` and the source keys of derived columns rely on that. Damaged bytes still return an error from every read.
2. **Parts of bytes that do not compress are cut like the others.** `store_raw` in `seg/parts.blood` joins such parts into one, so a span id column or a stream of hex values is one part of hundreds of KB, and a reader of 8 rows takes all of it.
3. **No copy of a chunk before decoding, and no zero fill of its raw length.** Slice the held bytes, and keep the expanded parts side by side.
4. **A fetch of rows by rank reads and expands only the parts that hold them**, for every column and for the variable streams. It skips the columns that have no value in the runs of those rows, and the order column when it does not need it.
5. **A fetch of few rows runs on one thread** with one scratch space. A trace lookup checks the dictionary of trace ids before it decodes anything else of a row group.
6. Do not load the template blob of a segment for a fetch. The templates of the row group are a few KB.
7. Check the cold state: many small reads must not be slower on a cold disk than one larger read. Join reads that lie close together.

Proof: the phase 1 fetch numbers before and after. The triage and trace queries of the smoke benchmark on both corpora. The corruption tests on every part.

## Part B

### Phase 5: addresses as bytes, and span columns that follow from the trace

1. **An attribute column of IP addresses holds IPv4 and IPv6 together**, as bytes with a flag per value. It replaces the IPv4 encoding. A value that is not in its canonical text form stays text, so every value reads back byte for byte.
2. **A parent id is stored as "the n-th earlier span of the same trace"**, not as a distance in rows. The trace ids are read before the parents already.
3. **A column may be derived from the trace id column**, with a bitmap of the rows that have a value. A user id or a user agent is the same for all spans of a trace.

Do not add a form for long hex values, and do not pack ids by their alphabet. See "Where things stand".

Proof: bytes per row per column, before and after, on logs and spans of both corpora. The corruption tests on each new form.

### Phase 6: a flush that encodes once and keeps up

1. **Three places compress twice.** `emit_ints` in `seg/writer.blood` packs the dictionary of a column again to compare two layouts of its ids. `emit_split` runs a whole template pass on a column whose values have no separator, and then drops it. `pack_one` in `seg/parts.blood` compresses a part a second time with padding when the first try did not shrink it. Decide each from cheap statistics, and keep a second try only where the phase 1 report shows that it saves bytes.
2. **One pass over a body.** After phases 2 and 3 there is no rebuild and no second split. Check with a profile that the body stage of a hard row group costs at most 1.5x that of a standard one.
3. **A flush can speed up again.** A worker that leaves because a query runs is gone for the rest of the file (`worker_leaves` in `seg/gate.blood`, `write_file`). Let it wait and come back when no query runs, or when the rows that wait for a flush pass a set share of the memory limit. State the share and test it.
4. **Write the row groups of a file as they finish**, in order, so a flush does not hold the encoded bytes of a whole segment.
5. Check what the 4.1 GB were. A query that runs for 25 s holds a snapshot, and the batches of that snapshot stay in memory after their flush without being counted. If that is the cause, count them, and say so in the report.

Proof: server CPU per row on both corpora. The phase under ingest at half of peak on the hard corpus.

## Checks that apply to every phase

- The differential tests against the oracle pass with many seeds in a release build.
- Every new on-disk structure has a checksum and length checks. Damaged bytes return an error and never trap.
- No query passes its memory budget.
- Hostile input: a body of several megabytes that is one span, a row group where every body has a different shape, a body that is only separators, a body of 100,000 quoted strings, a column that mixes IPv4, IPv6 and other text, a trace with 100,000 spans, a span whose parent is in another row group. None may trap, and none may make a footer or a template blob larger than a fixed bound.

## Report

Short plain sentences, one fact per sentence.

1. For each phase: what you built, what you dropped and why.
2. The phase 1 report before and after, on both corpora.
3. A table of every benchmark query on both corpora: hot p50 and p95, restart p50, under-ingest p95, for the baseline and the end. Ingest rows/s and server CPU per row. Bytes per row per signal. RSS.
4. The final `blood test` line and the seed counts.
5. Every change in `core/`, in public signatures, in formats, in defaults and in `docs/`. Every new dependency.
6. What you would do next, and anything you are unsure about.
