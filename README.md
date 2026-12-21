# rattle-wasm

Experiments for a verified WebAssembly backend for Rattle: a model of WebAssembly in AnTT, a tiny compiler from Rattle's MIR that is proved against it, and a backend for whole Rattle programs whose proof is under way. The findings are in the research report.

- `model/`: syntax, step relation, interpreter, validity check, encoder. `Sound` proves that the interpreter follows the steps.
- `compiler/`: `Compile` is the compiler, `Correct.body_follows` the theorem, `Example` a program.
- `processor/`: WebAssembly as an instance of Rattle's `Processor`. It only shows that the types fit.
- `test/`: `differential.sh JOBS MODULES` compares random programs with Node, `mutants.sh [NAMES]` plants errors in the model, `official.sh JOBS` runs the official test suite, and `example.mjs` runs the compiled example.
- `backend/`: the backend for whole programs. `Words` and `Bodies` follow Rattle's bootstrap backend (Apache-2.0, Anthropic PBC) and use its frames and statements, `Program` lays out the module, and `Proof/` is its proof: the words are done, the commands partly. It uses the bootstrap backend and its proof from the checkout, unchanged.
- `tools/wasm.sh NAME PROGRAM.rt` compiles a Rattle program to `out/wasm/NAME/NAME.wasm`, `tools/compare.sh NAME` runs it in each runtime and compares it with Rattle's x86-64 executable and interpreter (`tools/reference.sh` makes those), and `tools/plant-words.sh` plants errors in the word code to see that the proof refuses them. Run the first and last through `heavy mid 4`.
- `portable/`: the hosts that run a compiled program, `host.mjs` for JavaScript and `host.wat` for WASI; `runtimes.sh` runs one in Node, Wasmtime, `workerd` or Chrome for Testing. Also the first stage's compiled example and a feature probe.
- `check.sh LIBRARY [FILE] [FLAGS]` checks a library, and `check-cold.sh` checks all of them without the cache.

It needs Node, and a Rattle checkout with a built `antt` at `~/Code/ext/rattle/rattle`, which it only reads.

The model follows the structure of the [WebAssembly specification](https://github.com/WebAssembly/spec) (W3C) in our own words; no text or code is copied from it. Part of `processor/` follows a file of Rattle's (Apache-2.0), as it says.

`official.sh` expects these in `ext/`, which isn't in the repository. All were downloaded from their GitHub projects, unchanged:

| What | Version | Licence |
|---|---|---|
| [WebAssembly/testsuite](https://github.com/WebAssembly/testsuite) | commit `8e2554a5` | Apache-2.0 |
| [WebAssembly/wabt](https://github.com/WebAssembly/wabt) | 1.0.42 | Apache-2.0 |
| [bytecodealliance/wasmtime](https://github.com/bytecodealliance/wasmtime) | 52.0.0 | Apache-2.0 |
| [wasmerio/wasmer](https://github.com/wasmerio/wasmer) | 7.6.0 | MIT |

`portable/runtimes.sh` also uses, from outside the repository: `workerd` from npm's `@cloudflare/workerd-linux-64` (Apache-2.0), and the Chrome for Testing headless shell that Playwright downloads (Chromium, BSD-3-Clause), never a user's own browser.

`tools/listing/` is a copy of Rattle's `compiler/cli/listing` (Apache-2.0, Anthropic PBC) with one added step, `ids`. `tools/listing/build.sh` links it, unproved, against the crates of the checkout's last bootstrap stage. `tools/mir.sh` and `tools/terms.sh` then give a program's whole MIR as AnTT terms, for the backend.
