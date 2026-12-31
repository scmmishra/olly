# Brief for build agents

Read this whole file before you start. Then read the files it names.

## The project

Olly Engine is a single-node telemetry (logs and traces) storage and query engine, written in Blood. The spec is `SPEC.md`. The architecture is `docs/PLAN.md` (section 8 overrides earlier sections). The exact query meaning is `docs/SEMANTICS.md`. The shared types are in `core/` (namespace `olly.core`): read `core/types.blood`, `core/rowbuf.blood`, `core/query.blood`, `core/eval.blood` and `core/core_tests.blood` first. They compile and pass, and they show working Blood style.

The main checkout is `/Users/shivammishra/scmmishra/olly/engine`. It is one Blood package named `olly`. Each area has its own folder and namespace: `core/` = `olly.core`, `otlp/` = `olly.otlp`, `seg/` = `olly.seg`, `oracle/` = `olly.oracle`, and so on.

## Blood

Blood is pre-alpha (0.0.28) and you have not used it before. Do not guess syntax. Before you write code:

1. Read the skill: `/Users/shivammishra/.local/share/mise/installs/github-anomalyco-blood/0.0.28/share/skill/SKILL.md`, then `references/language.md` and `references/traps.md` beside it. `references/errors.md` explains compiler error codes.
2. Read the scout notes that match your task. They hold verified snippets, measured numbers and pitfalls: `docs/notes/storage.md` (files, sync, checksums, zstd, crash simulator), `docs/notes/codec.md` (protobuf, JSON, search, regex, maps, sorting, property tests), `docs/notes/server.md` (http server, shared state, tasks, signals; may not exist yet).
3. Look things up with `blood guide <topic>`, `blood map --sig '<glob>'`, `blood show --docs <symbol>`.

Rules that save time:

- Compile early and often. Write a small piece, run `blood check <your folder>`, then continue. Fix the first error first; later errors are often echoes.
- `let` is mutable. There is no `let mut`, no `as` casts (`x.to_u64()`), no `+` on strings.
- A parameter is a read borrow unless marked `mut` or `move`. Write `f(mut x)` and `f(move x)` at the call.
- To return a slice of a parameter: `-> [u8] from { b }`.
- Integer `+ - *` trap on overflow. Put `@overflow(wrap)` on hash and hot arithmetic functions where wrapping is intended.
- `Vec.sort()` is slow on big data; see `docs/notes/codec.md` for the fast sorts.
- Mark exported items `pub` and helpers `priv`. A `priv fn Type.method` is only visible in its own file; use a free `priv fn` for helpers shared across files of one namespace.
- Tests go in sibling `*_tests.blood` files in the same namespace.

## How to work

Other agents are editing other folders of the same package at the same time. A syntax error in any file blocks every `blood` command in that checkout, so do not develop in the main checkout.

1. Make a private copy: `rm -rf /Users/shivammishra/scmmishra/olly/.work/<your-name> && cp -R /Users/shivammishra/scmmishra/olly/engine /Users/shivammishra/scmmishra/olly/.work/<your-name>`.
2. Work only in your own folder(s) inside the copy. Do not change `core/`, `package.blood` or another agent's folder. If you need a change in `core/` or a new package dependency, stop and say so in your final report; do not work around it silently.
3. Test with `blood test <your folder>` and `blood check <your folder>` in the copy. Use `blood test --release <folder>` for slow tests.
4. When your tests pass, copy your folder(s) into the main checkout (`cp -R`), then run `blood test <your folder>` there once. If it fails because of a syntax error in a file that is not yours, wait a minute and retry, up to five times.
5. Do not commit. Do not run `git` commands that change anything.

## Quality bar

- No stubs, no `TODO` placeholders that return fake values, no skipped tests. If something cannot be done, leave it out and report it.
- Every on-disk structure has a checksum, and every read verifies it. Corrupt input returns an error. It never traps and never returns wrong data.
- Untrusted input (network bytes, files) must never trap the process: check lengths before indexing.
- Hot paths avoid per-row heap allocation and hidden clones (see the clone table in `references/traps.md`).
- Keep functions short and names plain. Comments say what the code cannot: invariants, formats, reasons.
- Disk is tight (about 15 GB free). Keep scratch data under 1 GB and delete it when done.

## Final report

End with a short report: what you built (files, public API with signatures), what the tests cover and their result (paste the final `blood test` line), measured numbers if you measured any, anything you left out or are unsure about, and any change you need from another area.
