# Blood 0.0.28: storage layer notes
Host: Apple M1 Pro, macOS, APFS, 97% full disk. All timings are release builds (`blood build`).
Everything here was compiled and run unless it is marked **UNVERIFIED** (not run) or **DOC** (read in `blood show` docs or std source).
Nothing was run on Linux. Disk timings are noisy: runs differed by up to 2x.
Scratch sources: `/tmp/olly-scout/storage/*.blood` and `/tmp/olly-scout/storage-ffi/` (temporary).

## 0. Decisions this supports
- Write all storage code against `needs { std.sys.Fs }`. The same code runs on `SystemFs`, `MemFs` and `SimFs`, and on worker threads. No FFI is needed except for free disk space.
- Acknowledge only after `Fs.sync(fd, .Stable)`. On macOS `.Ordered` is a write barrier and does not make data durable.
- One stable sync costs 4 to 7 ms at p50 here. Group commit is required.
- After creating or renaming a file, call `Fs.sync_dir_os(dir)`. The simulator does lose the file without it.
- Use `std.hash.crc32` (40 GB/s) or `xxh64` (14 GB/s) for blocks. `crc32c` is slower (4.9 GB/s).
- std has a crash simulator (`std.sim.SimDisk` + `std.sys.SimFs`) with torn writes, EIO and ENOSPC. Use it for Gate 2.
- `kv` is an embedded LSM with a WAL written in Blood. Its source and tests are a good reference.

## 1. File I/O
Every op below needs only `std.sys.Fs`, which is in `std.sys.Host`, and every op `fails { std.sys.IoError }`.
```text
Fs.open(path: str, how: std.sys.OpenHow) -> std.os.Fd          // linear Fd, mode 0644, close-on-exec
Fs.close(move fd) | Fs.close_quiet(move fd)                    // close_quiet cannot fail: use it in defer
Fs.write_all(fd, bytes: [u8])                                  // loops over short writes
Fs.write_at(fd, at: u64, bytes: [u8]) -> u64                   // pwrite, refused on Append fds
Fs.sync(fd, how: std.os.SyncMode)                              // .Stable | .Ordered
Fs.sync_dir_os(dir: std.path.OsPath)                           // fsync a directory
Fs.read_at(fd, at, len, mut into: std.bytes.Bytes) -> u64      // pread, APPENDS to into, short only at EOF
Fs.read_exact_at(fd, at, len) -> Vec<u8>                       // short read fails IoKind.UnexpectedEof
Fs.read(path) -> Vec<u8> | Fs.read_into(path, mut Bytes) | Fs.read_text(path) -> str  (also fails Malformed)
Fs.size(fd) -> u64 | Fs.stat(path) -> Stat | Fs.stat_fd(fd) -> Stat   // Stat { kind, len, modified, inode, nlink, .. }
Fs.list(dir) -> Vec<std.sys.DirEntry>                          // DirEntry { name, kind, hidden }
Fs.rename(from, to) | Fs.remove(path) | Fs.remove_tree(path) | Fs.make_dir_all(path) | Fs.exists(path) -> bool
Fs.truncate(fd, len)
Fs.write_atomic(path, bytes: [u8])                             // temp + rename, NO fsync
Fs.write_durable(path, bytes: [u8], mode: SyncMode)            // temp + sync + rename + dir sync
Fs.write(path, bytes: Vec<u8>)                                 // also durable (temp + fsync + rename + dir sync)
Fs.mmap_ro_fd(fd) -> std.ReadMap | Fs.mmap_ro_os(path: OsPath) -> std.ReadMap
Fs.try_lock_path(path) -> Option<Fs.Lock>, Fs.Lock.release(move l)   // single-process guard for the data dir
```
`OpenHow`: `Read`, `ReadWrite`, `ReadWriteCreate`, `Truncate`, `Append` (creates), `CreateNew` (fails `Exists`), `ReadWriteCreateNew`, and more.
`std.sys.AtomicFile` is the streaming form of `write_durable`: `create(path, mode: u32)`, `write_all`, `commit_durable(move f, mode)`, `abort(move f)`. Verified on `MemFs`. Create it with mode `420` (0644). It is linear and `defer`/`errdefer abort(move f)` before a commit fails with `use_after_move`. Instead: `let r = try f.write_all(b)`, then `if r is .Err(e) { abort(move f); fail e }` (two lines), then commit.
```blood
/// ReadMap.close fails std.os.Errno; this wrapper makes it usable in a defer.
pub fn unmap(move m: std.ReadMap) {
    let _ = try m.close()
}
pub fn tour(dir: str) needs { std.sys.Fs } fails { std.sys.IoError, std.Malformed } {
    std.sys.Fs.make_dir_all(dir)?
    let path = std.path.join(dir, "wal-0001.log")
    let fd = std.sys.Fs.open(path, .Append)?
    defer std.sys.Fs.close_quiet(move fd)
    std.sys.Fs.write_all(fd, b"hello world")?
    std.sys.Fs.sync(fd, .Stable)?
    std.sys.Fs.sync_dir_os(std.path.OsPath.from_str(dir))?
    let rfd = std.sys.Fs.open(path, .Read)?
    defer std.sys.Fs.close_quiet(move rfd)
    let part = std.bytes.Bytes.new()
    let n = std.sys.Fs.read_at(rfd, 6, 5, mut part)?     // n == 5, "world"
    let m = std.sys.Fs.mmap_ro_fd(rfd)?
    defer unmap(move m)
    let v: [u8] = m.view_of()                            // zero-copy view
    let crc = std.hash.crc32(v[0..5])
    std.sys.Fs.rename(path, std.path.join(dir, "seg-0001"))?
    std.sys.Fs.write_durable(std.path.join(dir, "MANIFEST"), b"v2", .Stable)?
    for e in std.sys.Fs.list(dir)? { let is_file = e.kind is .File }
    std.sys.Fs.remove_tree(dir)?
}
```
**What the sync modes do** (std source):

| Mode | macOS | Linux |
|---|---|---|
| `.Stable` | `fcntl(F_FULLFSYNC)`, falls back to `fsync` if the filesystem has no such flush | `fsync` |
| `.Ordered` | `fcntl(F_BARRIERFSYNC)`, same fallback. Ordering only, not durable | `fdatasync` |

**Threads:** `std.sys.Fs` is a `shareable` service. Calls work inside `std.tasks.PoolTasks` workers, and blocking calls release the worker slot (DOC). Verified: 8 parallel `write_durable` calls in 50 ms total, and concurrent `read_exact_at` on one shared `Fd`.
```blood
provide { std.tasks.PoolTasks } {
    let oks = std.tasks.par_map(ids) { i => (try std.sys.Fs.write_durable("$dir/f$i", b"x", .Stable)).is_ok() }
}
```
**Per-call cost (no sync, page cache):**
- `write_all`: 128 B 1.7 us (74 MB/s), 1 KB 3.2 us (322 MB/s), 16 KB 1076 MB/s, 64 KB 1068 MB/s, 1 MB 1329 MB/s.
- `read_at` 64 KB random with a reused `Bytes`: 5.6 us, 1 allocation in 20,000 calls. `Fs.stat`: 1.4 us. `Fs.read` whole file: 8.5 GB/s.
- crc32 over an mmap: 12 GB/s on the first pass, 53 GB/s on the second.

Buffer small records in a `Bytes` and issue one `write_all` per batch.

**Pitfalls**
- `Fd` and `ReadMap` are linear. A `?` between open and close gives `linear_not_consumed`. Fix: put `defer std.sys.Fs.close_quiet(move fd)` on the line after `open`. You can still use `fd` after the `defer`.
- `read_at` appends. Call `out.clear()` first when you reuse the buffer.
- `SystemFs.list` sorts by name. `MemFs.list` does not (it returned `seg-0001` before `MANIFEST`). Sort it yourself in code that depends on order.
- `Fs.list` silently skips names that are not UTF-8 (DOC). `list_lossless` returns them.
- `mmap_ro_*` is for files that nobody writes (DOC). Map sealed segments only. On `MemFs`/`SimFs` the map is a snapshot copy.
- `Fs.write` creates files with mode 0600. `open` and `write_durable` use 0644 (DOC).

**Needs `std.os.Libc`** (so an `ffi: Ffi {}` entry in the manifest): `std.os.preallocate(fd, len)`, `std.os.Fd.pread(fd, mut buf: [u8], offset)`. **UNVERIFIED**. `Fs.read_at` covers the pread case.
`std.sys.advise_file` and `std.sys.set_file_nocache` need only `Fs`. **UNVERIFIED**.

## 2. I/O errors
```text
pub struct std.sys.IoError { kind: std.sys.IoKind, path: str }
pub enum std.sys.IoKind { NotFound, Denied, Exists, NotDir, IsDir, Invalid, Other { code: i32 }, NotEmpty,
                          TimedOut, BrokenPipe, UnexpectedEof, WouldBlock, NotPermitted }
kind.message() -> str     std.sys.io_of(code: i32, path: str) -> IoError     e.with_path(label) -> IoError
```
ENOSPC and EIO have no variant of their own. They arrive as `Other { code }`. Compare with `std.os.ENOSPC`, `std.os.EIO`, `std.os.EROFS`, `std.os.EFBIG`.
```blood
pub fn classify(e: std.sys.IoError) -> str {
    match e.kind {
        .NotFound => "notfound",
        .Other { code } if code == std.os.ENOSPC => "enospc",
        .Other { code } if code == std.os.EIO => "eio",
        .Other { code } => "errno $code",
        _ => e.kind.message(),
    }
}
let r = try std.sys.Fs.write_all(fd, buf)               // Result<(), IoError>
if r is .Err(e) { let full = e.kind == std.sys.IoKind.Other { code: std.os.ENOSPC } }
```
**Real ENOSPC** (tested on 24 MB HFS+ and APFS disk images; EIO was tested only in the simulator):
- `write_all` fails with `Other { code: ENOSPC }`.
- A later `sync(.Stable)` returned ok. `Fs.truncate` to a lower length worked, and appends then resumed.
- A tiny `write_durable` still succeeded after a 64 KB append had failed. Do not infer "full" for all sizes from one failure.
- In this test the file size after the failure was exactly the last good offset. Do not rely on that: `write_all` loops over short writes, so a partial tail is possible. Track the good length and truncate back.

**Pitfalls**
- Errors from fd-based calls (`write_all`, `sync`) have `path == ""`. Add the path with `e.with_path(path)`.
- `std.os.EDQUOT` does not exist. Hardcode the number if you want quota errors to mean "full" (69 on macOS, 122 on Linux; **UNVERIFIED**).
- `try f()` works only when `f` has one failure type. With two you get `type_mismatch: try wraps exactly one failure`. Fix: `let r: Option<T> = try f()`, or `try { .. } catch { A { .. } => .., B { .. } => .. }`.
- After a failed fsync the kernel may drop dirty pages. Treat it as fatal for that file and do not retry the sync. `SimFsFaults.drop_dirty_on_sync_eio` models this.

## 3. Binary encoding
```text
Bytes / Vec<u8>:  push_u{16,32,64}_{le,be}(x)    put_u{16,32,64}_{le,be}(at, x)   // put only inside 0..len
Bytes: push_bytes([u8]) push_str(str) reserve(n) resize(n, fill) clear() truncate(n) into_vec(move b) view_of() view_range(a, b)
std.bytes.load_u{32,64}_le(d: [u8], at: u64) -> u32/u64
std.bytes.store_u64_le_slice(mut dst: [u8], at: u64, v: u64)
std.bytes.Reader.new(d: [u8]): u8() u16_le() u32_le() u64_le() i64_le() -> Option<..>, take(n) -> Option<[u8]>, skip(n), seek(at), pos(), remaining()
bind.varint_len(x: u64) -> u64    bind.put_u64_varint(mut dst, at, x) -> u64    // returns the END offset, not the length
```
LEB128 readers and writers for `Vec<u8>` are in the `binfmt` package (`push_uleb128`, `read_uleb128`). **UNVERIFIED**.

Verified WAL frame and recovery scan:
```blood
pub fn frame(payload: [u8]) -> Vec<u8> {
    let b = std.bytes.Bytes.with_capacity(8 + payload.len())
    b.push_u32_le(payload.len().to_u32())
    b.push_u32_le(std.hash.crc32c(payload))
    b.push_bytes(payload)
    b.into_vec()
}
pub fn recover(d: [u8]) -> u64 {           // number of valid frames
    let r = std.bytes.Reader.new(d)
    let n: u64 = 0
    while r.remaining() >= 8 {
        let len = (r.u32_le() ?? 0).to_u64()
        let crc = r.u32_le() ?? 0
        if len == 0 { break }                // zero-filled tail: crc32c of nothing is 0, so it would pass
        let .Some(p) = r.take(len) else { break }
        if std.hash.crc32c(p) != crc { break }
        n += 1
    }
    n
}
```
This scan stops at the first bad frame. It does not tell a torn tail from a flipped bit in the middle, which the spec needs (see `kv`, section 9).

**`Vec<u64>` to `[u8]` and back:** I found no reinterpret or cast API. The copy loops are as fast as memcpy (64 MB, warm pages):

| Method | MB/s |
|---|---|
| `Bytes.push_u64_le` in a loop after `reserve` | 12,000 |
| `store_u64_le_slice` into a pre-sized slice | 30,500 |
| `std.simd.u64x8.load_slice(xs, i).store(mut dst, i * 8)` | 29,600 |
| `std.simd.u64x8.load(d, i * 8).store_slice(mut out, i)` | 26,600 |
| `std.slice.copy_bytes` (memcpy baseline) | 28,900 |

Use the plain loop. The compiler makes it as fast as the SIMD form:
```blood
for i in 0..xs.len() { std.bytes.store_u64_le_slice(mut dst, i * 8, xs[i]) }
```
For `i64` columns, `std.i64.cast_unsigned(x)` and `std.u64.cast_signed(x)` keep the bits.
The first pass over freshly allocated pages was about 2 to 3 times slower. Reuse buffers.

**`@derive(bind.Pack)`:** writes fields in order as canonical varints, ZigZag for signed integers, and length-prefixed strings.
```blood
@derive(bind.Pack, Eq)
pub struct Header { magic: u32, version: u16, rows: u64, min_ts: i64, name: str }
let out: Vec<u8> = []
h.pack(mut out.items)                         // pack wants buf<u8>; Vec.items is that buf
let r = bind.reader(out)?                     // fails bind.TooLarge
let back: Header = bind.Pack.unpack(out, mut r)?   // fails std.Malformed
bind.finished(out, r)?                        // rejects trailing bytes
```
- That header took 13 bytes. Truncated input was refused.
- It suits manifests and footers of variable size. It does not suit fixed-offset headers, because the size depends on the values.
- It has no checksum and stores no field names or tags, so adding a field changes the format. Put a magic, a version, a length and a CRC around it.
- Pitfall: `let out: buf<u8> = []` fails with `type_mismatch: this [] has no element type`. Use a `Vec<u8>` and pass `mut out.items`.

## 4. Checksums and hashes
64 MB buffer, one thread. The crc32 and crc32c results match the standard test vectors.

| Function | MB/s |
|---|---|
| `std.hash.crc32(d: [u8]) -> u32` (IEEE) | 39,900 to 45,900 |
| `std.hash.xxh64(d: [u8], seed: u64) -> u64` | 13,700 to 14,000 |
| `std.hash.crc32c(d: [u8]) -> u32` | 4,900 |
| `std.hash.wyhash(d: [u8], seed: u64) -> u64` | 4,800 |
| `std.hash.blake3(d: [u8]) -> [u8; 32]` | 1,660 |
| `std.hash.fnv1a(d: [u8]) -> u64` | 760 |

- Incremental forms: `crc32_from(crc, d)`, `crc32c_from(crc, d)`, and the structs `Xxh64` and `WyHash` with `new(seed)`, `update(mut h, d)`, `finish(h)`. Only the two `_from` functions were run.
- There is no xxh3 or xxh128 in std. `lz4.xxh32` exists in the `lz4` package.
- x86-64 speeds may rank differently. Measure on the Gate 3 host before you freeze the format.

## 5. Compression
```text
std.compress.zstd.compress(input: [u8]) -> Vec<u8>
std.compress.zstd.compress_with_scratch_into(input, mut scratch: CompressScratch, mut out: Vec<u8>) -> u64    // appends
std.compress.zstd.compress_options_with_scratch_into(input, EncodeOptions { window_log, checksum, content_size }, mut scratch, mut out) -> u64
std.compress.zstd.decompress(input, max_out: u64) -> Vec<u8> fails { std.compress.zstd.Error }
std.compress.zstd.decompress_with_scratch_into(input, max_out, mut scratch: DecompressScratch, mut out) -> u64 fails { Error }
std.compress.zstd.Dict.parse(raw) fails { Error } | Dict.raw_content(bytes) | compress_with_dict(input, dict) | decompress_with_dict(input, dict, max_out)
std.compress.zstd.Encoder / Decoder                                                                          // streaming, UNVERIFIED
std.compress.gzip.compress_level(input, level: u8) -> Vec<u8> | gzip.decompress(input, max_out) fails { std.compress.gzip.Error }
lz4.compress_block_into(src, mut scratch: lz4.CompressScratch, mut out) -> u64 fails { lz4.Error }
lz4.decompress_block_into(src, max_out, mut out) -> u64 fails { lz4.Error }
```
64 MB of synthetic JSON log lines: 6 services, 4 message templates, a random 128-bit hex trace id per line. One thread, round trips checked.

| Codec | Block | Compress MB/s | Decompress MB/s | Ratio |
|---|---|---|---|---|
| zstd | 64 KB | 369 | 1415 | 4.85 |
| zstd | 256 KB | 455 | 1738 | 5.12 |
| zstd | 1 MB | 421 | 1738 | 5.03 |
| lz4 | 64 KB | 699 | 3207 | 2.87 |
| lz4 | 1 MB | 911 | 3133 | 2.91 |
| gzip 1 | 64 MB | 815 | 2194 | 5.02 |
| gzip 6 | 64 MB | 209 | 2175 | 5.71 |
| gzip 9 | 64 MB | 102 | 2221 | 5.90 |

- **zstd has no compression levels.** The options are `window_log` (clamped to 10..=23), `checksum` and `content_size`. Changing `window_log` from 17 to 23 moved the ratio only from 4.74 to 4.95.
- For comparison, the C `zstd` CLI on an 8 MB sample of the same generator: level 1 gave 1579 MB/s at 5.35, level 3 gave 514 MB/s at 4.87, level 6 gave 150 MB/s at 5.17. So Blood's encoder is roughly at level 3, and slower than C level 1 on this data.
- gzip level 1 beat zstd here on compress speed, decompress speed and nearly on ratio. The data is synthetic. Repeat the test on real telemetry before you choose a codec.
- The C `zstd` CLI decoded a Blood frame byte for byte. A dictionary from `zstd --train` loaded with `Dict.parse`. Blood has no trainer that I found.
- Dictionaries help only small blocks: at 4 KB the ratio went from 3.54 to 4.66 (109 MB/s), at 16 KB from 4.61 to 4.93 (213 MB/s).
- A small `max_out` returned `Error.OutputTooLarge`. Truncated input returned an error.
- `lz4` is marked "early" in the package list. Add it with `blood pkg add lz4`.

## 6. Append throughput
Append 64 KB random blocks to one file. Two runs each.

| Case | MB/s | Sync p50 | Sync p99 |
|---|---|---|---|
| 1 GB, no sync | 606 / 1590 | | |
| 1 GB, `.Stable` every 8 MB | 484 / 608 | 11.6 / 9.8 ms | 51 / 26 ms |
| 1 GB, `.Ordered` every 8 MB | 896 / 681 | 6.2 / 5.0 ms | 48 / 67 ms |
| 2000 x 64 KB, `.Stable` each | 14 / 8 | 4.0 / 6.7 ms | 7.6 / 17 ms |
| 2000 x 64 KB, `.Ordered` each | 120 / 128 | 0.36 / 0.32 ms | 2.3 / 2.4 ms |

- One WAL file therefore gets about 150 to 250 stable commits per second on this laptop. Batch many requests into each sync.
- Worst single sync was 118 ms. Ingest latency targets must allow for it.
- `write_durable(.Stable)` syncs the file and then the directory. Its latency alone was not measured.

## 7. Testing storage code
**`std.sys.MemFs`:** the `Fs` code I wrote for section 1 ran unchanged on it, including `sync`, `sync_dir_os`, `rename`, `truncate`, `read_at`, `write_at`, `mmap_ro_*` and lock files. An open fd survives rename and remove. It has no crash model.

**`std.sim.SimDisk` + `std.sys.SimFs`:** this is the crash simulator. The disk keeps a live tier and a durable tier. `Disk.crash(seed)` keeps, drops or tears unsynced bytes, and lands or drops unsynced directory entries. The disk outlives the `SimFs` provided inside it, which models a restart:
```blood
test "synced frames survive power loss" {
    for seed in 0..64 {
        provide { std.sim.SimDisk } {
            let acked: u64 = 0
            provide { std.sys.SimFs } { acked = ingest(5)? }
            std.sim.Disk.crash(seed)
            provide { std.sys.SimFs } {
                assert recover(std.sys.Fs.read("/db/wal")?) >= acked
            }
        }
    }
}
```
Verified in 64 seeds: synced frames always survived, an unsynced tail was lost in some and torn in others. Without `sync_dir_os` a new file vanished in some seeds.

Faults: `std.sim.Disk.faults(std.sim.SimFsFaults { eio_at: 3, space: 0 })`.

| Field | Effect (0 or false: off) |
|---|---|
| `eio_at` | the Nth write, sync or truncate fails EIO |
| `space` | a write that grows total bytes past this fails ENOSPC |
| `ordered_volatile` | `.Ordered` becomes a barrier only, as on macOS. Verified: data can be lost. **Default false makes `.Ordered` durable, so turn it on** |
| `short_write_at` | a prefix lands, then EIO (DOC) |
| `drop_dirty_on_sync_eio` | failed sync loses dirty pages (DOC) |
| `read_eio_at`, `meta_eio_at`, `eintr_mask`, `subsector_tear` | (DOC) |

`eio_at` and `space` are required in the literal (`missing_struct_field` without them). The other fields can be left out.

**Cut sweep:** `std.sim.sim_fs_cut_sweep()` stops an operation before and after every mutating call, then crashes it with several seeds. A `write_durable` manifest swap gave 5 edges and 176 checks, all passed.
```blood
priv layer std.sim.CutSweepTarget.Manifest: std.sim.CutSweepTarget needs { std.sys.Fs } {
    fn setup() fails { std.sys.IoError } {
        std.sys.Fs.make_dir_all("/db")?
        std.sys.Fs.write_durable("/db/M", b"old", .Stable)?
    }
    fn run() fails { std.sys.IoError } { std.sys.Fs.write_durable("/db/M", b"new", .Stable)? }
    fn verify() -> bool fails { std.sys.IoError } {
        let d = std.sys.Fs.read("/db/M")?
        d == b"old" || d == b"new"
    }
}
test "cut sweep" {
    provide { std.sim.SimDisk, std.sys.SimFs, std.sim.CutSweepTarget.Manifest } {
        assert std.sim.sim_fs_cut_sweep()?.passed()
    }
}
```
**Custom forwarding layer.** This works over `MemFs`, over the real filesystem, and from `PoolTasks` workers. The trailing `..` forwards every op you do not override:
```blood
pub layer std.sys.Fs.FailNth(nth: u64): std.sys.Fs needs { std.sys.Fs } {
    let writes: Atomic<u64> = Atomic.new(0u64)
    fn write_all(fd: std.os.Fd, bytes: [u8]) fails { std.sys.IoError } {
        let n = writes.fetch_add(1, .SeqCst) + 1
        if n == nth {
            std.sys.Fs.write_all(fd, bytes[0..bytes.len() / 2])?   // torn write
            fail std.sys.io_of(std.os.ENOSPC, "")
        }
        std.sys.Fs.write_all(fd, bytes)?
    }
    ..
}
test "enospc" { provide { std.sys.SystemFs, std.sys.Fs.FailNth(3) } { scenario("/tmp/wal")? } }
```
- A layer `let` needs a type. `let writes = Atomic.new(0u64)` fails with `syntax_error: a layer's let needs a type`.
- `write_durable` and `write_atomic` go through your `write_all`, `sync` and `close`, but use `open_mode_os`, `rename_os`, `remove_os` and `sync_dir_os`. Override the `_os` ops to intercept those steps (DOC). Verified: a failed `write_all` inside `write_durable` left the old file and no temp file.
- `Fs.write` is one op. It does not pass through your `write_all` (verified). Use `write_durable` in engine code so that faults reach it.

**`verify` package** (`blood pkg add verify --test`): property tests, model checking and shrinking. I found no filesystem or disk faults in its public API. Those are in `std.sim`. `kv`'s `sim_nemesis_tests.blood` shows how to drive both from one tape.

Not covered by any of this: SIGKILL of a real process, and real device reordering. A SIGKILL harness needs `std.sys.Process`. **UNVERIFIED**.

## 8. Free space and directory size
std has no `statfs`, `statvfs` or free-space call. I searched the signatures. Two options work:

**(a) Sum file sizes** with `Fs.list` + `Fs.stat(..).len` (1.4 us per stat). For `--max-disk-bytes`, compute it once at startup, then keep a counter as segments are added and deleted. It counts logical bytes, not allocated blocks.

**(b) `statvfs` through FFI.** Verified: the result was within the normal drift of `df`, and a missing path returned an error. The manifest needs `ffi: Ffi { symbols: ["statvfs"] }`.
```blood
@repr(C) @derive(Copy)                      // macOS layout: 32-bit block counts.
pub struct StatVfsMac { f_bsize: u64, f_frsize: u64, f_blocks: u32, f_bfree: u32, f_bavail: u32, f_files: u32,
                        f_ffree: u32, f_favail: u32, f_fsid: u64, f_flag: u64, f_namemax: u64 }
pub shareable extern service StatVfs {
    fn statvfs(path: std.ffi.CStr, mut out: StatVfsMac) -> i32 fails { std.os.Errno } = "statvfs"
}
// call: provide { std.mem.Arena } { let _ = StatVfs.statvfs(std.ffi.CStr.from_str(path)?, mut st)? }
// free = st.f_bavail.to_u64() * st.f_frsize       wire it in main: provide { StatVfs } { .. }
```
Linux glibc uses 64-bit counts and extra trailing fields, so it needs its own struct. **UNVERIFIED**. Free space is only a hint: ENOSPC handling is still required.

## 9. `kv` package
- Embedded LSM key-value store in pure Blood. Add it with `blood pkg add kv --caps Fs`. A plain `pkg add` stops and asks for the capability.
- Main calls: `kv.KvDb.open(dir)`, `put`, `get`, `delete`, `write_batch`, `scan`, `scan_prefix_each`, `snapshot`, `flush`, `compact`, `close`. `KvDb` is linear.
- It is durable: WAL-first, `.Stable` sync by default (`Async`, `Ordered` and `Stable` are configurable), checksummed tables, atomic manifest swap. Verified: a `put` survived 8 simulated crashes.
- Limits (README): one writer handle per directory, no range delete, keys up to 65,535 bytes. The missing range delete makes it a weak fit for time-based retention. It could hold small metadata. Its performance was not measured.
- Reference code is in `~/.cache/blood/v1/pkgs/19af6909*/`: `wal.blood`, `manifest.blood`, `crash_tests.blood`, `sim_nemesis_tests.blood`. The README explains how it separates a torn tail (truncate) from corruption (refuse to open). The spec needs the same distinction.

## Does NOT exist or does NOT work
- zstd compression levels.
- `IoKind` variants for ENOSPC or EIO, and the constant `std.os.EDQUOT`.
- `statfs`, `statvfs` or free space in std.
- A cast between `Vec<u64>` and `[u8]`.
- xxh3 or xxh128.
- `.Ordered` as a durability guarantee on macOS.
- Disk faults in the `verify` package (use `std.sim`).

**CLI notes**
- `blood check` and `blood test` take file paths, and `blood build` takes the entry name (`blood build storage.tput.main -o tput`).
- `blood map --sig` globs: `*` works, character classes like `[NID]` do not.
