# rattle-wasm

A WebAssembly backend for [Rattle](https://github.com/anthropics/rattle), with a proof. It compiles a
whole Rattle program, from Rattle's MIR, to one `.wasm` file that runs in Node, Wasmtime, `workerd`
(the Cloudflare Workers runtime) and Chrome. Its theorem says that the module keeps the claim that
Rattle verified of the program, given a host that keeps a stated contract.

This is a personal research project. It builds on Rattle, an open-source project, and is unofficial:
it is not affiliated with or endorsed by Anthropic or the Rattle project. Rattle itself is a research
preview. Much of this was written with an AI assistant, and it has had no outside review. Don't rely on
it for anything that matters.

**Documentation:** [`Wasm`](https://by77er.github.io/rattle-doc/rattle_wasm/0.1.0/Wasm/) · [`WasmCompiler`](https://by77er.github.io/rattle-doc/rattle_wasm/0.1.0/WasmCompiler/) · [`WasmProcessor`](https://by77er.github.io/rattle-doc/rattle_wasm/0.1.0/WasmProcessor/) · [`WasmBackend`](https://by77er.github.io/rattle-doc/rattle_wasm/0.1.0/WasmBackend/), made by [rattle-doc](https://github.com/by77er/rattle-doc): its AnTT specs, read from the sources.

## What is here

| Folder | What it holds |
|---|---|
| `model/` | WebAssembly in AnTT: syntax, a step relation, an interpreter proved to follow it, a validity check and an encoder. It covers WebAssembly 1.0 with sign extension, saturating conversion, bulk memory, multiple results and mutable exported globals. |
| `compiler/` | The first experiment: a small compiler from MIR without calls, with its theorem (`Correct.body_follows`). |
| `backend/` | The backend for whole programs. `Words` and `Bodies` follow Rattle's bootstrap backend, `Program` lays out the module, and `Proof/` is its proof. |
| `processor/` | WebAssembly as an instance of Rattle's `Processor` interface. Only the types are checked. |
| `portable/` | The hosts that run a compiled program: `host.mjs` for JavaScript and `host.wat` for Wasmtime's WASI. `runtimes.sh` runs a module in one runtime. |
| `tools/` | The build (`wasm.sh`), the reference build (`reference.sh`), the comparison (`compare.sh`), and `plant.py`, which plants errors to check that the proof refuses them. `tools/listing/` is a copy of Rattle's `listing` tool with two added steps. |
| `test/`, `tests/wasm/` | Tests of the model against V8 and the official test suite, and the programs that the comparison runs. |
| `bench/` | Six benchmarks in plain Rattle, proved never to panic (`bench/NAME/`), against Rust (`bench/rust/`), with results in `bench/RESULTS.md`. The retired Rust-dialect versions are in `bench/legacy/`. |

## Building and checking

You need Linux on x86-64, Node 24, Python 3, and Rattle at commit `3237c1496`, built as its README says,
in `../ext/rattle/rattle` beside this repository (or set `RATTLE` to its path, and `ANTT` to an `antt`
executable). This repository only reads the checkout. These go in `ext/`, which git ignores:

- `ext/wabt/wabt-1.0.42`, `ext/wasmtime/wasmtime-v52.0.0-x86_64-linux` and, for the official tests,
  `ext/testsuite` ([WebAssembly/testsuite](https://github.com/WebAssembly/testsuite) at `8e2554a5`).
- `ext/lib/CRATE` and `ext/mir`: Rattle's standard library crates as its build writes them, and their
  MIR, for `tools/reference.sh`. These are made by hand from the checkout for now.
- `ext/tools/listing`, which `tools/listing/build.sh` builds.

`portable/runtimes.sh` also uses `workerd` (set `WORKERD` to it) and the Chrome for Testing headless
shell that Playwright downloads, never a user's own browser.

| Command | What it does |
|---|---|
| `./check.sh LIBRARY [FILE]` | Checks `model`, `compiler`, `processor` or `backend` with AnTT. `LIMIT` is the time limit in seconds (100 by default; the backend needs more when the cache is cold). |
| `./check-cold.sh` | Checks `model`, `compiler` and `processor` without the cache. |
| `tools/reference.sh NAME FILE < INPUT` | Builds a one-file program with Rattle's own x86-64 backend, and runs it and Rattle's MIR interpreter on `INPUT`. |
| `tools/wasm.sh NAME FILE` | Compiles the program to `out/wasm/NAME/NAME.wasm`. A build takes about half a minute and 1 GB (`JOBS` and `JOB_MEMORY` set the threads and the limit). It also checks the build's `AreIndices` by computing. |
| `OPTIMIZE=1 tools/wasm.sh …` | Runs Rattle's MIR optimizer over the whole program first. |
| `tools/compare.sh NAME` | Runs the module in Node, Wasmtime, `workerd` and Chrome (`RUNTIMES` picks), and checks that the output and the ending are those of the x86-64 executable. |
| `tools/plant.py [NAME…]` | Plants errors in the backend, one at a time, and checks that the proof refuses each: some six minutes for all of them. `JOBS` (4) go at a time, with 1.5 GB each. |
| `test/differential.sh JOBS MODULES`, `test/mutants.sh`, `test/official.sh JOBS` | Compare the model with V8 on random programs, plant errors in the model, and run the official test suite in the model. |

## What is proved

For a program that Rattle's verifier accepts for x86-64, with Linux's system calls and loader, the
module that the backend builds keeps the program's claim (`backend/src/Proof/PlatformClaim.antt`):

```
pub module_meets_claim {κ μ} :
    {limits : CompilationConfig} {crates : List CrateCode} {it : Indices} {main : FunctionId}
    {claim : Inputs → Claim {κ, μ}}
    → IsVerified x86_64 limits linux_calls linux_loader crates main claim
    → (layout : Layout) (m : Module) (is_module : module_of (source_of limits it main) layout ≡ some m)
    → AreIndices limits crates it main layout.statics
    → (h : Host) → HostContract h (S.setting (source_of limits it main) layout m is_module h refl)
    → (fuel : ℕ)
    → WasmKeeps (source_of limits it main) layout m is_module h refl (claim no_inputs)
        (S.runs (source_of limits it main) layout m is_module h refl fuel)
```

In words: for any amount of fuel, a run of the module's entry in the model either runs out of fuel,
having done only what MIR may, or ends with a status and a list of requests and replies that keep the
claim. It hasn't crashed, it panics only where the claim allows, `always` and `ensures` hold, and it asks
only for what `main`'s limit allows. The requests and replies are those that the host saw.

For optimized builds (`OPTIMIZE=1`), `backend/src/Proof/PlatformOptimized.antt` carries the claim
verified of the crates as written over to the module built from the optimized crates. The build then
sinks panics' values into the branches that read them (`WasmBackend.Sinking`) and drops the tests that
earlier tests decide (`WasmBackend.Checks`), computing both itself, and both are proved passes:

```
pub module_meets_claim_checked {κ μ} :
    {limits : CompilationConfig} {old new : List CrateCode} {it : Indices} {main : FunctionId}
    {claim : Inputs → Claim {κ, μ}}
    → IsVerified x86_64 limits linux_calls linux_loader old main claim
    → ArePassed main (link x86_64 limits linux_calls old) (link x86_64 limits linux_calls new)
    → (layout : Layout) (m : Module)
      (is_module : module_of (Ix.source_of limits (checked_indices (sunk_indices it)) main) layout ≡ some m)
    → AreIndices limits new it main layout.statics
    → (h : Host)
    → HostContract h
        (S.setting (Ix.source_of limits (checked_indices (sunk_indices it)) main) layout m is_module h
          refl)
    → (fuel : ℕ)
    → WasmKeepsSoFar (Ix.source_of limits (checked_indices (sunk_indices it)) main) layout m is_module
        h refl (claim no_inputs)
        (S.runs (Ix.source_of limits (checked_indices (sunk_indices it)) main) layout m is_module h refl
          fuel)
```

A run that ends keeps the claim as above. Of a run that runs out of fuel, what MIR's run had done so
far keeps `always` and the limit, under a double negation if MIR's run hadn't halted.

The proof has no holes and no axioms. As in Rattle, a run may stop with a stack overflow at any call,
which every claim allows, so you still need to run a program to know that it makes progress.

## What is trusted

- **The host's contract** (`HostContract` in `backend/src/Proof/Host.antt`), clause by clause:
  - `maps`: a mapping gives fresh, zeroed pages past all earlier memory and below 2^32, or gives 0 and
    changes nothing.
  - `unmaps`: unmapping gives 0 and changes nothing.
  - `remaps`: a remapping moves the bytes to fresh pages whose tail is zero, or gives 0 and changes
    nothing.
  - `stops`: the overflow and panic calls are never answered, so the program ends.
  - `exit_ends`: the entry's request to exit, once `main` has returned, gets no reply.
  - `calls_system`: a system call, by its Linux number and six words, is answered as the program's row
    for it allows, with a result that fits a signed word and replies that fit their buffers.

  A host that refuses everything provably meets it (`refusing_meets`). The hosts in `portable/` are
  written to meet it, but nothing proves that they do.
- **`AreIndices`**: the build's indices are the crates', with the statics that Linux's loader adds.
  Every build checks this by computing (`Checked.are_indices`), so in practice it isn't trusted.
- **No arguments and no environment**: the host gives none, so the claim is the one for `no_inputs`.
- **The crates**: `IsVerified` is a premise. The build doesn't run Rattle's verifier, and the quoting of
  the program's MIR into AnTT (the copy of `listing`, and Rattle's `quote.awk`) is trusted.
- **The optimizer's postconditions**, for `OPTIMIZE=1` only: `ArePassed` (Rattle's rewrite, recursion,
  statics and pruning passes, run by `listing optimize`) rests on `IsRewrite` and `Applies`, which
  Rattle's verified optimizer and `apply` ensure, and on the unverified glue in
  `tools/listing/optimize.rt` that calls them. They aren't checked again here, as Rattle's own `-O3`
  build trusts them. Our own two passes after them, sinking panic locations (`Sinking`) and dropping
  checks that earlier checks decide (`Checks`), are computed in AnTT during the build and proved, so
  they add nothing to this list. Nor does the optimizer over the finished WebAssembly (`Tidy`): its
  theorem holds for every function, whoever made it.
- **The encoding**: the theorem is about the module as a syntax tree. Its numbers are written as
  shortest LEB128, with a proved decoder (`Wasm.Leb`), and a function's locals in groups of one type,
  proved to say the same locals (`Wasm.Encoder`, `same_locals`). The rest of the encoding, and
  `tools/bytes.py`, which writes the bytes to a file, are trusted.
- **AnTT's checker**, and what Rattle trusts for its x86-64 claim on the way to MIR, such as its front
  end (see Rattle's threat model).
- **The engine**: the guarantee ends at the module. Node, Wasmtime, `workerd` and browsers are trusted to
  run WebAssembly as its specification says, and the model in `model/` to say what the specification
  says. The model passes 27,920 assertions of the official test suite (from 94 of its 259 files; the rest
  use features that it leaves out), and agrees with V8 on random programs.

## What is not claimed

- **Termination.** Rattle's x86-64 theorem is about fair runs: a verified program terminates if `main`
  is total, no thread is starved and Linux answers the runtime's calls. Here, a run that runs out of fuel
  has only done what MIR may so far. That a program whose MIR ends also ends here, given enough fuel, is
  a known gap, and isn't proved.
- **That every program runs.** Some operations have no code yet: converting between integers and floats,
  or between `f32` and `f64`; `%` on floats; and `sqrt`, `floor`, `ceil`, `trunc`, `round` and `mul_add`,
  with the library functions that use them, such as `powf`, `exp`, `sin` and parsing a float. A function
  that needs one becomes a stub, and a program that calls it stops with `overflowed`: every claim allows
  a stop, so the theorem holds, but the program is of no use. The build warns, and names the functions.
- **Pruned builds.** `PRUNE=1` keeps only the items that `main` reaches, for a smaller module. The
  theorem is then about the pruned crates, which nothing verifies. It is off by default.
- **Threads.** The module runs one thread: a spawn is refused, a wait may end at once and a wake finds
  no one, as MIR allows. Programs that need a second thread won't work.
- Time, memory use and side channels, as in Rattle.

## Testing

Eight programs in `tests/wasm` (fib, shapes, dispatch, failing, collections, numbers, widening and
clocks) are written in plain Rattle, each a crate `tests/wasm/NAME` with its `main.rt` and `proofs/`,
and verified by the stock compiler. `tools/verified-tests.sh` verifies them, takes the MIR that each
verdict verified, and compiles that, plain and with `OPTIMIZE=1`. Each gives the same output and the
same ending in Rattle's x86-64 executable and in Node, Wasmtime, `workerd` and Chrome, an abort and
128-bit arithmetic included. All but `clocks` also match Rattle's interpreter, which has no
`clock_getres`. `clocks` calls two system calls whose names share their first eight bytes, which once
were all that the host saw of a name. A program that can't be written in plain Rattle would keep its
Rust-dialect form in `tests/wasm/legacy`; none needs to.

Errors planted in the backend are refused by the proof. `tools/plant.py` plants 166, one at a time: in
the code for words, homes in locals, copies, statements, floats, atomics, system calls, selects, calls
and their results, starting a function and storage, in the helper functions, the two passes over MIR and
the module's layout, and in each clause of the host's contract. The changed module still checks by
itself, and the full check refuses every one. At first two got through: the contract named the numbers of
system calls as the code does, so a wrong one changed what was asked of the host as well.
`Proof/Host.antt` now writes them out (`numbers_are`, `calls_are_numbered`). Of 24 errors planted in the
model, random programs catch 20 and the official test suite the other four.

## Speed

From `bench/RESULTS.md`: six compute-bound programs in plain Rattle, whose helpers Rattle's verifier
proves never to panic and whose arithmetic it proves free of overflow, so it compiles to bare instructions.
Each is built from the MIR that the verdict verified, with `OPTIMIZE=1`, and timed against the same program
in Rust release (`opt-level=3`, LTO, Binaryen's `wasm-opt -O3`). Wall time of the whole process at
v0.1.8, the best of 9 runs that took turns, in seconds:

| | Rust release, Wasmtime | **ours, Wasmtime** | ours / Rust | Rust release, Node | **ours, Node** | ours / Rust |
|---|---|---|---|---|---|---|
| collatz | 0.656 | **0.604** | 0.92× | 1.197 | **0.521** | 0.44× |
| fib | 0.485 | **0.489** | 1.01× | 0.293 | **0.355** | 1.21× |
| sieve | 0.418 | **0.505** | 1.21× | 0.923 | **0.465** | 0.50× |
| sort | 0.580 | **0.676** | 1.17× | 0.598 | **0.731** | 1.22× |
| mandel | 0.489 | **0.494** | 1.01× | 0.669 | **0.850** | 1.27× |
| trees | 0.439 | **0.350** | 0.80× | 0.431 | **0.350** | 0.81× |

- Ours takes 0.8 to 1.2 times as long as Rust release in Wasmtime, and 0.4 to 1.3 times in Node. The PC
  was in use, so differences of a few percent are noise.
- What is proved is that they don't panic or overflow, and that the module keeps the claim that Rattle
  verified; that the output is right is checked by running them in x86-64, Node, Wasmtime, workerd and
  Chrome, not proved.
- `bench/RESULTS.md` says where the rest of the gap is, and has the earlier versions' numbers.

## Versioning

Releases follow [semantic versioning](https://semver.org), with a tag `vX.Y.Z` for each. While the
version is 0.x, a minor release (0.1 → 0.2) may break what uses it, and a patch release (0.1.0 → 0.1.1)
only fixes. The public API is: how `tools/wasm.sh` is run, the imports that a host must give
(`portable/host.mjs`, `portable/host.wat`) with the host contract (`HostContract`), and the statement of
the theorem (`module_meets_claim`, and `module_meets_claim_checked` for `OPTIMIZE=1`). Everything else,
the proof's lemmas included, may change in any release.

## Licence

Apache-2.0, as Rattle; see `LICENSE`. `NOTICE` lists each part copied or adapted from Rattle and
elsewhere, with its source and licence. The tools that the tests download, such as wabt, Wasmtime and the
official test suite, are not in this repository.
