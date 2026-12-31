# Brief: body search index and slot dictionaries (`seg/` body encoding and `query/text.blood`)

Agent name: `text-index`. You own the body encoding in `seg/` (`body.blood`, the body parts of `writer.blood`, `reader.blood`, `format.blood`, `materialize.blood`) and the body search in `query/` (`text.blood` and its callers). Read `docs/AGENT_BRIEF.md` first and follow it (private copy at `/Users/shivammishra/scmmishra/olly/.work/text-index`). Read `docs/SEMANTICS.md` (filters: `Contains`, `Prefix`, `Token`, `Regex`), `docs/PLAN.md` section 8 items 8 and 9, all of `seg/body.blood`, `query/text.blood`, `query/text_tests.blood`, and the benchmark corpus generator in `bench/gen_text.blood` / `bench/gen_logs.blood` (this is the corpus that matters; `seg/bench` has a mode that builds it and prints bytes per row per column).

## Why

On 10M benchmark log rows a search that cannot be answered from template static text scans every row group: a rare variable token about 260 to 350 ms, a common substring count about 230 ms. The public ClickHouse numbers we compare with are about 2.0 s for a full `ILIKE` scan and about 40 ms for a token search with its text index, at 100M rows. Linear growth puts us at about 2.5 s at 100M. The body is also the largest column on disk. The four changes below fix both. Do them in this order, measuring after each (bytes per row on the benchmark corpus, and the search latencies from `query/bench`), and keep a change only if it pays.

## Changes

1. **Lazy scan order** (if the query agent has not already done it): for a single-run needle, search the raw variable bytes before decoding template ids, lengths or `first_vars`. Store the variable bytes so they can be read without the lengths.

2. **Per-(template, slot) layout with slot dictionaries.** Today all variables of a row group sit in one blob in row order. Group them by (template, slot): slot `s` of template `t` holds one value per row of that template, in row order. For each slot choose per row group: a dictionary (distinct values plus an id per row) when the slot has few distinct values (at most rows-of-template / 4, and a cap such as 4096), else plain bytes plus lengths. Low-cardinality slots (status codes, methods, ports, small ids) are then answered by testing each dictionary entry once, like dictionary string columns, with no index. High-cardinality slots keep contiguous bytes that one `find` can scan. This should also shrink the body (values of one kind compress together): measure it.
   - The row of a hit is now (template, slot, index within the template's rows): keep a cheap map from that to the row number (rows of each template in row order).
   - `materialize`, `read_body`, `BodyCol.append_row/append_all` and every search path must give exactly the same bodies as before.

3. **Token filter per row group** over the variable values of high-cardinality slots: a blocked Bloom filter (simple, about 12 bits per distinct token) over ASCII-lowercased whole tokens of length >= 4 (split each variable value into token runs with `olly.core.is_token_byte`; a variable is a whole token today, so this is usually the value itself; confirm from the tokenizer). Store all filters of a segment in one blob like the trace index, loaded on first use and cached per `SegFile` (same pattern as the trace index: load outside the lock, document the memory). Expected cost about 2 bytes per row; report the real number.
   Soundness rules (the filter may only prune, never decide a match):
   - `Token(X)`: usable when `len(X) >= 4` and `X` contains an ASCII digit (a token without a digit is never a variable, so it is decided from static text alone). If the filter says absent, no variable of a high-cardinality slot in this row group equals `X`. Static text and slot dictionaries are always evaluated on their own.
   - `Contains(N)`, exact or case-insensitive: usable only for a token run of `N` that is bounded by separator bytes on BOTH sides inside `N` (an interior run), has length >= 4 and contains a digit; then that run must be a whole token of the body, so if it is absent from the filter, from every slot dictionary and from static text, the row group has no match. Never use it for a needle that is a single run (it may be a substring of a longer token) or for the first or last run of `N`.
   - `Prefix` and `Regex`: not usable.
   Write these rules as one small function with a test per rule, including the unsound cases (a single-run needle that is a substring of a variable must still be found).

4. **Trigram filter per row group** (2 KB, 16384 bits) over ASCII-lowercased trigrams of token bytes in the high-cardinality variable bytes. A needle run of token bytes with length >= 3 can only occur inside variables if all its trigrams are present. It prunes substring needles made of letters (the variables are mostly digits and hex, so letter trigrams are rarely set). Use it for `Contains` (exact and case-insensitive), `Prefix` and `Token` on the variable part only; static text and slot dictionaries are still evaluated. Measure how full the filters are on the benchmark corpus; if they saturate (more than half the bits set), size them up or drop this change.

## Rules

- Exactness: the differential tests against the oracle (`blood test query engine --release --timeout 300`, with many seeds, see the query tests for the flags used before) must pass after every change. Add generated cases that hit the new paths: needles that are whole variables, substrings of variables, spans of static and variable text, case variants, needles shorter than 3 and 4 bytes, tokens glued from static text and a variable, and non-ASCII.
- Hostile files: the new structures carry checksums and length checks; damaged ones return an error and never trap (extend the corruption tests).
- Bump the segment format version. Old files need not be readable.
- Keep public signatures used by `store/` and `engine/` unchanged.
- When done, copy `seg/` and `query/` back, run `blood test seg query store engine --release --timeout 300` in the main checkout.

## Report

Bytes per row per column before and after each change (logs and spans, benchmark corpus). Latency before and after for: rare variable token (`token`), the same value with `contains`, an interior-run needle, a letters-only substring that exists only in static text of a few templates, a letters-only substring that exists nowhere, a pure-hex 4-byte substring (worst case), a common substring count. Filter fill rates and false-positive rates measured. The final test lines and seed counts. Anything you dropped and why.
