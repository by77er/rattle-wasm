# This backend against Rust's WebAssembly

Six compute-bound programs, each written twice: in plain Rattle (`bench/NAME/main.rt`), with its helpers
proved never to panic by Rattle's verifier, and in idiomatic Rust (`bench/rust/src/bin/NAME.rs`). Both
print the same. `bench/README.md` says what each proof covers.

| Benchmark | What it exercises |
|---|---|
| `collatz` | integer loops: Collatz steps for every n < 4,000,000 |
| `fib` | calls: naive recursive `fib(41)` |
| `sieve` | `Vec<bool>` indexing: a sieve to 1,000,000, 200 times |
| `sort` | `Vec<u64>` indexing and calls: hand-written quicksort of 1,000,000 numbers, 8 times, then a hash |
| `mandel` | `f64` arithmetic (`MaybeNan<f64>`): Mandelbrot escape counts on an 1800×1800 grid |
| `trees` | allocation: build and walk a depth-16 tree of `Box`es, 200 times |

**What is proved.** Rattle's verifier proves each program's `#[never_panics]` functions free of panics, and
every `+`, `*` and index in them, and in `main`, free of overflow and out-of-bounds access (collatz for the
starting values that `main` uses, below 4,000,000). So their MIR has no overflow tests, and their adds and
multiplies are bare instructions, as in release Rust. This backend's theorem says that the module keeps the
claim that Rattle verified; `tools/verified.sh` compiles the very MIR that the verdict verified. That the
output is right is **not** proved: it is checked by running (`tools/compare.sh`: x86-64, Node, Wasmtime,
workerd and Chrome agree on all six).

**What is measured.** Wall time of the whole process, against **Rust release**, whose arithmetic is
unchecked too. The proofs also show that no index is out of bounds, so the hot loops have no bounds checks;
Rust's keep theirs where LLVM can't remove them. `Rust checked` (release with `overflow-checks = true`) is context only: it is what the legacy
Rust-dialect set, which checks every operator, was compared with.

How each was built:

- **Rust**: rustc 1.97, `--release --target wasm32-wasip1`, `opt-level=3, lto=true, codegen-units=1,
  panic="abort"`, then Binaryen `wasm-opt -O3` (version 134). `rust-checked` is the same with
  `overflow-checks = true`.
- **Ours**: `heavy mid 3 tools/verified.sh`: the stock Rattle verifier (at `3237c1496`) accepts each
  program, then `rattle verdict --mir` writes the MIR it verified, and `OPTIMIZE=1 tools/wasm.sh` compiles
  it as `vNAME` (Rattle's MIR optimizer, which leaves functions with loops out of line; then our two proved passes,
  `Sinking` and `Checks`; then the backend, which keeps values in WebAssembly locals).
- **Native**: the same Rust for x86-64, and Rattle's own x86-64 build of the same MIR (`tools/reference.sh`).

## Wall time

v0.1.8, 23 Dec 2026: `bench/run.sh 9` for each benchmark, the best of 9 runs that took turns (seconds), whole
process. Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). The PC was in use (load average 3 to 5 on 20
threads), and a run may then land on one of its slower cores, so the best run says more than the median;
differences of a few percent are noise. Raw, with the medians: `bench/times/v0.1.8.tsv`.

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust release | Rust checked, Wasmtime (context) | Rust release, Node | **ours, Node** | ours / Rust (Node) | Rust native | Rattle native |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.656 | **0.604** | 0.92× | 1.117 | 1.197 | **0.521** | 0.44× | 0.501 | 0.846 |
| fib | 0.485 | **0.489** | 1.01× | 0.841 | 0.293 | **0.355** | 1.21× | 0.321 | 0.702 |
| sieve | 0.418 | **0.505** | 1.21× | 0.443 | 0.923 | **0.465** | 0.50× | 0.376 | 0.425 |
| sort | 0.580 | **0.676** | 1.17× | 0.593 | 0.598 | **0.731** | 1.22× | 0.520 | 0.617 |
| mandel | 0.489 | **0.494** | 1.01× | 0.484 | 0.669 | **0.850** | 1.27× | 0.470 | 0.586 |
| trees | 0.439 | **0.350** | 0.80× | 0.432 | 0.431 | **0.350** | 0.81× | 0.313 | 0.208 |

What changed since v0.1.4, and where the rest is:

- Values live in WebAssembly locals from a function's start to its end: arguments arrive in them, results of up to 16 bytes come
  back in two words, and no call, copy, system call or pointer access needs them back in the frame first. That is most of `trees`
  and `fib`, whose small functions stored and loaded their homes on every call.
- Functions with loops aren't inlined into others. V8 starts in its quick compiler and can't replace a function that is
  running, so a hot loop inlined into `main` stayed slow: that is most of `collatz` and `sieve` in Node.
- An `if` whose arms only compute is a `select`, which saves `collatz` a branch that the processor can't foresee.
- Words have no mask where a value is known to fit, an option's variant is one comparison, and powers of two divide by shifts.
- No bounds check is left in the hot loops of `sieve`, `sort` or `mandel`: their indexing is proved, and the optimizer drops the
  comparisons. Rust's keep theirs where LLVM can't tell.
- `sort`: the programs differ in one way. Ours fills its vector with a million `push`es; Rust's collects an iterator of a known
  length, which allocates once. Rust with a `push` loop takes about 45 ms longer (0.64 against 0.59 s).
- `mandel`: `2.0 * x` is computed as `x + x`, as LLVM does it, which was the whole difference in Wasmtime. In Node its loops,
  which are all in `main`, stay in V8's quick compiler; in a function of their own they take half the time (edited by hand).
- An optimizer over the finished WebAssembly (`Tidy`, proved) lets a branch take a comparison itself, where V8 tested a 64-bit
  0 or 1 again, and drops values that only pass through a local. That is worth 12 to 47% in Node on `collatz`, `trees`, `sort` and
  `sieve`, and up to 8% in Wasmtime.
- `fib` in Node: V8 lets a function grow by inlining by a factor that rises with the share of small functions in a module (2
  times below 25%, 5 times from 50%). Ours have few, so V8 inlined nothing into `fib`. Now each module has as many empty
  functions as functions, and `fib` takes about two thirds of its time.
- `sieve` in Wasmtime moves by up to 9% with where its inner loop lands in memory: v0.1.6 and v0.1.7 have the same machine code
  for it, at different addresses.

### At v0.1.7

v0.1.7, 23 Dec 2026: `bench/run.sh 9` for each benchmark, the best of 9 runs that took turns (seconds), whole
process. Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). The PC was in use (load average 3 to 6 on 20
threads), and a run may then land on one of its slower cores, so the best run says more than the median;
differences of a few percent are noise. Raw, with the medians: `bench/times/v0.1.7.tsv`.

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust release | Rust checked, Wasmtime (context) | Rust release, Node | **ours, Node** | ours / Rust (Node) | Rust native | Rattle native |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.674 | **0.668** | 0.99× | 1.156 | 1.263 | **1.028** | 0.81× | 0.507 | 0.863 |
| fib | 0.481 | **0.486** | 1.01× | 0.834 | 0.300 | **0.345** | 1.15× | 0.329 | 0.689 |
| sieve | 0.409 | **0.488** | 1.19× | 0.435 | 0.899 | **0.532** | 0.59× | 0.368 | 0.402 |
| sort | 0.546 | **0.671** | 1.23× | 0.566 | 0.584 | **0.825** | 1.41× | 0.505 | 0.585 |
| mandel | 0.500 | **0.474** | 0.95× | 0.491 | 0.678 | **0.884** | 1.30× | 0.476 | 0.603 |
| trees | 0.441 | **0.377** | 0.85× | 0.447 | 0.455 | **0.451** | 0.99× | 0.324 | 0.216 |

What changed since v0.1.4, and where the rest is:

- Values live in WebAssembly locals from a function's start to its end: arguments arrive in them, results of up to 16 bytes come
  back in two words, and no call, copy, system call or pointer access needs them back in the frame first. That is most of `trees`
  and `fib`, whose small functions stored and loaded their homes on every call.
- Functions with loops aren't inlined into others. V8 starts in its quick compiler and can't replace a function that is
  running, so a hot loop inlined into `main` stayed slow: that is most of `collatz` and `sieve` in Node.
- An `if` whose arms only compute is a `select`, which saves `collatz` a branch that the processor can't foresee.
- Words have no mask where a value is known to fit, an option's variant is one comparison, and powers of two divide by shifts.
- No bounds check is left in the hot loops of `sieve`, `sort` or `mandel`: their indexing is proved, and the optimizer drops the
  comparisons. Rust's keep theirs where LLVM can't tell.
- `sort`: the programs differ in one way. Ours fills its vector with a million `push`es; Rust's collects an iterator of a known
  length, which allocates once. Rust with a `push` loop takes about 45 ms longer (0.64 against 0.59 s).
- `mandel`: `2.0 * x` is computed as `x + x`, as LLVM does it, which was the whole difference in Wasmtime. In Node its loops,
  which are all in `main`, stay in V8's quick compiler; in a function of their own they take half the time (edited by hand).
- In Node, a comparison becomes a 64-bit 0 or 1 that is tested again; branching on the comparison itself saves 10 to 15%
  (edited by hand).
- `fib` in Node: V8 lets a function grow by inlining by a factor that rises with the share of small functions in a module (2
  times below 25%, 5 times from 50%). Ours have few, so V8 inlined nothing into `fib`. Now each module has as many empty
  functions as functions, and `fib` takes about two thirds of its time.
- `sieve` in Wasmtime moves by up to 9% with where its inner loop lands in memory: v0.1.6 and v0.1.7 have the same machine code
  for it, at different addresses.

### At v0.1.6

v0.1.6, 23 Dec 2026: `bench/run.sh 9` for each benchmark, the best of 9 runs that took turns (seconds), whole
process. Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). The PC was in use (load average 4 to 8 on 20
threads), and a run may then land on one of its slower cores, so the best run says more than the median;
differences of a few percent are noise. Raw, with the medians: `bench/times/v0.1.6.tsv`.

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust release | Rust checked, Wasmtime (context) | Rust release, Node | **ours, Node** | ours / Rust (Node) | Rust native | Rattle native |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.678 | **0.670** | 0.99× | 1.150 | 1.250 | **1.025** | 0.82× | 0.512 | 0.873 |
| fib | 0.499 | **0.492** | 0.99× | 0.856 | 0.308 | **0.592** | 1.92× | 0.330 | 0.713 |
| sieve | 0.415 | **0.478** | 1.15× | 0.439 | 0.925 | **0.548** | 0.59× | 0.377 | 0.419 |
| sort | 0.569 | **0.682** | 1.20× | 0.592 | 0.619 | **0.874** | 1.41× | 0.533 | 0.606 |
| mandel | 0.502 | **0.564** | 1.12× | 0.497 | 0.688 | **0.928** | 1.35× | 0.488 | 0.605 |
| trees | 0.441 | **0.395** | 0.90× | 0.450 | 0.450 | **0.492** | 1.09× | 0.326 | 0.219 |

What v0.1.5 and v0.1.6 changed, and where the rest is:

- Values live in WebAssembly locals from a function's start to its end: arguments arrive in them, results of up to 16 bytes come
  back in two words, and no call, copy, system call or pointer access needs them back in the frame first. That is most of `trees`
  and `fib`, whose small functions stored and loaded their homes on every call.
- Functions with loops aren't inlined into others. V8 starts in its quick compiler and can't replace a function that is
  running, so a hot loop inlined into `main` stayed slow: that is most of `collatz` and `sieve` in Node.
- An `if` whose arms only compute is a `select`, which saves `collatz` a branch that the processor can't foresee.
- Words have no mask where a value is known to fit, an option's variant is one comparison, and powers of two divide by shifts.
- No bounds check is left in the hot loops of `sieve`, `sort` or `mandel`: their indexing is proved, and the optimizer drops the
  comparisons. Rust's keep theirs where LLVM can't tell.
- `sort`: the programs differ in one way. Ours fills its vector with a million `push`es; Rust's collects an iterator of a known
  length, which allocates once. Rust with a `push` loop takes about 45 ms longer (0.64 against 0.59 s).
- `mandel`: LLVM computes `2.0 * x` as `x + x`, and we don't yet; that is the whole difference in Wasmtime. In Node its loops,
  which are all in `main`, stay in V8's quick compiler; in a function of their own they take half the time (edited by hand).
- In Node, a comparison becomes a 64-bit 0 or 1 that is tested again; branching on the comparison itself saves 10 to 15%
  (edited by hand).
- `fib` in Node: V8 inlines `fib` into itself in Rust's module but not in ours. It lets a function grow by a factor that rises
  with the share of tiny functions in a module (2 times below 25%, 5 times from 50%), and ours has few.

### At v0.1.5

v0.1.5, 23 Dec 2026: `bench/run.sh 7` for each benchmark, the best of 7 runs that took turns (seconds), whole
process. Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). The PC was in use (load average 8 to 17 on 20
threads), and a run may then land on one of its slower cores, so the best run says more than the median;
differences of a few percent are noise. Raw, with the medians: `bench/times/v0.1.5.tsv`.

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust release | Rust checked, Wasmtime (context) | Rust release, Node | **ours, Node** | ours / Rust (Node) | Rust native | Rattle native |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.699 | **0.793** | 1.13× | 1.213 | 1.285 | **1.077** | 0.84× | 0.529 | 0.894 |
| fib | 0.578 | **0.602** | 1.04× | 0.966 | 0.352 | **0.663** | 1.88× | 0.397 | 0.770 |
| sieve | 0.440 | **0.584** | 1.33× | 0.471 | 1.037 | **0.606** | 0.58× | 0.406 | 0.435 |
| sort | 0.599 | **0.725** | 1.21× | 0.634 | 0.637 | **0.916** | 1.44× | 0.544 | 0.627 |
| mandel | 0.510 | **0.577** | 1.13× | 0.513 | 0.696 | **0.995** | 1.43× | 0.490 | 0.614 |
| trees | 0.455 | **0.508** | 1.12× | 0.466 | 0.468 | **0.560** | 1.20× | 0.360 | 0.230 |

Against v0.1.4, in the same session (`min` of 7 rounds, taking turns): trees took 0.40 times as long in Wasmtime and 0.37 in
Node, collatz 0.89 and 0.29, sieve 0.89 and 0.44, sort 0.90 and 0.91, fib 0.67 and 0.75, mandel 1.01 and 0.97.

- Values live in WebAssembly locals from a function's start to its end: arguments arrive in them, results of up to 16 bytes come
  back in two words, and no call, copy or pointer access needs them back in the frame first. That is most of `trees` and `fib`,
  whose small functions stored and loaded their homes on every call.
- Functions with loops aren't inlined into others. V8 starts in its quick compiler and can't replace a function that is
  running, so a hot loop inlined into `main` stayed slow: that is most of `collatz` and `sieve` in Node.
- An `if` whose arms only compute is a `select`, which saves `collatz` a branch that the processor can't foresee.
- No bounds check is left in the hot loops of `sieve`, `sort` or `mandel`: their indexing is proved, and the optimizer drops the
  comparisons. Rust's keep theirs where LLVM can't tell.
- `sort`: the programs differ in one way. Ours fills its vector with a million `push`es; Rust's collects an iterator of a known
  length, which allocates once. Rust with a `push` loop takes about 45 ms longer (0.64 against 0.59 s).
- `mandel`: LLVM computes `2.0 * x` as `x + x`, and we don't yet; that is the whole difference in Wasmtime.

### At v0.1.0

22 Dec 2026, one run of `heavy mid 2 bench/run.sh 5` (all six, all places), median of 5 runs (seconds),
whole process. Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). Load average 5.96, 6.79 before and after (20
threads). Raw: `bench/times/plain.tsv`.

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust release | Rust checked, Wasmtime (context) | Rust release, Node | **ours, Node** | ours / Rust (Node) | Rust native | Rattle native |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.691 | **1.004** | 1.5× | 1.167 | 1.260 | **4.048** | 3.2× | 0.521 | 0.885 |
| fib | 0.611 | **0.909** | 1.5× | 1.030 | 0.442 | **1.044** | 2.4× | 0.378 | 0.810 |
| sieve | 0.436 | **1.383** | 3.2× | 0.465 | 0.959 | **2.378** | 2.5× | 0.394 | 0.437 |
| sort | 0.605 | **1.329** | 2.2× | 0.617 | 0.642 | **1.724** | 2.7× | 0.555 | 0.639 |
| mandel | 0.521 | **0.659** | 1.3× | 0.517 | 0.714 | **1.155** | 1.6× | 0.500 | 0.627 |
| trees | 0.474 | **1.358** | 2.9× | 0.488 | 0.481 | **1.720** | 3.6× | 0.352 | 0.245 |

Ours is 1.3 to 3.2 times Rust release in Wasmtime, and 1.6 to 3.6 times in Node. Rattle's
own x86-64 build of the same programs is within about 1.1–2.2× of native Rust (faster on `trees`), so the
gap is this backend's code.

- `collatz`, `fib` and `mandel` are within 1.5× of Rust release in Wasmtime: their arithmetic is bare, and
  their homes stay in WebAssembly locals, across calls too (main at `0fee28b` has both).
- `sieve` and `sort` keep a bounds check at every index, and `trees` is mostly allocation; these are 2–3× Rust
  release in Wasmtime.

## Legacy: the Rust-dialect set (`bench/legacy`)

Everything below was measured on the earlier main set: the same six programs in Rattle's Rust dialect
(`bench/legacy/*.rt`, `#![dialect(Rust)]`), which checks every `+`, `-` and `*` at run time, as Rust's
debug builds do. Its fair comparison is `rust-checked`. It was retired from the headline on 22 Dec 2026,
when the plain, verified programs above became the main set (`bench/legacy/README.md`). The sections are
kept as they were written, as the history of this backend's speed; "ours" in them means the Rust-dialect
build, and `bench/*.rt` meant what is now `bench/legacy/*.rt`.

How each was built:

- **Rust, state of the art**: rustc 1.97 (cargo 1.97.1), `--release --target wasm32-wasip1`,
  `opt-level=3, lto=true, codegen-units=1, panic="abort"`, then Binaryen `wasm-opt -O3` (version
  134). `rust-checked` is the same with `overflow-checks = true`, as Rattle always checks.
- **Ours**: `tools/wasm.sh` at commit `e7b3e02` (the integrate branch's parts 2–3).
- **Native**: the same Rust for x86-64, and Rattle's own x86-64 build (`tools/reference.sh`).

### Wall time

Median of 5 runs (seconds), whole process, through `heavy mid 2` (nice 12). The PC was busy with
other work: load average 3–13 on 20 threads during the runs; the spread between runs was under 5%
except Node on our modules (up to 10%). Wasmtime 52.0.0 (Cranelift), Node 24.16 (V8). No
hardware counters under WSL, so no instruction counts; static counts are below.

| | Rust native | Rattle native | Rust wasm, Wasmtime | Rust checked, Wasmtime | Rust wasm, Node | **ours, Wasmtime** | **ours, Node** | ours / Rust (Wasmtime) | ours / Rust (Node) |
|---|---|---|---|---|---|---|---|---|---|
| collatz | 0.529 | 0.958 | 0.687 | 1.183 | 1.286 | **3.890** | **6.726** | 5.7× | 5.2× |
| fib | 0.346 | 0.724 | 0.516 | 0.876 | 0.317 | **2.543** | **4.430** | 4.9× | 14× |
| sieve | 0.389 | 0.607 | 0.433 | 0.461 | 0.971 | **26.03** | **119.7** | 60× | 123× |
| sort | 0.547 | 0.678 | 0.640 | 0.784 | 0.634 | **14.63** | **71.45** | 23× | 113× |
| mandel | 0.502 | 0.632 | 0.546 | 0.539 | 0.813 | **5.475** | **19.06** | 10× | 23× |
| trees | 0.331 | 0.221 | 0.463 | 0.465 | 0.470 | **6.230** | **17.71** | 13× | 38× |

Rattle's own x86-64 backend is within 1.2–2.1× of native Rust (and faster on `trees`), overflow
checks included. So the front end and MIR are not the problem: the gap is this backend's code.

Module size (bytes):

| | ours | ours, re-encoded by wabt | ours + `wasm-opt -O3` | ours, all fixes below + `wasm-opt` | Rust + `wasm-opt` |
|---|---|---|---|---|---|
| collatz | 358,340 | 244,063 | 221,892 | 214,098 | 36,446 |
| fib | 356,606 | 243,161 | 221,105 | 213,463 | 36,376 |
| sieve | 628,153 | 380,385 | 333,461 | 294,740 | 36,482 |
| sort | 635,120 | 383,837 | 336,188 | 297,179 | 39,351 |
| mandel | 359,844 | 245,102 | 222,580 | 214,036 | 36,574 |
| trees | 593,684 | 362,354 | 318,325 | 283,867 | 36,552 |

### After change 1: small copies as loads and stores

Branch `proof/copies` (Words `small_copy_code`, proved in `Proof/Commands.antt`): a copy of at most
64 bytes is pieces of 8, 4, 2 and 1 bytes; one piece (1, 2, 4 or 8 bytes) is one `load` and one
`store` from the two addresses, more go through two temporaries with every load before any store
(MIR's `copy` may overlap). Larger copies keep `memory.copy`. Median of 5 runs through `heavy mid 2`
(load 3.6–5.5), with main's shortest LEB128 merged in. "Before" in Wasmtime is the old modules
re-timed in the same session (Node: median of 3).

| | before, Wasmtime | **after, Wasmtime** | gain | before, Node | **after, Node** | gain | after / Rust (Wasmtime) | after / Rust (Node) | `memory.copy`s, before → after | bytes, before → after |
|---|---|---|---|---|---|---|---|---|---|---|
| collatz | 3.749 | **2.619** | 1.43× | 6.883 | **3.408** | 2.0× | 3.8× | 2.7× | 1,760 → 22 | 358,340 → 252,904 |
| fib | 2.493 | **2.589** | – | 4.482 | **2.650** | 1.7× | 4.9× | 8.0× | 1,747 → 22 | 356,606 → 251,982 |
| sieve | 24.85 | **16.19** | 1.53× | 113.1 | **20.12** | 5.6× | 37× | 21× | 3,298 → 31 | 628,153 → 391,629 |
| sort | 14.56 | **10.19** | 1.43× | 65.78 | **12.35** | 5.3× | 17× | 19× | 3,342 → 31 | 635,120 → 395,101 |
| mandel | 5.173 | **3.577** | 1.45× | 13.99 | **9.736** | 1.44× | 7.1× | 14× | 1,766 → 22 | 359,844 → 253,920 |
| trees | 6.174 | **3.885** | 1.59× | 16.51 | **5.171** | 3.2× | 9.1× | 12× | 3,038 → 28 | 593,684 → 372,984 |

Node is now 1.0–2.7× Wasmtime on our modules instead of 1.7–5×: most of V8's excess was the bulk
copies. `fib` gains nothing in Wasmtime (its copies are few and Cranelift's `memory.copy` of 8 bytes
was already cheap there); the rest is cause 2. The sizes after include main's shortest LEB128.
The remaining `memory.copy`s are `move_bytes` and copies over 64 bytes. Raw: `bench/times/copies.tsv`.

### Stage 1a: homes in WebAssembly locals, for bodies that need no memory

Branch `proof/promote` (`Bodies.promoted_for`, `Words.Frame.promoted`, proved in
`Proof/Promoting.antt` and through `Frame.StandsP`): a function's homes of 1, 2, 4 or 8 bytes become
WebAssembly locals when its whole body compiles with them: no call, `with_storage`, special
assignment, store or load through a pointer, or copy of another size. The prologue is unchanged,
then each home is read into its local; `return` writes them back. Otherwise the function is as
before. Median of 5 runs through `heavy mid 2` (load 2.5–4.8), with the small copies merged in.

| | after copies, Wasmtime | **1a, Wasmtime** | after copies, Node | **1a, Node** | functions with promoted homes |
|---|---|---|---|---|---|
| collatz | 2.619 | **2.777** | 3.408 | **3.515** | 24 of 230 |
| fib | 2.589 | **2.544** | 2.650 | **2.681** | 24 of 230 |
| sieve | 16.19 | **17.00** | 20.12 | **22.82** | 56 of 526 |
| sort | 10.19 | **9.900** | 12.35 | **12.80** | – |
| mandel | 3.577 | **4.016** | 9.736 | **10.16** | 24 of 229 |
| trees | 3.885 | **4.316** | 5.171 | **5.395** | – |

No change beyond noise: the hot functions (`steps`, `fib`, the loops) still fall back, most likely because each
has a statement that 1a leaves to memory (calls, or special assignments such as checked arithmetic; not yet confirmed per function).
Stage 1b, which lets every function keep its homes, is what should move these. Raw:
`bench/times/promote-1a.tsv`.

### Stage 1b: homes in locals around calls, specials, storage and returns

Branch `proof/promote`. A call or a special assignment (checked arithmetic's helpers, floats,
system calls) with promoted homes is compiled `around` them: the homes are written to the frame
before its code and read back after it, and its code is the one proved with no promoted home
(`Structure.around_ok`, which lifts any such proof; the plain code cannot leave for a label, shown by
running its proof under two label maps). `with_storage` is proved with the homes
(`Storage.storage_ok` for any list), and a return of a non-word writes them back first. Locals that
share a home share its WebAssembly local. Since each call costs a store and a load of every home, the
compiler keeps homes in locals only for bodies with loops none of which makes a call that is not on
its way to a trap (`Bodies.is_hot`; a choice, the proof covers any list that passes the checks).
`OPTIMIZE=1` runs Rattle's MIR optimizer first; "opt, none" is the same with promotion switched off.
Median of 5 runs, Wasmtime, `heavy mid 2` (load 1.8–6.4).

| | after copies | 1a | **1b** | opt, none | **opt, 1b** |
|---|---|---|---|---|---|
| collatz | 2.619 | 2.777 | **1.753** | 2.417 | **2.464** |
| fib | 2.589 | 2.544 | **2.363** | 2.545 | **2.373** |
| sieve | 16.19 | 17.00 | **16.73** | 2.418 | **2.246** |
| sort | 10.19 | 9.900 | **9.047** | 1.978 | **2.052** |
| mandel | 3.577 | 4.016 | **3.608** | 3.631 | **3.979** |
| trees | 3.885 | 4.316 | **4.057** | 1.489 | **1.315** |

Why the hot functions fell back in 1a, from their MIR: `steps` (collatz) checks `3 * x + 1` with
`overflowing_mul` and calls the panic function on overflow, then `unreachable`; that call was the
first statement with no code. It now runs around the call, and `steps` keeps its 23 homes in
locals: collatz is a third faster. `fib` and `count_primes` (sieve) call in their hot paths, so they
keep their homes in the frame. Every `main` that prints still falls back: building `fmt::Arguments`
copies aggregates of other sizes than 1, 2, 4 or 8 bytes, which have no code with promoted homes.
After `OPTIMIZE=1` inlines the loops into `main`, that is what stops promotion paying there (collatz,
mandel). mandel's loop would also run its float operations (specials) around, so it needs a promoted
form of them first. Raw: `bench/times/promote-1b.tsv`.

### What the code looks like

`fib`'s body is 292 WebAssembly instructions in ours (`out/variants/fib.wat`, function 148) against
20 in Rust's. Every MIR local, including each `bool` that a condition or an overflow check makes,
lives in linear memory at `frame pointer − K`; each access is `local.get 0; i64.const K; i64.sub;
i32.wrap_i64; i64.load` (or a store). Each parameter arrives in a WebAssembly local, is stored to
the frame in the prologue (`keep_arguments`), then copied to its home with `memory.copy` of 8 bytes.
A comparison is computed, extended to i64, stored as a byte, loaded back, and tested with `eqz; if`.
Every call passes 8 i64s (frame pointer, result address, 6 argument slots padded with zeros).
Rust's loop keeps everything in locals and LLVM has turned one of the two recursive calls into a
loop.

In `sort`'s module, 2,956 of 3,342 `memory.copy` instructions copy 8 bytes or fewer, and 17,795 of
116,713 instructions are `i32.wrap_i64`. The module has 530 functions to Rust's 81: nothing of the
standard library is inlined. In `sieve`, a guest profile (`wasmtime run --profile=guest`,
`bench/profile.py`) puts 48% of the time in one 100-instruction function, the bounds check behind
`composite[i]`: a full prologue, then a 16-byte `memory.copy` of the caller's `Location` (only
needed if it panics), then `i < len`. Its caller, `count_primes`, has another 26%.

### Causes, by impact, with the evidence

The evidence is hand-made variants of our modules (`bench/variant.py`, `bench/variants.sh`): each
removes one cause, mechanically, from the whole module, and prints the same output as the original
(they are not exact on panic paths: a slot promoted to a local is not written back before a call
that never returns, which a compiler would do on that cold path).
Median of 3 runs in Wasmtime (seconds; `out/times-variants.tsv`, `out/times-wide.tsv`):

| | ours | 1: small copies as load/store | 1+2: and slots in locals | 1+2+3: and copies ≤ 64 B | then `wasm-opt -O3` | then also Binaryen's inlining, raised | Rust |
|---|---|---|---|---|---|---|---|
| collatz | 3.890 | 2.690 | 1.226 | 1.203 | 1.207 | 0.948 | 0.687 |
| fib | 2.543 | 2.499 | 1.543 | 1.533 | 1.482 | 1.470 | 0.516 |
| sieve | 26.03 | 21.16 | 18.59 | 10.12 | 9.976 | 9.677 | 0.433 |
| sort | 14.63 | 14.28 | 10.69 | 5.877 | 6.144 | 5.896 | 0.640 |
| mandel | 5.475 | 3.897 | 2.044 | 2.006 | **0.829** | – | 0.546 |
| trees | 6.230 | 4.649 | 3.251 | 3.010 | 2.877 | 1.900 | 0.463 |

`wasm-opt -O3` on our module as it is gains almost nothing (collatz 2.61, fib 2.50, sieve 21.9,
sort 14.8, mandel 4.78, trees 4.98): it cannot see through the frame in memory. Once the slots are
locals, it gets `mandel` to 1.5× Rust.

In Node (one run each, the best variant): collatz 6.73 → 1.66, mandel 19.06 → 0.97, sieve
119.7 → 11.9, sort 71.5 → 8.06, trees 17.7 → 3.10. V8 pays far more than Wasmtime for
`memory.copy`, which is why Node is 1.7–5× slower than Wasmtime on our modules and not on Rust's.

1. **Small fixed-size copies by `memory.copy`** (Words `command_code (copy …)`, used for every move
   of a local, every argument into its home, every result). Both engines make a bulk copy a call
   into the runtime. Replacing those of ≤ 8 bytes with a load and a store: 1.0–1.45× in Wasmtime;
   those of 9–64 bytes (`Location`s, `Option<&T>`, slices): another 1.8× on `sieve` and `sort`.
   Causes 1–3 together: 1.7–3.2× in Wasmtime, and most of the 4–10× that Node gains.
2. **Every local in linear memory** (Words `below`/`load`/`store`, homes from the bootstrap's
   `plan_for`). Promoting the frame slots whose address never escapes (a lower bound: an escaping
   address blocks the 256 bytes above it): 1.1–2.2× on top of 1 (collatz 2.2×, mandel 1.9×,
   fib 1.6×), and it is what lets any later optimiser work (mandel 2.0 → 0.83 with `wasm-opt`).
3. **Calls: no inlining and a heavy convention.** After 1–3, `sieve` is still 23× Rust, `sort` 9×,
   `trees` 6×, `fib` 3×: each `v[i]` is 2–3 calls, each with a stack check, eight i64 arguments,
   parameters stored to memory and copied to homes, and the 16-byte `Location` copied eagerly. Raising
   Binaryen's inlining limits helps `trees` (2.9 → 1.9) and `collatz` (1.2 → 0.95) but not `sieve`:
   inlined bodies still go through the frame in memory for `&self`-style locals that escape. This is
   most of what is left in `sieve`, `sort` and `trees`.
4. **Overflow checks** (Rattle's semantics, not the backend's). They cost Rust 1.7× on `collatz` and
   `fib`, 1.2× on `sort`, 6% or less on the rest. Out of reach without changing the language; with
   cause 2 fixed they are a compare and a branch, as in Rust.
5. **Booleans as bytes in memory**: `lt_u; extend_i32_u; store8 … load8_u; eqz; if` for each
   condition. Gone with cause 2 plus any peephole (Cranelift and Binaryen remove the rest).
6. **Floats as i64 words**: `f64.reinterpret_i64` / `i64.reinterpret_f64` around every operation
   and copy (Bodies `to_float`/`from_float`); each is a move between integer and float registers.
   Part of what `wasm-opt` removes on `mandel` after cause 2 (2.0 → 0.83, with the bools).
7. **i64 addresses wrapped to i32 on every access**: no measurable cost (Cranelift folds the wrap);
   only size.
8. **Size: fixed-width LEB128** for constants (model `Encoder.constant`: every `i64.const` is 11
   bytes, every `i32.const` 6). The same code re-encoded by wabt is 32–40% smaller. The rest of the
   10× size gap to Rust is the per-access address code and the uninlined, unpruned library.

### What to change, and what it does to the proof

The proof relates each statement's code to MIR through the frame invariants (`Proof/Frame.antt`
`Stands`/`Poised`) and the homes (`Proof/Homes.antt`); the words and commands come from the
bootstrap's `RattleMini` (read only), turned into WebAssembly by `Words.word_code`/`command_code`.

1. **Copies as loads and stores** — `Words.command_code (copy (suc size) to from)`: for 1, 2, 4, 8
   bytes emit `load; store` of that width; up to 64 bytes, the two addresses to temporaries and an
   unrolled sequence of 8-byte loads and stores (all loads first if MIR's `copy` may overlap).
   Proof: a lemma on the WebAssembly model that load-then-store equals `memory.copy` of that size,
   in the module that proves `copy` today (`Proof/Bulk.antt`/`Moves.antt`); no frame invariant
   changes. **Easy, days.** Cuts Node's time by most of its excess.
2. **Homes in WebAssembly locals** — give each local whose address MIR never takes, of size ≤ 8, a
   WebAssembly local (a `promoted : ℕ → Option ℕ` in `Words.Frame`, from a scan of the body next to
   `plan_for`), and make `word_code (load w (below d))` and `command_code (store w (below d) …)`
   use `local.get`/`local.set` (masked to `w`) when `d` is promoted; `keep_arguments` and
   `receive_all` then become `local.set`s. Proof: `HasValue` for a promoted home says the local
   holds the value's word instead of the bytes at `fp − d`; those bytes leave the frame's claimed
   bytes in `Homes`, which makes "what may change" simpler. The new obligation is that only
   `load`/`store` of exactly that home reach it: a lemma over `RattleMini.Operands`' output for a
   local that is never borrowed. The bootstrap has no template for it. **Hard, weeks; the biggest
   win (1.2–2.2× alone, and the prerequisite for 3–6).**
3. **Cheaper calls** — exact parameter counts for direct calls (`Bodies.function_type`, `padded`),
   keeping the 8-word type only for functions whose address is taken; no copy of parameters into
   homes once 2 is done; a `Location` passed by address and read only on the panic path. Proof:
   `Proof/Calls`, `Direct`, `Passing`, `Receiving`; indirect calls keep the uniform type.
   **Medium.** Then inlining: a MIR-to-MIR pass with its own theorem against MIR's semantics, or a
   WebAssembly-to-WebAssembly pass proved on the model, after 2. **Hard.**
4. **Conditions without bytes** — `run_statement (cond …)` on a local just set by a comparison:
   test the comparison itself. Mostly free after 2. **Easy**, in `Proof/Control`/`Tests`.
5. **Floats in f64** — with 2, give float locals `f64` WebAssembly locals and drop the reinterpret
   pairs (`Bodies.to_float`/`from_float`). Proof: the bit round trip in `model/Floats`, in
   `Proof/FloatOps`. **Easy after 2.**
6. **Minimal LEB128** in `model/src/Encoder.antt` `constant`. Size only (−32%). **Trivial** if the
   encoder is trusted; a decoding lemma if it is proved.

**Order of attack**: 1 (cheap, and most of the Node gap), then 2 (the big one), then 4 and 5 (cheap
once 2 is in), then 3, then inlining; 6 whenever.

### Reproducing

    tools/wasm.sh B bench/legacy/B.rt; tools/reference.sh B bench/legacy/B.rt < /dev/null   # each B
    (cd bench/rust && cargo build --release --target wasm32-wasip1 && cargo build --release \
      && cargo build --profile checked --target wasm32-wasip1)
    wasm-opt -O3 bench/rust/target/wasm32-wasip1/{release,checked}/B.wasm -o out/rust/B{,.checked}.wasm
    heavy mid 2 bench/run.sh 5                       # the first table
    bench/variants.sh                                # the variants, each checked against the original
    VARIANTS="copies locals locals,wide opt locals-opt wide-opt" PLACES='.*-wasmtime' bench/run.sh 3

Raw timings: `bench/times/*.tsv`. Binaryen 134 is in `ext/binaryen` (from its GitHub release).

### After change 2: Rattle's MIR optimizer first

Branch `proof/optimizer`: `OPTIMIZE=1 tools/wasm.sh` runs one pass of Rattle's MIR optimizer over
the whole program (`tools/listing` step `optimize`: `mir_optimizer::rewrite_by`, then
`apply::apply`, as Rattle's O3 build does, without its recursion, statics and pruning passes and
with no instances for pointers), and the backend compiles what it gives. `Proof/PlatformOptimized`
carries the claim across (`module_meets_claim_optimized`). All 7 `tests/wasm` programs give the same
output and ending in x86-64, the interpreter, Node, Wasmtime, workerd and Chrome; no function is a
stub. Median of 5 runs through `heavy mid 2` (load 2.5–5.2), "before" re-timed in the same session:
the modules at `72ff61a` (change 1).

| | before, Wasmtime | **optimized, Wasmtime** | gain | before, Node | **optimized, Node** | gain | optimized / Rust (Wasmtime) | bytes, before → optimized |
|---|---|---|---|---|---|---|---|---|
| collatz | 2.866 | **2.874** | – | 3.644 | **6.550** | 0.56× | 4.2× | 252,904 → 305,163 |
| fib | 3.077 | **2.605** | 1.18× | 2.780 | **2.697** | 1.03× | 5.0× | 335,555 → 304,613 |
| sieve | 17.49 | **2.369** | 7.4× | 21.97 | **6.092** | 3.6× | 5.5× | 391,629 → 480,123 |
| sort | 10.65 | **2.079** | 5.1× | 12.76 | **2.224** | 5.7× | 3.2× | 395,101 → 482,123 |
| mandel | 3.831 | **3.848** | – | 10.14 | **9.953** | – | 7.0× | 253,920 → 306,380 |
| trees | 4.287 | **1.343** | 3.2× | 6.010 | **1.700** | 3.5× | 2.9× | 372,984 → 465,424 |

Inlining and promoting the library's iterators, `Vec` indexing and `Box` take most of the cost out of
`sieve`, `sort` and `trees`. `collatz` and `mandel` were already plain loops over locals in memory;
the optimizer changes little there, and Node runs optimized `collatz` slower. Modules grow, as every
library function that the run changed is compiled (the build doesn't prune). `fib`'s "before" was
built here at `72ff61a` (bench/legacy/fib.rt). Raw: `bench/times/optimized.tsv`.

The theorem's premise about the optimizer is `AreRewritten (link … old) (link … new)`: for each run,
`AreOptimized`'s `same_rest` and `passes` (`AreDerived`). Rattle's `rewritten_build` gets those from
`Every IsRewrite runs` and `Applies`, which the optimizer and `apply` ensure as postconditions of
verified Rattle code. Nothing in this build checks them again: they rest on that code, as
`IsVerified` rests on Rattle's verifier.

### After change 3: the rest of Rattle's O3, and Node's tiers

`listing optimize` now runs the passes that Rattle's O3 build runs after the optimizer:
recursion into loops (`recur.rt`'s pass), folding loads of statics (`static_loads::fold_loads`) and
pruning (`pruning::prune_from`). `Proof/PlatformOptimized` carries the claim through each pass with
that pass's own theorem (`ArePassed`). All 7 `tests/wasm` programs still agree in x86-64, the
interpreter, Node, Wasmtime, workerd and Chrome, with no stubs.

What changed, and what didn't:

- **Size.** Modules are 18–39 bytes smaller (for example sieve 480,123 → 480,105). Pruning doesn't
  make modules smaller, because the backend's survey already compiles only what `main` reaches. The
  growth after change 2 comes from the optimizer's inlined copies, not from unreachable code.
- **Build time.** The build is quicker: the crates that the build quotes and checks (`AreIndices`)
  are now only the reachable ones. A test builds in about 40–60 s, against about 2 min before.
- **Speed.** Recursion and statics changed one function of `sieve` and little else, and the speed
  is the same as change 2. The five-run table (`bench/times/o3.tsv`) was taken under a load of
  8–20 from other jobs, so it isn't comparable. Change 2 and O3 were therefore timed alternately,
  under the same load (`bench/times/o3_ab.tsv`, Wasmtime, ms):

| | change 2 runs | change 2 median | O3 runs | O3 median |
|---|---|---|---|---|
| sieve | 3473 3504 2959 3360 3316 | 3360 | 3261 3031 3494 3150 3743 | 3261 |
| sort | 3015 3103 2895 3115 2770 | 3015 | 3069 2851 2845 2944 2765 | 2851 |
| trees | 1897 1878 1747 1816 1766 | 1816 | 1851 1778 1792 1754 1728 | 1778 |

**Why Node ran the optimized `collatz` 1.8× slower.** The optimizer inlines `steps` into `main`.
V8 first compiles WebAssembly with its baseline compiler (Liftoff), and moves a function to its
optimizing tier (TurboFan) only when the function is entered again. It can't switch a function that
is already running (no on-stack replacement for WebAssembly). Before the change, `steps` was called
4 million times and was soon optimized. After it, the hot loop sits in `main`, which runs once, so
it stays in Liftoff for the whole run. Wasmtime compiles everything with Cranelift before it starts,
so it shows no difference. `mandel`'s slow Node times have the same cause both before and after.

With `--no-liftoff` (one run each, `heavy mid 2`, s):

| | before | change 2 |
|---|---|---|
| collatz | 3.48 | **2.62** (6.55 with Liftoff) |
| fib | 2.72 | 2.87 |
| sieve | 24.4 | 3.42 |
| sort | 14.2 | 2.51 |
| mandel | 4.75 (10.1 with Liftoff) | **4.46** |
| trees | 4.85 | 1.96 |

The fix keeps the proof, because the module doesn't change. The runner would call
`v8.setFlagsFromString('--no-liftoff')` before it compiles, or Node would be run with
`--no-liftoff`. `portable/run.mjs` is shared, so it is left as it is here. Browsers choose their
own tiers. A fix in the module itself would also keep the proof: the theorem holds for any run of
the optimizer, so a budget that doesn't inline loops into `main` would do. That hasn't been tried.

### A second set: verified plain Rattle (then `bench/verified`, now `bench/NAME`)

`bench/verified` (now `bench/NAME`) held five of these programs in plain Rattle, with their helpers proved
`#[never_panics]` by the stock Rattle verifier (collatz is left out: it can't be proved). Their adds and
multiplies are proved not to overflow, so they compile to bare instructions with no checks; the
Rust-dialect set above checks each one, as Rust's debug builds do. So **the Rust-dialect set compares
with `rust-checked`, and the verified set with release Rust**. Bounds checks remain in the
Rust-dialect set; the verified set has none in its hot loops (see `bench/README.md`).
`tools/verified.sh` verifies each, compiles the MIR that its verdict verified (`rattle verdict --mir`)
with `OPTIMIZE=1` as `vfib`, `vsieve`, …, and builds the x86-64 reference; the backend's theorem covers
them unchanged, since it takes `IsVerified` of the crates as a hypothesis. All five agree in x86-64,
Node, Wasmtime, workerd and Chrome; Rattle's interpreter runs out of steps on each. Details:
`bench/README.md`.

Median of 5 runs, Wasmtime, both sets in the same run (`heavy mid 2`, load 3.9–4.5). Raw:
`bench/times/verified.tsv`.

| | Rust release | Rust checked | Rust-dialect, ours | **verified, ours** | dialect / Rust checked | verified / Rust release |
|---|---|---|---|---|---|---|
| fib | 0.507 | 0.863 | 2.433 | **1.620** | 2.8× | 3.2× |
| sieve | 0.432 | 0.460 | 1.628 | **1.831** | 3.5× | 4.2× |
| sort | 0.600 | 0.605 | 1.680 | **1.287** | 2.8× | 2.1× |
| mandel | 0.498 | 0.499 | 1.086 | **2.081** | 2.2× | 4.2× |
| trees | 0.442 | 0.452 | 1.309 | **1.309** | 2.9× | 3.0× |

`fib` and `sort` gain from bare arithmetic; `mandel` and `sieve` are slower in their verified form, for
reasons not yet found. The verified programs differ in more than their checks (`mandel` calls `escape`
over `MaybeNan<f64>`; `sieve` fills its vector with `push`), so the two sets are not a pure measure of
what the checks cost.

### 22 Dec, one session: every set together

Wasmtime 52, median of 5 runs (seconds), load 2–4, all in one session. Ours is `OPTIMIZE=1`:
Rattle's MIR passes, then our proved sinking and check passes, with promoted homes, f64 locals, the
bound for checked multiplication by a constant and 6-parameter calls. "Verified" is the plain-Rattle
set in `bench/verified/` (now `bench/NAME/`), whose overflow freedom Rattle proves, built from the MIR its verdict wrote.
fib's Rust-dialect build is named `benchfib`, because `tests/wasm/fib.rt` takes the name `fib`.

| bench | Rust release | Rust checked | ours (Rust dialect) | ours (verified) | Rattle x86-64 |
|---|---|---|---|---|---|
| collatz | 0.669 | 1.133 | 1.135 | — (doesn't verify) | 0.921 |
| fib | 0.497 | 0.852 | 2.262 (2.451 before the calls change) | 1.375 | 0.710 |
| sieve | 0.430 | 0.457 | 1.580 | 1.383 * | 0.487 |
| sort | 0.590 | 0.609 | 1.645 | 1.306 | 0.664 |
| mandel | 0.509 | 0.513 | 1.068 | 2.085 * | 0.603 |
| trees | 0.448 | 0.453 | 1.307 | 1.319 | 0.216 |

\* Later on 22 Dec the verified sieve and mandel were made the same programs as their Rust-dialect
counterparts (sieve allocates with `vec![false; limit]`; mandel has its loops in `main`), verified
again, and timed in one run with sieve and mandel (`bench/times/valign.tsv`, load ~2: sieve 1.649 →
1.383 verified, mandel 1.061 → 2.085). sieve's verified column now measures the checks. mandel's
module is byte-identical to before (the optimizer had already inlined `escape`); it is slow because a
`write` loop that `println!` inlines into `main` stops `main` from promoting any home, so its hot loop
runs from the frame, while `bench/legacy/mandel.rt`'s `main` keeps its homes in f64 locals. MaybeNan's code is
the same as `f64`'s. See `bench/README.md`. Every program here prints the same in
x86-64, Node, Wasmtime, `workerd` and Chrome; Rattle's interpreter runs out of steps on all of them.
