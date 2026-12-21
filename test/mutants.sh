#!/bin/bash
# mutants.sh: plants one error at a time in a copy of the model, and checks that the comparison
# with the engine notices. Needs about a second for each.
cd "$(dirname "$0")/.." || exit 1
only=" $* "  # the names to try; all of them if none is given
mutant() { # NAME FILE FROM TO
  [[ $only =~ ^\ *$ || $only == *" $1 "* ]] || return
  local d; d=$PWD/out/mutant-$1
  rm -rf "$d" && mkdir -p "$d" && cp -r model "$d/model"
  # The proof is about the model as it was; a mutant only runs.
  sed -i '/pub mod Sound/d' "$d/model/src/Lib.antt" && rm "$d/model/src/Sound.antt"
  grep -qF -- "$3" "$d/model/src/$2" || { echo "$1: no such text"; return; }
  FROM=$3 TO=$4 perl -0pi -e 's/\Q$ENV{FROM}\E/$ENV{TO}/' "$d/model/src/$2"
  MODEL=$d/model OUT=$d nice -n 15 node test/differential.mjs 1000 "${COUNT:-150}" >"$d/log" 2>&1
  if tail -1 "$d/log" | grep -q '"failures":0,'; then echo "$1: MISSED"
  elif tail -1 "$d/log" | grep -q '"failures":'; then echo "$1: caught ($(tail -1 "$d/log" | grep -o '"failures":[0-9]*'))"
  else echo "$1: broken: $(head -c 300 "$d/log")"; fi
}
mutant shift-amount Numbers.antt 'a * 2 ^ (b % n) % 2 ^ n' 'a * 2 ^ (b % (2 * n)) % 2 ^ n' &
mutant signed-shift Numbers.antt 'shifted_right signed n a k =' 'shifted_right signed n a k = a / 2 ^ k
unused_shift : (n a k : ℕ) → ℕ
unused_shift n a k =' &
mutant min-by-minus-one Numbers.antt '(cond (eqb q (2 ^ (n - 1))) none (some q))' '(some q)' &
mutant signed-order Numbers.antt 'key signed n a = (a + 2 ^ (n - 1)) % 2 ^ n' 'key signed n a = a' &
wait
mutant remainder-sign Numbers.antt 'cond (is_negative n a) (negated n r) r' 'r' &
mutant count-zeros Numbers.antt 'unary_bits ctz n a = run_length n' 'unary_bits ctz n a = run_length (n - 1)' &
mutant wrapping-address Interpreter.antt 'is_inside s.store.memory (address + offset) (size_of w)' 'is_inside s.store.memory ((address + offset) % 2 ^ 32) (size_of w)' &
mutant bound-off-by-one Memory.antt 'leb (address + size) (memory.pages * page_size)' 'leb (address + size) (memory.pages * page_size + 1)' &
wait
mutant grow-result Interpreter.antt '(i32_of s.store.memory.pages ∷ vs))
        (finished' '(i32_of (s.store.memory.pages + more) ∷ vs))
        (finished' &
mutant select-order Interpreter.antt '(cond (eqb c 0) b a ∷ vs)' '(cond (eqb c 0) a b ∷ vs)' &
# A wrong jump can make a program run for very long, so this one gets few programs.
COUNT=12 mutant table-default Interpreter.antt 'get_or depths c last' 'get_or depths c (last + 1)' &
mutant indirect-type Interpreter.antt 'cond (same_type f.type type) (perform m fuel s vs (call x)) trapping' 'perform m fuel s vs (call x)' &
wait
mutant zero-sign Floats.antt '(is_sign_negative a || is_sign_negative b)' '(is_sign_negative a && is_sign_negative b)' &
mutant nearest-ties Floats.antt 'A.ties_even' 'A.ties_away' &
mutant single-rounding Floats.antt 'float_operand to from a = is_float to (is_quiet_enough from a) (rounded (format to)' 'float_operand to from a = is_float to (is_quiet_enough from a) (rounded (format from)' &
mutant truncation-bound Floats.antt 'cond negative (cond (leb whole (2 ^ (n - 1)))' 'cond negative (cond (ltb whole (2 ^ (n - 1)))' &
wait
mutant saturation-bound Floats.antt 'bound n unsigned negative = cond negative 0 (2 ^ n - 1)' 'bound n unsigned negative = cond negative 0 (2 ^ n - 2)' &
mutant nan-lost Floats.antt 'float_unary_of ty neg a = bits (signed_as ty (not (is_minus ty a)) a)' 'float_unary_of ty neg a = bits (signed_as ty (is_minus ty a) a)' &
mutant copy-overlap Memory.antt '(bytes (from + (other - to)))' '(bytes (from + (other - to) % 8))' &
mutant low-sign Floats.antt '(extend signed (width_bits w) (width ty) (a % 2 ^ width_bits w))' '(extend unsigned (width_bits w) (width ty) (a % 2 ^ width_bits w))' &
wait
mutant host-order Interpreter.antt '(finished (answered s x arguments reply.results reply.received)' '(finished (answered s 0 arguments reply.results reply.received)' &
mutant valid-tee Valid.antt 'passes [ ty ] [ ty ] t' 'takes ty t' &
mutant valid-select Valid.antt 'selected (some a) b = only_if (suits b a) (some a)' 'selected (some a) b = some (some a)' &
mutant valid-leftover Valid.antt '_ ∷ _ ↦ false ]' '_ ∷ _ ↦ true ]' &
wait
