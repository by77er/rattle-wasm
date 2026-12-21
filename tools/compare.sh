#!/bin/bash
# compare.sh NAME: compares a program's runs, once tools/reference.sh and tools/wasm.sh have built it.
# The output and the ending must be the same in the x86-64 executable, Rattle's interpreter and Node.
# A `main` that returns ends as an exit with its value, which is what Rattle's runtime does.
set -uo pipefail
here=$(cd "$(dirname "$(realpath "$0")")/.." && pwd)
name=$1 ref=$here/out/reference/$1 wasm=$here/out/wasm/$1
# A user's abort is `ud2` in x86-64, which Linux reports as SIGILL.
ending() { sed -n '1{s/^returned /exited /; s/^exited with status /exited /; s/^signal 4$/aborted/; s/^aborted: UserAbort$/aborted/; s/^panicked$/aborted/; p}' "$1"; }
node "$here/portable/run.mjs" "$wasm/$name.wasm" < "$ref/stdin" > "$wasm/node.stdout" 2> "$wasm/node.stderr"
tail -1 "$wasm/node.stderr" > "$wasm/node.ending"
sed -i '$d' "$wasm/node.stderr"
x86=$(ending "$ref/x86.ending") interpreted=$(ending "$ref/interpret.ending") wasm_end=$(ending "$wasm/node.ending")
status=0
[ "$x86" = "$wasm_end" ] || { echo "$name: x86-64 $x86, WebAssembly $wasm_end"; status=1; }
[ "$interpreted" = "$wasm_end" ] || { echo "$name: interpreter $interpreted, WebAssembly $wasm_end"; status=1; }
cmp -s "$ref/x86.stdout" "$wasm/node.stdout" || { echo "$name: the output differs from x86-64's"; diff "$ref/x86.stdout" "$wasm/node.stdout" | head -5; status=1; }
cmp -s "$ref/interpret.stdout" "$wasm/node.stdout" || { echo "$name: the output differs from the interpreter's"; status=1; }
[ $status = 1 ] || echo "$name: the same ($wasm_end, $(wc -c < "$wasm/node.stdout") bytes of output)"
exit $status
