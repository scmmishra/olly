# Blood notes: decoding, query helpers, testing
Blood 0.0.28, Apple M1 Pro (8 cores), macOS, `blood run --release`, single thread. Every snippet and number comes from code that compiled and ran, unless marked UNVERIFIED or "from source". Timings are 1-2 runs each, so treat them as +/-30%. The spec's reference host is different hardware. Measure again there.

## Decisions in short
| Need | Use | Measured |
|---|---|---|
| OTLP protobuf decode | `proto.Reader`, hand-written walk | 1.5-2.0 GB/s, no per-record allocation |
| OTLP/JSON and NDJSON decode | `std.json.Pull`, not `Cursor` | Pull 0.9 GB/s, Cursor 0.19 GB/s on the same input |
| Substring search | `regex.fast_lit_find_from` or `std.bytes.find`, over the whole column arena | 9-60 or 6-7 GB/s for a rare needle |
| Case-insensitive search | `regex.fast_icase_find_from` | 10-37 GB/s for a rare needle, ASCII folding only |
| Regex filter | `regex.Matcher` + `Scratch`, `budget: .Runtime` | mostly 0.6-3.4 GB/s, worst seen 0.11 GB/s |
| Group by | `Map<Vec<u8>, V>` + `index_of_slice_opt` | 13 ns/row (100 keys), 167 ns/row (1M keys) |
| Numeric scan | plain loop in an `@overflow(wrap)` fn | 0.13-0.19 ns/element |
| Sort | `sort_u64`, `sort_by_key`. Never `Vec.sort()` on big data | 12 ns, 17 ns, 174 ns per element |
| Property tests | `test "x" (seed: u64, mut t: std.Tape)` | shrinks and prints a replay token |

Packages: `blood pkg add proto|regex|sketch`, `blood pkg add verify --test`. All four are pure. `otel` needs `blood pkg add otel --caps Clock,Env,Random`.

## 1. Protobuf (`proto`)
```text
proto.Reader.new(data: [u8], opts: Options) -> Reader fails { Error }         // Reader and Field are Copy
Reader.next(mut r, data: [u8]) -> Option<Field> fails { Error }
Reader.child(r, data, f) -> Reader fails { Error }                            // nested message
Reader.bytes_view(r, data, f) -> [u8]        // zero-copy, no UTF-8 check
Reader.bytes -> Vec<u8>   Reader.string -> str (validates and copies)
Reader.{int32,int64,uint32,uint64,sint32,sint64,bool,enum_i32,fixed32,fixed64,sfixed32,sfixed64,float,double}(r, data, f)
Reader.read_repeated_{fixed64,double,uint64,...}(r, data, f, mut out: Vec<T>)  // packed or unpacked
Field.number(f) -> u32   Field.wire(f) -> WireType   Field.payload(f, data) -> [u8]   Field.raw(f, data) -> [u8]
proto.Writer.new() | with_capacity(n) | from_bytes(move Bytes)   Writer.finish(move w) -> Vec<u8>   .view_of() .clear()
Writer.begin_message(mut w, field) -> u64    Writer.end_message(mut w, field, len_pos)
Writer.{string,bytes,int64,fixed64,double,bool,...}(mut w, field, v)           // omits the default value
Writer.present_{string,bytes,int64,...}(mut w, field, v)                       // always writes
```
```blood
fn read_body(r0: proto.Reader, d: [u8]) -> u64 fails { proto.Error } {
    let r = r0                                  // Reader is Copy; rebind to get a mutable cursor
    let bytes: u64 = 0
    while r.next(d)? is .Some(f) {
        match f.number() {
            1 => {
                let s = r.bytes_view(d, f)?     // zero-copy [u8]; UTF-8 is NOT checked
                if s.is_valid_utf8() { bytes += s.len() }
            },
            5 => bytes += read_body(r.child(d, f)?, d)?,   // nested message; always pass the SAME d
            _ => (),                            // unknown fields: next() skips them
        }
    }
    bytes
}

test "proto" {
    let w = proto.Writer.with_capacity(256)
    let rec = w.begin_message(5)                // returns the length position
    w.string(1, "hello")                        // omits "" / 0 / false
    w.present_int64(3, 0)                       // always written: use inside oneof (AnyValue)
    w.end_message(5, rec)
    let d: Vec<u8> = w.finish()
    let opts = proto.Options { max_message_bytes: 67_108_864, max_depth: 100, max_fields: 1_048_576 }
    assert read_body(proto.Reader.new(d, opts)?, d)? == 5
}
```
Batch of 1000 log records with 10 attributes each: 434 KB. A full walk with UTF-8 checks on values took 220-290 us, which is 1.5-2.0 GB/s. It made 3-4 heap allocations in 500 batches. Encoding the batch, including random data and string formatting, took 0.5-2.2 ms.
- `Options.standard()` caps a message at 4 MiB. A 5 MB body fails with `Fault.MessageTooLarge`. Set `max_message_bytes` from our own ingest limit.
- `max_depth` (100) stops recursive `AnyValue` attacks. 500 nested levels gave `Fault.DepthLimit`, no crash. Keep recursion on `child()` so this applies.
- `max_fields` counts keys per message (from source). The default is 1,048,576.
- Truncated input returns `proto.Error { at, fault }`. I cut a batch at every byte offset. Every cut returned an error and none trapped.
- Partial success works. `next` on the parent has already moved past the record, so wrap the `child` walk in `try { .. } catch { proto.Error { .. } => bad += 1 }` and the loop goes on. Tested with one bad record between two good ones.
- The writer's plain methods omit defaults. For `AnyValue` (a oneof), use `present_*`, or an empty string or a zero int becomes "no value".

### Reusing `otel` for ingest: no
`otel` has protobuf request encoders for logs, traces and metrics (`encode_export_logs_request(ExportLogsRequest) -> Vec<u8>` and so on). The only request decoder is `decode_export_trace_request([u8], options) -> ExportTraceRequest`. Nothing decodes logs or metrics requests, or any OTLP/JSON request.

The trace decoder is the wrong tool for ingest:
- One bad `trace_id` fails the whole request with `Error.InvalidTraceId`. That breaks OTLP partial success.
- A `kvlist` attribute is dropped silently. Mixed-type arrays are dropped too (from source).
- It builds owned structs: about 3 allocations per span. Speed was 0.5-0.7 GB/s.

It is useful as an independent encoder in tests, to check our decoder against payloads we did not write. `AttrValue` has no kvlist variant, so build those payloads with `proto.Writer`.

## 2. JSON (`std.json`)
Two readers, both strict RFC 8259, neither allocates. `Cursor` has random access (`.field("a")?`, `.next_elem()?`, `.next_field()?`) but validates the whole child value at each step, so nested data is scanned again at each level. `Pull` is forward only and reads each byte about once.

| Input | Reader | MB/s |
|---|---|---|
| OTLP/JSON logs, 935 KB, 1000 records x 10 attributes | `Cursor` | 186-191 |
| same | `Pull` | 899-928 |
| NDJSON, 11 keys per line, generic walk, strings unescaped | `Pull` per line | 618-636 |
| JSON array, `read_raw` per element, then a new `Pull` per element | `Pull` twice | 320 |
| Output: `push_str` with escapes + integers | `Bytes` | 1870-1980 |
```text
Pull.new(src: [u8]) -> Pull
enter_object() / enter_array()   next_field_key() -> Option<[u8]>   next_elem_kind() -> Option<Kind>   peek_kind() -> Kind
read_str_raw() -> [u8] (zero-copy, escapes left in)   read_str_bytes(mut scratch: Bytes) -> [u8] (decoded)   read_str() -> str
read_i64/u64/f64/bool/null()   read_raw() -> [u8]   skip_value()   next_doc() -> Option<Kind>   // all fail std.json.Bad
std.json.key_eq(raw: [u8], want: str) -> bool       std.num.parse_i64_bytes([u8]) -> i64 fails { Malformed, Overflow }
std.json.push_str(mut out: Bytes, s: str)           std.json.push_str_bytes(mut out: Bytes, bytes: [u8])
```
```blood
/// Walks any JSON value with keys that are not known in advance.
pub fn walk(mut p: std.json.Pull, mut scratch: std.bytes.Bytes, mut s: Sum) fails { std.json.Bad } {
    match p.peek_kind()? {
        .Object => {
            p.enter_object()?
            while p.next_field_key()? is .Some(k) {   // k is raw: escapes are NOT decoded
                s.bytes += k.len()
                walk(mut p, mut scratch, mut s)?
            }
        },
        .Array => {
            p.enter_array()?
            while p.next_elem_kind()? is .Some(_) { walk(mut p, mut scratch, mut s)? }
        },
        .Str => s.bytes += p.read_str_bytes(mut scratch)?.len(),   // borrows input, or scratch if escaped
        .Number | .Bool | .Null => s.bytes += p.read_raw()?.len(),
    }
}

// NDJSON: split first, so one bad line does not affect the next.
let at: u64 = 0
while at < d.len() {
    let start = at
    let end = std.bytes.next_line(d, mut at)          // strips LF and one CR
    let p = std.json.Pull.new(d.view_range(start, end))
    try { walk(mut p, mut scratch, mut s)? } catch { std.json.Bad { .. } => bad += 1 }
}
```
- OTLP/JSON sends int64 as a string or a number. Check `peek_kind()? is .Str`, then use `parse_i64_bytes(read_str_raw()?)`.
- Raw keys keep escapes (`"a\u0062"`). Compare with `key_eq`, which decodes them. Before you store an unknown key, decode it with `std.json.key_str(raw)?` (owned) or read it with `next_field_key_bytes(mut scratch)?`.
- `Bad` has `at`, `expected` and `found`. That is enough for a per-line error message.
- `Pull` cannot continue after an error, as its position is unknown (UNVERIFIED). For per-record recovery in an OTLP/JSON batch, use `read_raw()` per record and a new `Pull`. It costs a second scan. A JSON syntax error still fails the whole batch.

## 3. Substring search
`std.bytes.find(buf, from, to, needle: [u8]) -> u64` returns an absolute offset, or `to` when there is no match. It is SIMD. 256 MB of log text, needle absent:

| Function | zebra_not_here | deadline exceeded | user_99 |
|---|---|---|---|
| `std.bytes.find` (case-sensitive) | 6.0 GB/s | 6.2 | 7.1 |
| `regex.fast_lit_find_from` (case-sensitive) | 30.4 | 8.8 | 60.5 |
| `regex.fast_icase_find_from` (case-insensitive) | 25.6 | 10.2 | 36.9 |
| own `std.simd` first+last byte, lowercased | 10.1 | 13.4 | 13.4 |

`find_byte` runs at 36 GB/s. Speed depends on how rare the chosen bytes are in the text. `std.bytes.find` has a guard for periodic inputs that keeps it O(n + m) (from the docs). I did not test the `regex.fast_*` functions on hostile input. `fast_lit_pair_new` and `fast_lit_find_from` take the same arguments as the pair below.
```blood
let ip = regex.fast_icase_pair_new(needle)                                  // build once per query
let hit = regex.fast_icase_find_from(d, 0, d.len() - needle.len() + 1, needle, ip)   // returns `starts` when absent
```
The third argument is the number of start offsets, not the end. Guard `needle.len() <= d.len()` or the subtraction traps.

Search the whole arena of a string column. A call per row ran at 1.6 GB/s on 87-byte rows. The arena version ran at 7.8 GB/s with no hits and 1.9 GB/s with hits in 5-50% of rows:
```blood
/// ends[i] is the end offset of row i.
pub fn rows_containing(arena: [u8], ends: [u64], needle: [u8], mut out: Vec<u32>) {
    let n = arena.len()
    let row: u64 = 0
    let at: u64 = 0
    while at < n {
        let h = std.bytes.find(arena, at, n, needle)
        if h == n { return }
        while ends[row] <= h { row += 1 }
        if h + needle.len() <= ends[row] {
            out.push(row.to_u32())
            at = ends[row]
        } else { at = h + 1 }                                               // hit crosses a row boundary
    }
}
```
`std.simd` basics: `u8x32.load_slice(d, i)`, `.splat(x)`, `a == b` and `a > b` give `simd<bool, N>`, `(x & y).bitmask()`, `bits.trailing_zeros()`, `.to_ascii_lower()`. No std function does case-insensitive find. `std.bytes.eq_ignore_ascii_case(bytes, from, to, lit)` only compares.

## 4. Hashing and maps
Keys are `user-<number>`, 10-17 bytes, random access. The key slice itself costs 2-3 ns, which is included.

| Operation (ns) | 1M distinct | 100 distinct |
|---|---|---|
| `Map<Vec<u8>, u64>.insert` | 50 | - |
| `.index_of_slice_opt([u8])` | 166 | 13.8 |
| `Map<str, u64>.insert` | 27 | - |
| `.lookup_bytes([u8])` (clones V) | 107 | 12.1 |
| `Map<u64, u64>.insert` / `.get_view` | 18 / 33 | 5.9 (get) |
| group-by count with `Vec<u8>` keys | 167 | 13.5 |
| own hash table + key arena, insert / lookup | 39 / 183 | 14.4 (lookup) |
| `std.SecureMap<Vec<u8>, _>.index_of_slice_opt` | not measured | 16.6 |

Borrowed `[u8]` lookups made 0 allocations. My own dictionary was not faster on lookup, so start with `Map`. `str` holds up to 23 bytes inline, which helps short keys.
```blood
let g: Map<Vec<u8>, u64> = Map.new()
let ix = if g.index_of_slice_opt(key) is .Some(ix) { ix } else { g.put(key.to_vec(), 0) }   // key: [u8]
let vs = g.values_view_mut()                    // `g.values_view_mut()[ix] += 1` is a syntax error
vs[ix] += 1
```
`put` returns the index. Indexes follow insertion order until `.remove`, so the index can serve as the dictionary id. Read results with `keys_view()` and `values_view()`.
- `Map` and `Set` are not HashDoS-safe (from the docs). Attribute keys and values come from clients. `SecureMap` costs about 3 ns more per lookup at 100 keys. `SecureMap.new()` needs `std.sys.Random` and fails `std.sys.IoError`. `SecureMap.with_key(..)` avoids that need (UNVERIFIED).
- `Map` has no zero-copy lookup from `[u8]` to `view V` for `str` keys. `lookup_bytes` clones V, which is free for integers.

Hash functions, `[u8] -> u64`: `std.hash.wyhash(d, seed)` 5.1 ns short, 4.9 GB/s long. `std.hash.xxh64(d, seed)` 5.2 ns short, 13.8 GB/s long. `std.hash.fnv1a(d)` 7.7 ns short. `std.hash.crc32c(d) -> u32` 4.9 GB/s. `std.hash.blake3(d)` 1.7 GB/s. `std.hash.mix64(u64)` for integers. Blood's `wyhash` does not match other wyhash libraries (from the docs). For hashes stored on disk, prefer `xxh64` for blocks and `crc32c` for checksums.

## 5. Columnar scans
50M `i64` (not 100M, to keep memory under 1.5 GB):

| Loop | ns/element | GB/s |
|---|---|---|
| sum, checked (default) | 0.42-0.47 | 17-19 |
| sum, `@overflow(wrap)`, `for x in xs` | 0.13-0.15 | 52-60 |
| min and max together | 0.19 | 42 |
| count where `x > k`, or sum from bytes with `load_u64_le` | 0.13-0.14 | 57-60 |
| hand-written `u64x8` sum or count | 0.27-0.52 | 15-29 |
| selection vector with `if .. push` (50% match) | 3.5 | |
| selection vector, branchless | 0.46 | |
| copy bytes into `Vec<i64>` | 0.19 | 42 |
- LLVM vectorizes plain loops. My `std.simd` versions were slower. Write plain loops first.
- `for i in 0..xs.len()` with `xs[i]` cost the same as `for x in xs`, so the bounds check is gone or free there.
- **A checked SUM traps.** Summing 50M values near 2^40 stopped the process with `blood trap: integer_overflow`. A query must never do this. Use `@overflow(wrap)`, `checked_add(..)?` (fails `Overflow`), or `f64`. Decide the SUM overflow rule in the query design. There is no `i128`.
- There is no `simd<i64, N>` module. Use `u64xN`. To keep signed order, flip the sign bit (`x.to_u64() ^ (1 << 63)`).

**Reinterpreting `[u8]` as `[u64]`:** there is no safe cast. You do not need one. `std.bytes.load_u64_le(d, at)`, `load_i64_le` and `std.simd.u64x8.load(d, at)` read any alignment. The loop `while i + 8 <= d.len() { s += std.bytes.load_u64_le(d, i); i += 8 }` (one statement per line) runs as fast as a real `Vec<i64>` scan. So scan mmap or decompressed bytes in place. `std.ReadMap.view_of()` gives the `[u8]` (signature seen, UNVERIFIED). `std.ffi.Ptr` needs `std.Unsafe` and an `ffi` package.
```blood
/// Always write, advance only on a match. 7x faster than `if .. push` at 50% selectivity.
@overflow(wrap)
pub fn select_branchless(xs: [i64], lo: i64, mut out: [u32]) -> u64 requires out.len() >= xs.len() {
    let c: u64 = 0
    for i in 0..xs.len() {
        out[c] = i.to_u32()
        c += if xs[i] > lo { 1 } else { 0 }
    }
    c
}
// call: select_branchless(xs, k, mut buf.view_of_mut())  where buf: Vec<u32> = Vec.filled(n, 0)
```

## 6. Sorting and top-k
| Call | Input | Time |
|---|---|---|
| `v.sort_u64()` | 10M random | 120 ms |
| `v.sort_unstable()` | 10M random | 102 ms |
| `v.sort()` | 10M random | **1740 ms** |
| `v.sort_by_key { x => x.0 }` (stable) | 1M `(u64, u32)` | 17 ms |
| `v.sort_unstable_by { a, b => a.ts.cmp(b.ts) }` | 1M struct | 45 ms |
| `v.sort_by { a, b => .. }` | 1M struct | 152 ms |
| top 100 with `BinaryHeap` + `replace_top` | 10M random | 6 ms |
| top 100 with `Vec.insert_top_k(x, 100) { a, b => a > b }` | 10M random | 29 ms |

`std.BinaryHeap<T: Ord>` is a max-heap: `with_capacity`, `push`, `pop() -> Option<T>`, `peek_view()`, `replace_top(move x)`, `into_sorted_vec()`. For the largest k, store `std.Reverse { value: x }` and keep the smallest kept value in a local, so most rows fail one compare. Random input suits this. Ascending input replaces the top on every row and took 178 ms. For `ts DESC`, read blocks newest first. There is no partial sort or nth_element. For descending order: `v.sort_by_key { x => std.Reverse { value: x.ts } }`.

## 7. `regex`
```blood
let m = regex.Matcher.compile("(?i)error.*timeout", regex.CompileOptions { budget: .Runtime })?   // fails regex.Refused
let sc = m.scratch()                            // one per thread, reuse
let row: Vec<u8> = b"ERROR: upstream Timeout"
assert m.is_match_bytes_at_scratch(row, 0, mut sc)
if m.find_bytes_at_scratch(row, 0, mut sc) is .Some(sp) { assert sp.lo == 0 && sp.hi == 23 } else { assert false }
```
Speed on log text, one call per 87-byte row: `error.*timeout` 0.94 GB/s, `user_[0-9]+` 1.16, `(?i)ERROR.*timeout` 0.66, `error|timeout|zebra` 3.4, `\berror\b.*\b200\b` 1.3, `(?m)^2026.*zebra$` 0.60, `(?i)(\w+\s){10,50}x` 0.11. Compile takes 15-600 us, so compile once per query.
- Works: `*? +?`, `\b`, `(?i) (?s) (?m)`, `(?P<n>..)`, `{m,n}`, `\d \w \s`, `[[:alpha:]]`, `\p{L}`. `(?i)` folds Unicode (`É` matches `é`). `.` does not match a newline. `^` means start of input without `(?m)`. Haystacks with invalid UTF-8 work.
- Refused with `regex.Refused { from, to, why }`: backreferences, lookbehind, general lookahead (only `(?!X)` for one symbol). Return `why` to the client as a 400.
- Use `budget: .Runtime` for user patterns. The default refuses `(a|b)*a(a|b){20}`. `.Runtime` falls back to the PikeVM, which is slower. `m.uses_pike()` tells you.
- No CPU budget during matching was found. Check the query deadline between blocks.

## 8. Sketches (`sketch`, marked early)
All of these have `to_bytes() -> Vec<u8>`, `from_bytes([u8])` and `merge(mut a, b)`. All three fail `sketch.Error` where it applies. I checked HLL and KLL through merge and a byte round trip, and Bloom through a byte round trip.

| Sketch | Memory | Bytes on wire | Error | Speed |
|---|---|---|---|---|
| `HyperLogLog.new(10, seed)` | 1 KB | 560 | 3.2% merged | 1.2 ns/add |
| `HyperLogLog.new(12, seed)` | 4 KB | 2.1 KB | 1.6% | 1.4 ns |
| `HyperLogLog.new(14, seed)` | 16 KB | 8.3 KB | 0.8% (2M distinct gave 1,990,214) | 1.8 ns |
| `Kll.new(200, seed)` | 5 KB | 4.3 KB | 0.8% rank error, 99% confidence | 20 ns/add |
| `Kll.new(800, seed)` | 19 KB | 15.7 KB | 0.2% rank error | 19 ns |
| `Bloom.with_fpr(1_000_000, 0.01, seed)` | 1.26 MB | 1.26 MB | 1.006% measured | 6 ns insert and probe |
```blood
let h = sketch.HyperLogLog.new(14, 1)?
h.add_hash(std.hash.wyhash(value, 0))           // also add_bytes, add_u64
h.merge(other)?                                 // same precision and seed, or IncompatibleSketch
let q = sketch.Kll.new(200, 1)?
q.add(12.5)?                                    // f64 only; NaN is ignored
let ps = q.quantiles([0.5, 0.9, 0.95, 0.99])?   // EmptySketch when empty
```
KLL bounds rank error, not value error. For latencies with a long tail, p99 can differ a lot in value. State the Gate 1 tolerance as rank error. KLL takes `f64`, so nanosecond values above 2^53 lose precision. No DDSketch or t-digest was found in `sketch`.

## 9. Testing
```blood
@derive(Eq, Show, std.Draw)
pub struct Rec { pub ts: u64, pub body: str, pub val: Val, pub tags: Vec<str> }   // enums derive Draw too

fn text(mut t: std.Tape, max: u64) -> Vec<u8> { t.vec(max) { mut t => (97 + t.pick(3)).to_u8() } }  // small alphabet: matches occur

test "find equals brute force" (seed: u64, mut t: std.Tape) {
    let h = text(mut t, 200)
    let n = text(mut t, 4)
    assert std.bytes.find(h, 0, h.len(), n) == brute(h, n)
    let r: Rec = t.draw<Rec>()
    assert r == r.clone()
}
```
- Tape calls: `pick(n)`, `uint_span(lo, hi)`, `int_span`, `bool`, `ascii(max)`, `utf8(max)`, `bytes(max)`, `vec(max, elem)`, `draw<T>()`.
- `draw<str>()` gives 92% non-ASCII, 3% empty and up to 69 bytes. That covers the Gate 1 Unicode and empty-string cases. Add your own long strings.
- A plain `blood test` runs only seeds 0-7. In CI use `blood test NAME --seeds 0:2000 --engine native --release` (2000 cases in 1.7 s with compile). `--fuzz 5s` is coverage-guided, VM only, and ran 10,521 cases in 5 s.
- A failure prints a shrunk token. Rerun it with `blood test --replay 'bt1_...' --engine vm`. The test then keeps starting from the failing case until it is fixed.
- A plain tape test does not print `t.show("rec", r)` notes. `verify.property(seed: 494, trials: 500) { mut t => <bool> }` does print them, so use it when you need to see the failing record. Its default shrink budget ran out at 256 replays on a struct, so the case it printed was not minimal.
- `--show-output` needs a native test. With `--engine vm` it is refused.
- Temp dirs: `let t = std.r#test.TempDir.with_prefix("olly")?`, then `defer std.r#test.TempDir.close_quiet(move t)`, then `t.join("a.txt")`. Wrap it in `provide { std.sys.Host }`. `test` is a keyword, so write `r#test`. The value is linear and must be closed.
- Tag tests with `@tag("slow")` above `test`. Skip them with `--skip-tag slow`.
```blood
pub fn bench_find(mut b: std.perf.Bencher) -> u64 {         // `blood bench`; no needs, no fails
    let d = codec.fnd.log_text(1_000_000)                   // setup before the first step() is not timed
    let acc: u64 = 0
    while b.step() { acc = acc.wrapping_add(std.bytes.find(d, 0, d.len(), "zebra_not_here")) }
    acc
}
```
`blood bench` prints median, p95 and peak RSS. `--save TAG` and `--compare TAG` exist (UNVERIFIED). For ad-hoc timing use `std.perf.now_ns()` and `std.perf.heap_allocs()`. Neither needs a service.

## 10. Time and randomness
```blood
test "clock" {
    provide { std.sys.Clock.Test } {
        let a = std.sys.Clock.now()                         // monotonic ns, u64
        std.sys.Clock.Test.advance(std.time.seconds(5))     // moves std.time.wall_ns() (unix ns, i64) too
        assert std.sys.Clock.now() - a == 5_000_000_000
        std.time.sleep(std.time.millis(250))                // advances the test clock, does not block
        assert std.sys.Clock.now() - a == 5_250_000_000
    }
}

let ts = std.time.parse_rfc3339("2026-11-06T22:05:00.125+01:00")?   // Timestamp { ns: i64 }
assert std.time.format_rfc3339(ts) == "2026-11-06T21:05:00.125Z"    // shortest exact form, always UTC

let r = std.rand.seeded(42)                                 // same seed, same stream
let v = r.range_i64(-5, 5)
let names: [str; 3] = ["a", "b", "c"]
let pick: view str = names[r.below(names.len())]            // no choose() helper
```
Also `next()`, `unit()`, `normal()`, `range_u64`, `range_f64`, `shuffle(mut xs)`. `parse_rfc3339` fails `Malformed { at }`. An invalid month gave `at = 5`. There is no Zipf helper. Build skewed keys from `unit()`.

## Compiler errors I hit, and the fix
| Code | Cause | Fix |
|---|---|---|
| `syntax_error` expected comma, newline or } | several struct fields on one line without commas | use commas, or one field per line |
| `syntax_error` compound assignment needs a place | `m.values_view_mut()[i] += 1` | bind the slice with `let` first |
| `untyped_literal` | `for p in [10, 12]`, a tuple list, `"${1.5}"` | `[10u8, 12]`, annotate `let xs: [(u64, u64); 2]`, `1.5f64` |
| `unsupported_type` struct needs `{}` | `fail std.NotFound`, `std.Reverse(x)` | `fail std.NotFound {}`, `std.Reverse { value: x }`. Only enum variants take `(x)` |
| `missing_struct_field` | a field without a default was left out | set it. Check with `blood show --docs TYPE` |
| `type_mismatch` found `std.Vec<?0>` | `let v = Vec.filled(n, 0)` passed as `[u8]` | `let v: Vec<u8> = ..` |
| `type_mismatch` expected `()`, found `str` | `dbg(..)` as the last line of a test | `let _ = dbg(..)` |
| `unknown_field` | used `sp.from` on `regex.Span` | the fields are `lo` and `hi` |
| `duplicate_definition` | `test "walk"` in a namespace that has `fn walk` | give the test another title |

One refused definition does not stop `blood test` from running tests that do not reach it. A `[load]` syntax error stops everything.

## Does NOT exist or does NOT work
- OTLP request decoders for logs and metrics protobuf, or for any OTLP/JSON request.
- A safe cast from `[u8]` to `[u64]`. `simd<i64, N>` helpers. `i128`.
- Case-insensitive find in `std` (it is in `regex`). Partial sort or nth_element (use `BinaryHeap`).
- Regex backreferences, lookbehind and general lookahead.
- `Map` iteration with `for x in m`. Use `for_each`, `keys_view` or `values_view` (from the docs).
- `blood bench` functions with `needs` or `fails` (from the docs).
