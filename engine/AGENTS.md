This is a Blood package (`package.blood` + `.blood` files).
Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide list` for all topics.
Run `blood check` and `blood test` after edits (both auto-sync disk).

## Use what Blood offers

Before you write a helper or a check by hand, look for it in Blood: `blood guide list` for topics, `blood map 'std.NAME.*'` for the standard library, `blood pkg search WORD` for packages. Blood changes often, so trust the installed guide over memory.

Use a feature when it catches a bug or removes code. Do not add one only because it exists.

| When | Use | Guide |
|---|---|---|
| Two numbers of one type can be swapped by mistake, such as a row and a byte offset | A one-field `@derive(Copy)` struct for each. `type A = u64 where ..` checks only the range, and the compiler accepts one such type for another. | `language` |
| A comment says what a caller must pass, or what a function returns | `requires` and `ensures` | `language` |
| Two fields can contradict each other | An `enum` with one variant per valid state | `style` |
| A hot function must not allocate or copy | `@budget` on a private wrapper in a test. It stops inlining, so keep it off the hot function. | `perf` |
| Code touches files, time, randomness or the network | `needs` and a service, so that a test can provide a fake | `effects` |
| Code must hold for any input | A test with `(seed: u64, mut t: std.Tape)` | `testing` |
| Code writes files that must survive a crash | `std.sim.sim_fs_cut_sweep` | `testing` |
| A loop over bytes is slow in a profile | `std.simd` | `perf` |

- `requires`, `ensures` and range types also run in release builds, and a violation stops the program. Use them for our own mistakes. For input from a request or a file, use `fails`.
- Measure before and after a change to a hot path: `blood profile ENTRY --save TAG`, then `--compare TAG`.
- Run `blood lint` after edits and read its findings on the lines you changed.
