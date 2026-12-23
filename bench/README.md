# Benchmarks: plain Rattle, proved never to panic, against Rust

Six compute-bound programs, each in `bench/NAME/` (`main.rt`, with `specs/` and `proofs/` where it needs
them), written in plain Rattle (no `#![dialect(Rust)]`), with their helpers marked `#[never_panics]` and
proved by the stock Rattle verifier. Each has a Rust twin in `bench/rust/src/bin/NAME.rs` that prints the
same and does the same work. Results are in `bench/RESULTS.md`.

The Rust-dialect versions that used to be the main set are in `bench/legacy/` (see its README).

| benchmark | what it exercises | proved `#[never_panics]` | hand-written proof |
|---|---|---|---|
| collatz | integer loops: Collatz steps of every n < 4,000,000 | `steps`, with `requires { 1 ≤ start × start < 4000000 }` | about 180 lines, and a computed table |
| fib | calls: naive recursive `fib(41)` | `fib`, with `requires { n ≤ 90 }` | about 40 lines |
| sieve | `Vec<bool>` indexing: a sieve to 1,000,000, 200 times | `count_primes` | none: 3 loop invariants |
| sort | `Vec<u64>` indexing and calls: quicksort of 1,000,000 numbers, 8 times | `partition`, `quicksort` | about 200 lines |
| mandel | `f64` arithmetic: escape counts on an 1800×1800 grid | none: its loops are in `main` (`#[unconfined]`), proved free of overflow; `std::num::MaybeNan<f64>` | none: 3 loop invariants |
| trees | allocation: build and walk a depth-16 tree of `Box`es, 200 times | `make`, `check` | about 120 lines |

**Where they come from.** Five of them (all but collatz) come from the never-panics study, 22 Dec 2026
(`~/Code/never-panics-proofs`, not under version control): a helper agent wrote and verified them there with
the stock Rattle compiler at `3237c1496`, and they were later aligned with the Rust-dialect programs (below).
collatz was written here. Nothing here needs a forked compiler. They are this project's own work, under this
repository's Apache-2.0 licence; nothing in them is copied from Rattle (the proofs use its libraries' lemmas
by name).

## What is measured, and what is proved

- **Proved, by Rattle's verifier:** that each program's `#[never_panics]` functions don't panic, and that
  `main`'s own arithmetic doesn't overflow. In plain Rattle, `+`, `*`, `a[i]` and `/` are not checked at run
  time: an overflow or an out-of-bounds index is a fault, and the verifier's goals rule it out. So the MIR
  of these programs has no overflow tests and no panic arms, and nothing has to remove them.
- **Proved, by this backend's theorem:** that the module keeps the claim Rattle verified.
  `tools/verified.sh` compiles the MIR that the verdict verified (`rattle verdict --mir`), and the theorem
  (`module_meets_claim`) takes `IsVerified` of the crates as a hypothesis and is parametric in them.
- **Not proved:** that the output is right. The programs print the same as the Rust versions, which is
  checked by running them (`tools/compare.sh`), not proved. Allocation can abort when the heap runs out,
  which isn't a panic.
- **Measured:** wall time of the whole process, against **Rust release** (`opt-level=3`, LTO, then
  `wasm-opt -O3`), whose arithmetic is unchecked like these programs'. `rust-checked` (Rust release with
  `overflow-checks = true`) is shown for context: it is what the Rust-dialect set paid for.
- **No bounds checks in the hot loops.** `v[i]` goes through the library's `checked_index`, but in plain
  Rattle its `len - i - 1` is a pair of strict subtractions: verifier goals, not run-time tests. The
  optimizer (`listing optimize`) drops them as dead, so the loops keep no length load and no compare:
  vsieve's `composite[m] = true` is a load of the buffer, an add and an `i64.store8`. Rust release
  keeps its checks unless LLVM can remove them.

## How collatz is proved

`3 * x + 1` and `count += 1` overflow for some starting values in general, and a bound on every trajectory
would be the Collatz conjecture. So `steps` takes a bounded input, the range that `main` uses:

```rattle
#[never_panics]
fn steps(start: u64) -> u64
    requires { 1 ≤ start × start < 4000000 }
    ensures { result ≤ 2400000000 }
```

- `specs.Reach f x` says that within `f` steps, x's trajectory reaches 1, and every value before 1 is at most
  `top` = 6148914691236517204 = ⌊(2^64 − 2) / 3⌋, so its `3x + 1` fits in a u64. The loop's invariant is
  `Reach (2400000000 - count) x × count ≤ 2400000000` (`proofs/Invariants.antt`), which gives each step's
  overflow goals and the `ensures`.
- `proofs/Table.antt` computes, by `refl`, in 40 blocks of 100,000 (one declaration each, under AnTT's step
  limit), that every n from 2 to 3,999,999 falls below itself within 600 steps, through values at most `top`
  (`specs.good`).
- `proofs/Collatz.antt` turns that into `Reach (600 n) n` for every n from 1 to 3,999,999, by induction on n:
  the number that n falls to is covered already. 600 · 4,000,000 = 2.4·10⁹.
- `main`'s invariant is `total ≤ n · 2400000000`, so `total` fits too. Widening the `requires` to
  `start < 4000001` is refused. The computed table makes the verdict a little slower, not much.

## Notes

- `mandel` uses `MaybeNan<f64>`, IEEE arithmetic with no precondition, as Rust's `f64` is. Plain `f64`
  operators each carry a "the result isn't NaN" obligation, which would need about 200 lines of IEEE proofs.
  Its loops are those of `bench/legacy/mandel.rt`, all in `main`.
- `mandel` was for a while slower than its Rust-dialect version: its `main` got no promoted homes, because
  the write-all loop that `println!` inlines into `main` has a `write` system call, which made that loop
  count as costly, so the hot loop's `x`, `y`, `i` lived in the frame. The backend's cost rule now lets a
  system call not make a loop costly (commit `126d42d`), and `main` keeps its homes in locals.
- `sieve` needs no `requires`: `Vec`'s invariant bounds its length, which bounds `m + p`. Its vector is
  `vec![false; limit]`; `Literal::repeated` ensures that it is `limit` copies of `false`.
- `fib`'s bound (`n ≤ 90`) comes from a computed check that the first 91 Fibonacci numbers fit in a `u64`.
- `trees` declares `round: u32` where the legacy version leaves it to inference; the behaviour is the same.
- Mutants fail as they should: for example `while m <= limit` in `sieve`, `n ≤ 94` in `fib`,
  `start < 4000001` in `collatz`.

## Building and timing

Module names keep a `v` prefix (`vcollatz`, `vfib`, …), so they don't clash with `tests/wasm` (which has a
`fib`) or with the legacy builds.

1. `heavy mid 3 tools/verified.sh [NAME…]` (default: all six). For each, it verifies `bench/NAME` with the
   stock Rattle checkout beside this repository: a full `bazel build` of a `rattle_binary` crate NAME
   (`main.rt` as `src/main.rt`, with `specs/` and `proofs/`) in package `vNAME` of a Bazel module that it
   writes in `out/verified/module`. It runs that build's verdict step again with `--mir`, which writes the
   MIR the verdict verified (`out/verified/vNAME.mir`), and compiles it:
   `MIR=out/verified/vNAME.mir OPTIMIZE=1 tools/wasm.sh vNAME …`. Then it builds the x86-64 reference and
   runs the interpreter (`tools/reference.sh vNAME`).
2. `tools/compare.sh vNAME` checks that x86-64, Node, Wasmtime, workerd and Chrome agree. Rattle's
   interpreter runs out of steps (`--max-interpreted-steps`) on all six, so it checks nothing here;
   compare.sh notes that and leaves it out of the list of those that agree.
3. The Rust builds: `(cd bench/rust && cargo build --release --target wasm32-wasip1 && cargo build --release
   && cargo build --profile checked --target wasm32-wasip1)`, then
   `wasm-opt -O3 bench/rust/target/wasm32-wasip1/{release,checked}/NAME.wasm -o out/rust/NAME{,.checked}.wasm`.
4. `heavy mid 2 bench/run.sh 5` times all six, each against its Rust program (vNAME's is NAME), and prints
   a TSV line per place: Rust native and Rattle native, Rust release and Rust checked in Wasmtime, Rust in
   Node, and ours in Wasmtime and Node.
