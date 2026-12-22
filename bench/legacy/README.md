# Retired: the Rust-dialect benchmarks

These six programs (`collatz`, `fib`, `sieve`, `sort`, `mandel`, `trees`) were this project's first
benchmark set. Each starts with `#![dialect(Rust)]`, so Rattle compiles it with Rust's run-time checks: a
test and a call to `failed_operator_at` at every `+`, `-` and `*` that could overflow, as Rust's debug
builds have. Nothing about them is proved beyond what Rattle proves of any Rust-dialect crate.

They are retired from the headline. The main set is now the plain Rattle programs in `bench/NAME/`, whose
freedom from overflow Rattle's verifier proves, so their arithmetic compiles to bare instructions, as in
release Rust (see `bench/README.md`). These stay for comparison and history: the numbers measured on them
are in `bench/RESULTS.md`, under "Legacy".

Their fair comparison is Rust release with `overflow-checks = true` (`rust-checked`). To build and time
one, for example `sort` (fib's build is named `benchfib`, because `tests/wasm/fib.rt` takes `fib`):

    OPTIMIZE=1 tools/wasm.sh sort bench/legacy/sort.rt; tools/reference.sh sort bench/legacy/sort.rt < /dev/null
    tools/compare.sh sort; heavy mid 2 bench/run.sh 5 sort
