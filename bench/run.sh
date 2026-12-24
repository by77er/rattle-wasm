#!/bin/bash
# bench/run.sh [RUNS] [BENCHES…]: times each benchmark's builds, the median wall time of RUNS runs
# (default 5, taking turns) in each place, and prints a TSV line for each: bench, place, median s, all times, output.
# The default benchmarks are the plain, verified set, vcollatz … vtrees (tools/verified.sh), each
# against Rust release and, for context, Rust with overflow checks: vNAME's Rust is NAME's. Run it
# through `heavy mid 2`. Needs out/wasm/B/B.wasm (tools/wasm.sh), out/reference/B/B
# (tools/reference.sh), bench/rust/target/release and out/rust/NAME{,.checked}.wasm.
set -uo pipefail
here=$(cd "$(dirname "$(realpath "$0")")/.." && pwd)
runs=${1:-5}; shift || :
W=$here/ext/wasmtime/wasmtime-v52.0.0-x86_64-linux/wasmtime
N=$(node -p process.execPath)  # the program itself: a version manager's launcher on the path takes 100 ms more to start
names=() places=() commands=()
time_it() {  # time_it NAME PLACE COMMAND…: notes a command to time; only places that match the regex PLACES (default all)
  [[ $2 =~ ^(${PLACES:-.*})$ ]] || return 0
  names+=("$1") places+=("$2"); shift 2; commands+=("$(printf '%q ' "$@")")
}
flush() {  # runs a benchmark's commands in turn, RUNS times round, so that a burst of load falls on all of them alike
  local i r s e all=() outs=() med
  for ((r = 0; r < runs; r++)); do for i in "${!commands[@]}"; do
    s=$(date +%s%N); outs[i]=$(eval "${commands[i]}" < /dev/null 2>/dev/null | tr '\n' ' '); e=$(date +%s%N)
    all[i]="${all[i]:-}${all[i]:+ }$(( (e - s) / 1000000 ))"
  done; done
  for i in "${!commands[@]}"; do
    med=$(tr ' ' '\n' <<< "${all[i]}" | sort -n | sed -n "$(( (runs + 1) / 2 ))p")
    printf '%s\t%s\t%s\t%s\t%s\n' "${names[i]}" "${places[i]}" "$(awk "BEGIN{printf \"%.3f\", $med/1000}")" "${all[i]}" "${outs[i]}"
  done
  names=() places=() commands=()
}
entry() { "$here/ext/wabt/wabt-1.0.42/bin/wasm-objdump" -x -j Export "$1" | grep -oE '"f[0-9]+"' | tr -d '"f' | sort -n | tail -1; }
echo "# load before: $(cut -d' ' -f1-3 /proc/loadavg)"
for b in ${@:-vcollatz vfib vsieve vsort vmandel vtrees}; do
  r=$b  # the Rust program: vNAME's is NAME, and legacy builds (benchfib, …) name theirs with a prefix
  for p in v bench; do [ -e "$here/bench/rust/src/bin/$r.rs" ] || r=${b#$p}; done
  ours=$here/out/wasm/$b/$b.wasm rust=$here/out/rust/$r.wasm
  [ -x "$here/bench/rust/target/release/$r" ] && time_it "$b" rust-native "$here/bench/rust/target/release/$r"
  [ -x "$here/out/reference/$b/$b" ] && time_it "$b" rattle-native "$here/out/reference/$b/$b"
  [ -s "$rust" ] && time_it "$b" rust-wasmtime "$W" run "$rust"
  [ -s "$here/out/rust/$r.checked.wasm" ] && time_it "$b" rust-checked-wasmtime "$W" run "$here/out/rust/$r.checked.wasm"
  [ -s "$rust" ] && time_it "$b" rust-node "$N" "$here/bench/wasi.mjs" "$rust"
  [ -s "$ours" ] && time_it "$b" ours-wasmtime "$W" run --preload host="$here/portable/host.wasm" --invoke "f$(entry "$ours")" "$ours"
  [ -s "$ours" ] && time_it "$b" ours-node "$N" "$here/portable/run.mjs" "$ours"
  for v in ${VARIANTS:-}; do  # hand-edited modules, out/variants/B.V.wasm
    f=$here/out/variants/$b.$v.wasm
    [ -s "$f" ] && time_it "$b" "$v-wasmtime" "$W" run --preload host="$here/portable/host.wasm" --invoke "f$(entry "$f")" "$f"
  done
  flush
done
echo "# load after: $(cut -d' ' -f1-3 /proc/loadavg)"
