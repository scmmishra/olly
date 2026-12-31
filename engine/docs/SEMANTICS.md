# Query semantics

This file is the contract between the engine, the brute-force oracle and the HTTP API. Code that disagrees with it is wrong. The types are in `core/query.blood` and `core/types.blood`. The reference row evaluator is `core/eval.blood`.

## Rows

Logs and spans share one row shape (`olly.core.Record`).

| Slot | Logs | Spans |
|---|---|---|
| `ts` (i64 ns) | `time_unix_nano`, or `observed_time_unix_nano` when it is 0 | `start_time_unix_nano` |
| `seq` (u64) | ingest sequence, unique per row | same |
| `dur` (i64 ns) | 0 | `end - start`, 0 if negative |
| `num1` (u8) | `severity_number` | `kind` |
| `num2` (u8) | 0 | `status.code` |
| `trace_id` | 16 bytes or empty | same |
| `span_id` | 8 bytes or empty | same |
| `parent_id` | empty | `parent_span_id`, 8 bytes or empty |
| `service` | resource attribute `service.name` (string) | same |
| `name` | `severity_text` | span `name` |
| `body` | log body (string, or JSON text for other types) | `status.message` |
| attrs | see below | see below |

An id of the wrong length, or all zero bytes, is stored as empty.

Attribute keys:

- Resource attributes: `resource.<key>`. `service.name` is moved to the `service` slot and not kept as an attribute when it is a string.
- Scope: `scope.name`, `scope.version` (strings, only when non-empty) and scope attributes as `scope.<key>`.
- Record attributes: the bare key.
- If the same key appears twice in one row, the first value wins.

Attribute values are `Str`, `Int(i64)`, `Float(f64)` or `Bool`. An OTLP array, kvlist or bytes value is stored as `Str` holding its JSON text (bytes as a base64 JSON string). An empty AnyValue is skipped.

All strings are valid UTF-8. Ingest replaces invalid sequences with U+FFFD.

## Field names in the JSON API

`ts`, `duration`, `trace_id`, `span_id`, `parent_span_id`, `service`, `body`, `name`, `num1`, `num2` work for both signals. Aliases:

- Logs: `severity_number` = `num1`, `severity_text` = `name`.
- Traces: `kind` = `num1`, `status_code` = `num2`, `span_name` = `name`, `status_message` = `body`.
- Both: `resource.service.name` = `service`.

Any other name is an attribute key, used exactly as written.

`attr:<key>` always means the attribute `<key>`, also when the key is a field name or an alias: `"attr:name"` is the attribute `name`. Only the first `attr:` is removed, so the attribute `attr:x` is written `"attr:attr:x"`.

## Field values and "missing"

- `ts`, `dur`, `num1`, `num2` are always present, as `Int`.
- `trace_id`, `span_id`, `parent_id` are missing when empty. In group keys and output they are lowercase hex strings.
- `service`, `name`, `body` are missing when empty. Otherwise they are `Str`.
- An attribute is missing when the row has no such key.

## Filters

A filter is two-valued. There is no NULL.

**`Cmp { field, op, value }`**

1. If the field is missing, the result is false, for every `op` including `Ne`.
2. Kinds: `Int` and `Float` are the number kind. `Str` and `Bool` are their own kinds.
3. If the field's kind differs from the value's kind, the result is true for `Ne` and false for every other `op`.
4. Numbers: `Int` with `Int` compares as i64. Any other mix compares as f64. If either side is NaN, only `Ne` is true.
5. Strings compare by bytes (`std.bytes.cmp`).
6. Bools support `Eq` and `Ne`. Other ops are false.

**`In { field, values }`**: true when `Cmp` with `Eq` is true for at least one value.

**`IdEq { field, id }`**: for `trace_id`, `span_id`, `parent_id`. True when the id is present and its bytes equal `id`. The JSON parser turns `eq` on an id field into `IdEq`, `ne` into `And(Exists, Not(IdEq))`, and `in` into `Or(IdEq...)`. Other operators on id fields are a bad query. An id value in JSON is a hex string; hex of the wrong length is a bad query.

**`Exists(field)`**: true when the field is not missing.

**String searches** apply only when the field value is a `Str` (never to ids, numbers or bools). On a missing or non-string value they are false.

- `Contains { needle, ci }`: the bytes of `needle` occur in the value. An empty needle matches every string value.
- `Prefix { needle, ci }`: the value starts with `needle`.
- With `ci`, comparison ignores ASCII case only (`A`-`Z` equal `a`-`z`). Other bytes must be equal. The parser lowercases the needle.
- `Token { token }`: some token of the value equals `token`, ignoring ASCII case. A token is a maximal run of token bytes: ASCII letters, ASCII digits, `_`, and every byte >= 0x80. If `token` is empty or contains a non-token byte, the result is false.
- `Regex { re }`: the pattern `Query.patterns[re]` matches somewhere in the value (unanchored), with the `regex` package's syntax. A pattern that does not compile is a bad query.

**`And`**, **`Or`**, **`Not`**: plain boolean logic. Empty `And` is true. Empty `Or` is false.

## Time range and retention

A query sees rows with `start <= ts < end`. Rows older than the retention cutoff (`now - ttl`) are not visible, even if their file still exists.

## Row queries

- Total order: (`ts`, `seq`). `order_desc` reverses it.
- The result has at most `limit` rows.
- `cursor` is the (`ts`, `seq`) of the last row of the previous page. The query returns only rows strictly after it in the requested order.
- `next` is set to the last returned row's (`ts`, `seq`) when the result has exactly `limit` rows. Otherwise it is none.
- Returned attributes are sorted by key bytes.

## Aggregation queries

`aggs` is non-empty. `limit`, `cursor` and `order_desc` are ignored.

**Group key.** One entry per `group_by` item.

- `Field(f)`: the field's value (`Int` for the numeric slots, hex `Str` for ids), or none when missing.
- `Bucket(w)`: `Int(ts - (((ts mod w) + w) mod w))`, the floor of `ts` to a multiple of `w`. `w <= 0` is a bad query.
- Values group by kind and value. `Int(1)` and `Float(1.0)` are different groups. All NaN floats are one group. `-0.0` and `0.0` are the same group (key reported as `0.0`).
- With no `group_by` there is exactly one group with an empty key, even when no row matches.

**Group order.** Groups are sorted by key, entry by entry: none < `Bool` (false < true) < numbers < `Str`. Numbers compare by value. On a tie `Int` comes before `Float`. NaN comes after every other number. Strings compare by bytes.

**Aggregates.** Every result is an `f64` or none.

- `Count` with no field: the number of rows in the group.
- `Count` with a field: rows where the field is not missing.
- `CountDistinct(field)`: distinct (kind, value) pairs among non-missing values. `Int(1)` and `Float(1.0)` count as two. Never none; 0 when empty. The engine is exact up to 16,384 distinct values per group. Above that it may answer an estimate within 2% of the exact count.
- `Sum`, `Min`, `Max`, `Avg`: over the field's number values (`Int` and `Float`), each converted to f64. Non-number values, missing values and NaN are skipped. None when no value contributed. The sum adds f64 values, so there is no integer overflow.
- `Quantile(q)`, `0 <= q <= 1`: over the same values. Sort ascending, n values, answer the value at index `max(1, ceil(q * n)) - 1`. None when n = 0. The engine is exact up to 4096 values per group. Above that it may use a sketch with relative value error at most 1%.

A query that would hold more than 1,000,000 groups, or pass its memory budget, fails with `MemoryExceeded`.

## JSON forms

Query (every key except `signal` is optional):

```json
{
  "signal": "logs",
  "start": 0,
  "end": 1767139200000000000,
  "filter": {"and": [
    {"eq": ["service", "api"]},
    {"gte": ["http.status_code", 500]},
    {"in": ["severity_text", ["ERROR", "FATAL"]]},
    {"exists": "trace_id"},
    {"contains": ["body", "timeout"]},
    {"icontains": ["body", "timeout"]},
    {"prefix": ["body", "GET "]},
    {"iprefix": ["body", "get "]},
    {"token": ["body", "error"]},
    {"regex": ["body", "user_[0-9]+"]},
    {"not": {"eq": ["env", "dev"]}},
    {"or": [{"lt": ["duration", 1000]}, {"ne": ["ok", true]}]}
  ]},
  "order": "desc",
  "limit": 100,
  "cursor": "1767139199000000000:42",
  "group_by": ["service", {"bucket": 60000000000}],
  "aggs": [{"fn": "count"}, {"fn": "avg", "field": "duration"}, {"fn": "quantile", "field": "duration", "q": 0.99}],
  "timeout_ms": 5000,
  "max_memory_bytes": 268435456,
  "id": 7
}
```

`id` is a caller-chosen unsigned integer. A running query with a non-zero `id` can be cancelled by that id. 0 or absent means it cannot.

Comparison operators: `eq`, `ne`, `lt`, `lte`, `gt`, `gte`. Aggregate functions: `count`, `count_distinct`, `sum`, `min`, `max`, `avg`, `quantile`. A JSON number without `.`, `e` or `E` that fits i64 is an `Int`; any other number is a `Float`.

Row result:

```json
{"rows": [{"ts": 1, "seq": 7, "service": "api", "severity_number": 9, "severity_text": "INFO", "body": "...",
           "trace_id": "hex", "span_id": "hex", "attributes": {"http.status_code": 200}}],
 "next_cursor": "1:7"}
```

Missing fields are left out. Logs use `severity_number`, `severity_text`, `body`. Spans use `kind`, `status_code`, `name`, `status_message`, `parent_span_id`, `duration`. `next_cursor` is left out when there is no next page.

Group result:

```json
{"groups": [{"key": ["api", 1767139140000000000], "values": [12, 3.5, null]}]}
```

A missing key entry or aggregate is `null`. NaN and infinities are written as `null`.

Errors: `{"error": {"code": "bad_query", "message": "..."}}` with codes `bad_query`, `timeout`, `cancelled`, `memory_exceeded`, `integrity`, `io`.

## Clarifications

- **Int against Float in group order:** compare exact values, not values rounded to f64. Convert to f64 only when that is exact; otherwise compare the integer with the float's integer part and then the fraction.
- **Float sums:** `Sum` and `Avg` depend on the order of addition. Tests compare them with a relative tolerance of 1e-9.
- **Time buckets** must not trap for any `ts`, including values near `i64.MIN`. Use wrapping arithmetic there.
- **`limit: 0`** returns no rows and no `next`.
- **`group_by` without `aggs`** is a row query; `group_by` is ignored.
- **String searches on id fields** are refused by the JSON parser and are false in the evaluators.
- **JSON numbers in results:** a float always prints with a `.` or an exponent (`1.0`), so it stays distinct from an integer.
- **Limits at ingest:** attribute keys up to 4096 bytes, at most 65,535 attributes per row and 65,535 distinct keys per batch. `service` and `name` are cut at 65,535 bytes on a character boundary. A record over a limit is rejected and counted.
- **Not stored:** span events, span links, `trace_state`, flags, dropped counts, schema URLs and log `event_name`.
