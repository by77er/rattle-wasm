#!/bin/bash
# bench/variants.sh [BENCHES…]: makes out/variants/B.V.wasm from out/wasm/B/B.wasm: `copies` and
# `locals` and `locals,wide` by bench/variant.py, `opt` by Binaryen's wasm-opt -O3, and `locals-opt` and `wide-opt` both; and checks
# that each prints what the original prints (in Wasmtime).
here=$(cd "$(dirname "$(realpath "$0")")/.." && pwd)
B=$here/ext/wabt/wabt-1.0.42/bin W=$here/ext/wasmtime/wasmtime-v52.0.0-x86_64-linux/wasmtime
O=$here/ext/binaryen/binaryen-version_134.a/bin/wasm-opt
V=$here/out/variants
mkdir -p "$V"
run() { "$W" run --preload host="$here/portable/host.wasm" --invoke "f$("$B/wasm-objdump" -x -j Export "$1" | grep -oE '"f[0-9]+"' | tr -d '"f' | sort -n | tail -1)" "$1" 2>/dev/null; }
for b in ${@:-collatz fib sieve sort mandel trees}; do
  "$B/wasm2wat" "$here/out/wasm/$b/$b.wasm" -o "$V/$b.wat"
  "$B/wat2wasm" "$V/$b.wat" -o "$V/$b.same.wasm"  # the same code, encoded by wabt
  want=$(run "$here/out/wasm/$b/$b.wasm")
  for v in copies locals locals,wide; do
    python3 "$here/bench/variant.py" $v "$V/$b.wat" "$V/$b.$v.wat" || exit 1
    "$B/wat2wasm" "$V/$b.$v.wat" -o "$V/$b.$v.wasm" || exit 1
  done
  "$O" -O3 --enable-bulk-memory "$here/out/wasm/$b/$b.wasm" -o "$V/$b.opt.wasm"
  "$O" -O3 --enable-bulk-memory "$V/$b.locals.wasm" -o "$V/$b.locals-opt.wasm"
  "$O" -O3 --enable-bulk-memory "$V/$b.locals,wide.wasm" -o "$V/$b.wide-opt.wasm"
  for v in same copies locals locals,wide opt locals-opt wide-opt; do
    got=$(run "$V/$b.$v.wasm")
    [ "$got" = "$want" ] && echo "$b.$v: same output ($got), $(wc -c < "$V/$b.$v.wasm") bytes" || echo "$b.$v: DIFFERS: $got vs $want"
  done
done
