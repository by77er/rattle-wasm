# Verified benchmarks: plain Rattle, proved never to panic

These are five of the benchmarks in `bench/`, rewritten in plain Rattle (no `#![dialect(Rust)]`), with their
helpers marked `#[never_panics]` and proved. They print the same output as the Rust-dialect versions and
the Rust versions in `bench/rust`, and do the same work.

**Where they come from.** From the never-panics study, 22 Dec 2026 (`~/Code/never-panics-proofs`, not under
version control): a helper agent wrote and verified them there, in a separate Bazel module, with the stock
Rattle compiler at `3237c1496`. Nothing here needs a forked compiler. They are this project's own work, under
this repository's Apache-2.0 licence; nothing in them is copied from Rattle (the proofs use its libraries'
lemmas by name). That agent's long report is not kept here; its findings that matter are summed up below.

**Why they matter for Wasm.** In plain Rattle, `+`, `*`, `a[i]` and `/` are not checked at run time. An
overflow or an out-of-bounds index is a fault, and the verifier's goals rule it out. So the MIR of these
programs has no panic arms in the proved functions, and nothing has to remove them. The Rust-dialect
versions in `bench/` panic on overflow and on bad indices, so their MIR keeps a test and a call to
`failed_operator_at` at every operator.

| benchmark | proved `#[never_panics]` | hand-written proof |
|---|---|---|
| sieve | `count_primes` | none: 3 loop invariants |
| mandel | none: its loops are in `main` (`#[unconfined]`), proved free of overflow; `std::num::MaybeNan<f64>` | none: 3 loop invariants |
| fib | `fib`, with `requires { n ≤ 90 }` | about 40 lines |
| sort | `partition`, `quicksort` | about 200 lines |
| trees | `make`, `check` | about 120 lines |

Collatz is left out: `count += 1` and `3 * x + 1` without overflow need a bound on every trajectory, which is
the Collatz conjecture for arbitrary inputs, and far too much computing for the 4,000,000 that `main` uses.

Notes from the study:
- `mandel` uses `MaybeNan<f64>`, IEEE arithmetic with no precondition, as the Rust dialect's `f64` is. Plain
  `f64` operators each carry a "the result isn't NaN" obligation, which would need about 200 lines of IEEE proofs.
- `sieve` needs no `requires`: `Vec`'s invariant bounds its length, which bounds `m + p`. Its vector is
  `vec![false; limit]`, as in `bench/sieve.rt`; `Literal::repeated` ensures that it is `limit` copies of
  `false`. (The study's version pushed `limit` times; changed 22 Dec, see Results.) Allocation can only
  abort when the heap runs out, which isn't a panic.
- `mandel` has the same loops as `bench/mandel.rt`, all in `main`. (The study's version split the inner
  loop out as `escape`; changed 22 Dec.) Its arithmetic stays `MaybeNan<f64>`, for the reason above.
- `fib`'s bound (`n ≤ 90`) comes from a computed check that the first 91 Fibonacci numbers fit in a `u64`.
- `trees` declares `round: u32` where `bench/trees.rt` leaves it to inference; the behaviour is the same.
- Mutants fail as they should: for example `while m <= limit` in `sieve`, `n ≤ 94` in `fib`.

## What each set measures

- **`bench/*.rt` (the Rust-dialect set)** has overflow checks on every `+`, `-` and `*`, as Rust in debug
  builds does. Its fair comparison is `rust-checked` (Rust release with `overflow-checks = true`).
- **`bench/verified` (this set, built as `vfib`, `vsieve`, …)** has its freedom from overflow proved, so its
  arithmetic is bare, as in release Rust. Its fair comparison is `rust-wasmtime` (Rust release).
- **Bounds checks remain in both.** `v[i]` still tests the index in both sets (plain Rattle's indexing
  goes through the library's checked `index`); the proof shows that the test never fails, but the code keeps it.

## Building

`tools/verified.sh [NAME…]` (through `heavy mid 3`) builds each as `vNAME`, so the names don't clash with
`bench/` or `tests/wasm`:

1. It verifies the program with the stock Rattle checkout beside this repository: a full `bazel build` of a
   `rattle_binary` crate NAME (`main.rt` as `src/main.rt`, with `specs/` and `proofs/`; the proofs name the
   crate) in package `vNAME` of a Bazel module that it writes in `out/verified/module`.
2. It runs that build's verdict step again with `--mir`, which writes the MIR that the verdict verified
   (`out/verified/vNAME.mir`) in place of an executable.
3. It compiles that MIR: `MIR=out/verified/vNAME.mir OPTIMIZE=1 tools/wasm.sh vNAME …`. So the crates that the
   backend compiles are the ones verified. The backend's theorem (`module_meets_claim`) takes `IsVerified` of
   the crates as a hypothesis and is parametric in them, so it covers these programs with no change.
4. It builds the x86-64 reference and runs the interpreter (`tools/reference.sh vNAME`).

Then `tools/compare.sh vNAME` checks agreement and `heavy mid 2 bench/run.sh 5 vNAME` times them.

## Results (22 Dec 2026)

Every program verified (a full `bazel build`, and the verdict again with `--mir`, exit 0), and every module
compiled with no stubs.

Agreement, `tools/compare.sh`: all five print the same output and exit 0 in x86-64, Node, Wasmtime, workerd
and Chrome. **Rattle's interpreter runs out of steps on all five** (`--max-interpreted-steps`), as it does on
`fib(41)` in the Rust-dialect set, so it checks nothing here. compare.sh then notes "interpreter ran out of
steps" and "x86-64 and the interpreter print differently", but its last line still lists "the interpreter"
among those that agree: that line is wrong for these programs.

Wall time, median of 5 runs (seconds), `heavy mid 2 bench/run.sh 5` with both sets in the same run, both
built with `OPTIMIZE=1` at the same commit. Load average 4.5 before, 3.9 after (20 threads). Raw:
`bench/times/verified.tsv`.

| | Rust release, Wasmtime | Rust checked, Wasmtime | **Rust-dialect, ours** | **verified, ours** | dialect / Rust checked | verified / Rust release | Rattle native: dialect, verified |
|---|---|---|---|---|---|---|---|
| fib | 0.507 | 0.863 | 2.433 | **1.620** | 2.8× | 3.2× | 0.706, 0.744 |
| sieve | 0.432 | 0.460 | 1.628 | **1.831** | 3.5× | 4.2× | 0.492, 0.539 |
| sort | 0.600 | 0.605 | 1.680 | **1.287** | 2.8× | 2.1× | 0.677, 0.632 |
| mandel | 0.498 | 0.499 | 1.086 | **2.081** | 2.2× | 4.2× | 0.620, 0.609 |
| trees | 0.442 | 0.452 | 1.309 | **1.309** | 2.9× | 3.0× | 0.215, 0.225 |

In Node, ours: fib 2.806 → 1.854, sieve 4.373 → 3.711, sort 2.011 → 1.620, mandel 1.726 → 3.810, trees
1.641 → 1.649 (Rust-dialect → verified).

`fib` and `sort` gain from bare arithmetic (1.50× and 1.31×). `trees` doesn't change. In that run `sieve`
was 12% slower and `mandel` nearly 2× slower in the verified form, because the programs then differed in
more than their checks.

### sieve and mandel made the same programs (22 Dec, later)

`sieve` now allocates with `vec![false; limit]` and `mandel` has `bench/mandel.rt`'s loops in `main` (see
the notes above). Both verify with the stock compiler (a full `bazel build`, then the verdict with `--mir`),
print the same as before (15700878 and 232720983), and agree in x86-64, Node, Wasmtime, workerd and Chrome.
Median of 5 runs, `heavy mid 2 bench/run.sh 5 sieve vsieve mandel vmandel`, all four in one run, built at
the same commit with `OPTIMIZE=1` (load 2.0 before, 2.2 after). Raw: `bench/times/valign.tsv`.

| | Rust release | Rust checked | **Rust-dialect, ours** | **verified, ours** | Node: dialect → verified | Rattle native: dialect, verified |
|---|---|---|---|---|---|---|
| sieve | 0.436 | 0.469 | 1.649 | **1.383** | 4.221 → 2.274 | 0.516, 0.447 |
| mandel | 0.491 | 0.493 | 1.061 | **2.085** | 1.715 → 3.789 | 0.595, 0.607 |

`sieve` is now 1.19× faster verified, as the bare arithmetic leads one to expect. `mandel`'s module did not
change at all: `OPTIMIZE=1` had already inlined `escape` into `main`, and the new MIR optimizes to a
byte-identical `vmandel.wasm`. Its slowness is not MaybeNan's arithmetic either (the backend treats
`maybe_nan binary64` as `f64`, with the same code). It is that `main` gets **no promoted homes**: the
compiler keeps homes in WebAssembly locals only when no innermost loop of the function has a statement
that isn't direct, and plain Rattle's `println!` inlines into `main` a write-all loop whose `write` system
call is such a statement. So that one loop, run once, leaves the hot loop's `x`, `y`, `i` in the frame.
`bench/mandel.rt`'s `main` has no such loop and keeps its homes in locals. Letting a system call not count
against promotion (a choice of the compiler, which the proof doesn't constrain) gives `main` 36 promoted
homes with code; that change belongs to the promotion work and is not made here. Until then, the verified
mandel measures that, not its checks.
