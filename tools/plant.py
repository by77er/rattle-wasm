#!/usr/bin/env python3
"""plant.py [NAME...]: plants one error at a time in a copy of the backend, and checks that the proof refuses it.

Each planted error is still a program that AnTT accepts: the changed module has to check by itself. Then the
whole library has to fail. JOBS of them go at a time (4), each with about 1.5 GB for up to a minute. It
starts from the cache in .cache, which `./check.sh backend` fills, and leaves it as it is; copies and logs
go to out/planted/. NAMEs run only those errors; `--texts` only looks whether each text is still there."""
import concurrent.futures, json, os, re, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
RATTLE = os.environ.get('RATTLE', os.path.join(os.path.dirname(ROOT), 'ext/rattle/rattle'))
ANTT = os.environ.get('ANTT', os.path.join(RATTLE, 'build/cargo/release/antt'))
CACHE = os.environ.get('ANTT_CACHE_DIR', os.path.join(ROOT, '.cache'))
OUT = os.path.join(ROOT, 'out/planted')

ERRORS = []


def plant(name, module, *texts):
    """The error `name` in backend/src/MODULE.antt: old and new texts by turns, each old one there once."""
    ERRORS.append((name, module, list(zip(texts[::2], texts[1::2]))))


# ---- Words

plant('subtract-adds', 'Words', 'binary_code subtract = some (one (W.binary W.i64 W.sub))', 'binary_code subtract = some (one (W.binary W.i64 W.add))')
plant('less-is-unsigned', 'Words', 'binary_code is_less = some (test_code (W.lt W.signed))', 'binary_code is_less = some (test_code (W.lt W.unsigned))')
plant('shift-is-unsigned', 'Words', 'binary_code shift_right_signed = some (one (W.binary W.i64 (W.shr W.signed)))', 'binary_code shift_right_signed = some (one (W.binary W.i64 (W.shr W.unsigned)))')
plant('below-is-above', 'Words', '''  word_code (below offset) =
      some (W.local_get frame_pointer ⨾ number_code offset then one (W.binary W.i64 W.sub))''', '''  word_code (below offset) =
      some (W.local_get frame_pointer ⨾ number_code offset then one (W.binary W.i64 W.add))''')
plant('mask-is-short', 'Words', 'mask Bits16 = 2 ^ 16 - 1', 'mask Bits16 = 2 ^ 15 - 1')
plant('choice-is-swapped', 'Words', "some (test' then W.eqz W.i64 ⨾ W.if gives b' a' ⨾ done)", "some (test' then W.eqz W.i64 ⨾ W.if gives a' b' ⨾ done)")
plant('load-is-signed', 'Words', 'load_code w address in_memory = address >> some (as_address then one (W.load W.i64 (width_of w) W.unsigned 0))', 'load_code w address in_memory = address >> some (as_address then one (W.load W.i64 (width_of w) W.signed 0))')
plant('store-is-wide', 'Words', 'put_code _ w in_memory = some (one (W.store W.i64 (width_of w) 0))', 'put_code _ w in_memory = some (one (W.store W.i64 W.bits64 0))')
plant('sign-extends-32-bits', 'Words', 'unary_code (sign_extend_from w) = one (W.change (W.extend_low W.i64 (width_of w)))', 'unary_code (sign_extend_from w) = one (W.change (W.extend_low W.i32 (width_of w)))')
plant('zeros-from-below', 'Words', 'unary_code leading_zeros = one (W.unary W.i64 W.clz)', 'unary_code leading_zeros = one (W.unary W.i64 W.ctz)')
plant('thread-is-image', 'Words', 'word_code thread_pointer = some (number_code frame.thread)', 'word_code thread_pointer = some (number_code frame.image)')
plant('product-may-overflow', 'Words', 'most_by (suc c) = (2 ^ 64 - 1) / suc c', 'most_by (suc c) = 2 ^ 64 / suc c')
plant('power-is-off', 'Words', 'power_from 64 0 n >>= λ k. some (number_code k then', 'power_from 64 0 n >>= λ k. some (number_code (suc k) then')
plant('remainder-keeps-a-bit', 'Words', 'some (number_code (n - 1) then one (W.binary W.i64 W.and))', 'some (number_code n then one (W.binary W.i64 W.and))')
plant('niche-of-two', 'Words', 'is_niche (binary is_below c (number (suc zero))) a (number (suc zero)) = same_word c a', 'is_niche (binary is_below c (number (suc (suc zero)))) a (number (suc zero)) = same_word c a')

# Masks that are left out
plant('sum-seems-small', 'Words', 'most_of (binary add a b) = min (most_of a + most_of b) (mask Bits64)', 'most_of (binary add a b) = max (most_of a) (most_of b)')
plant('bits-seem-few', 'Words', 'most_of (binary or a b) = whole_bits (max (most_of a) (most_of b))', 'most_of (binary or a b) = max (most_of a) (most_of b)')
plant('fits-with-one-more', 'Words', 'fits_in w a = leb (most_of a) (mask w)', 'fits_in w a = leb (most_of a) (mask w + 1)')
plant('everything-fits', 'Words', 'fits_in w a = leb (most_of a) (mask w)', 'fits_in w a = true')

# Homes in locals, and parts of wider ones
plant('part-from-the-high-end', 'Words', '(in_part p.index (8 * (p.depth - depth))', '(in_part p.index (8 * (depth + byte_count p.width - (p.depth + byte_count w)))')
plant('part-is-always-the-last', 'Words', '(eqb (p.depth + byte_count w) (depth + byte_count p.width)))', 'true)')
plant('part-clears-the-low-bits', 'Words', 'number_code (2 ^ 64 - 1 - mask w * 2 ^ shift))', 'number_code (2 ^ 64 - 1 - mask w))')
plant('part-is-not-shifted', 'Words', 'load_code w _ (in_part index shift last) = some (W.local_get index ⨾ shifted_down shift then kept_part last w)', 'load_code w _ (in_part index shift last) = some (W.local_get index ⨾ kept_part last w)')
plant('float-has-parts', 'Words', '(cond (has_part p depth (byte_count w) && not p.float)', '(cond (has_part p depth (byte_count w))')
plant('homes-overlap', 'Words', 'misses p depth count = leb (p.depth + count) depth || leb (depth + byte_count p.width) p.depth', 'misses p depth count = leb (p.depth + count) (depth + 1) || leb (depth + byte_count p.width) p.depth')
plant('homes-share-a-local', 'Words', 'not (eqb p.index q.index) && misses q p.depth (byte_count p.width) && apart_all p rest', 'misses q p.depth (byte_count p.width) && apart_all p rest')
plant('home-is-the-frame-pointer', 'Words', 'valid (p ∷ rest) = not (eqb p.index 0) && apart_all p rest && valid rest', 'valid (p ∷ rest) = apart_all p rest && valid rest')
plant('float-moves-a-word', 'Words', '| in_local i float ↦ cond float (some (W.local_get i ⨾ W.local_set j ⨾ done)) none', '| in_local i float ↦ some (W.local_get i ⨾ W.local_set j ⨾ done)')

# Copies, and `[x; n]`
plant('copy-ignores-homes', 'Words', 'whole_side (below depth) count = misses_all frame.promoted depth count', 'whole_side (below depth) count = true')
plant('copy-uses-a-home', 'Words', 'with_temporaries t code = cond (indexed_below t frame.promoted) code none', 'with_temporaries t code = code')
plant('pieces-go-back-in-order', 'Words', 'part_stores to (at + byte_count (own_width w)) ws >> part_store to (own_width w) at', 'part_store to (own_width w) at >> part_stores to (at + byte_count (own_width w)) ws')
plant('pieces-from-the-start', 'Words', 'part_load t _ w at = some (W.local_get t ⨾ as_address then one (W.load W.i64 (width_of w) W.unsigned at))', 'part_load t _ w at = some (W.local_get t ⨾ as_address then one (W.load W.i64 (width_of w) W.unsigned 0))')
plant('pieces-leave-a-byte', 'Words', '(cond (leb 1 left) (W.bits8 ∷ pieces fuel (left - 1)) [])', '[]')
plant('no-bytes-are-copied', 'Words', '''    ⨾ W.if W.plain done
        (W.local_get t ⨾ as_address then''', '''    ⨾ W.if W.plain (one W.unreachable)
        (W.local_get t ⨾ as_address then''')
plant('fill-is-a-copy', 'Words', 'word_code count >> some (unless_none t W.memory_fill))', 'word_code count >> some (unless_none t W.memory_copy))')
plant('long-store-overlaps', 'Words', 'some (W.local_get t ⨾ number_code 8 then W.binary W.i64 W.add ⨾ as_address', 'some (W.local_get t ⨾ number_code 4 then W.binary W.i64 W.add ⨾ as_address')
plant('repeat-goes-past-the-end', 'Words', '(copy_code t (min at (total - at)) (below (depth - at)) (below depth)', '(copy_code t at (below (depth - at)) (below depth)')
plant('repeat-starts-a-byte-off', 'Words', '(copy_code t (min at (total - at)) (below (depth - at)) (below depth)', '(copy_code t (min at (total - at)) (below (depth - at)) (below (depth - 1))')
plant('repeat-leaves-a-byte', 'Words', '>> repeat_code t depth fuel (at + min at (total - at)) total)', '>> repeat_code t depth fuel (at + min at (total - at) + 1) total)')
plant('repeat-fills-with-an-address', 'Words', 'address_code (load Bits8 (below depth))', 'address_code (below depth)')
plant('repeat-fills-over-homes', 'Words', '''  fill_code_from depth count = cond (whole_side (below depth) count)''', '''  fill_code_from depth count = cond true''')
plant('words-are-filled-as-bytes', 'Words', '(cond (eqb size 1 && ltb small_copy count) (fill_code_from depth count)', '(cond (ltb small_copy count) (fill_code_from depth count)')
plant('repeat-leaves-the-frame', 'Words', 'command_code t (spread (below depth) size count) = cond (leb (size * count) depth)', 'command_code t (spread (below depth) size count) = cond true')

# ---- Statements

plant('exit-goes-one-further', 'Bodies', 'some (one (W.br (depth - 1 - target)))', 'some (one (W.br (depth - target)))')
plant('loop-ends', 'Bodies', 'some (one (W.loop W.plain (inner then one (W.br 0))))', 'some (one (W.loop W.plain (inner then one (W.br 1))))')
plant('block-has-another-depth', 'Bodies', '''        inner ← run_body result body top (suc depth) (depth ∷ exits)
        some (one (W.block W.plain inner))''', '''        inner ← run_body result body top (suc depth) (suc depth ∷ exits)
        some (one (W.block W.plain inner))''')
plant('arms-are-swapped', 'Bodies', 'some (test then W.eqz W.i64 ⨾ W.if W.plain when_false when_true ⨾ done))', 'some (test then W.eqz W.i64 ⨾ W.if W.plain when_true when_false ⨾ done))')
plant('arms-have-another-depth', 'Bodies', 'when_false ← run_arms result rest is_long bits top (suc depth) exits', 'when_false ← run_arms result rest is_long bits top depth exits')
plant('last-arm-is-always-taken', 'Bodies', '''never_taken (otherwise (then_body unreachable _)) = true
never_taken _ = false''', '''never_taken (otherwise _) = true
never_taken _ = false''')
plant('late-method-goes-on', 'Bodies', '        | some _ ↦ some (stops overflows)', '        | some _ ↦ some done')
plant('abort-is-an-overflow', 'Bodies', 'trap_host user_abort = panics', 'trap_host user_abort = overflows')
plant('access-is-unguarded', 'Bodies', 'is_access (bulk _ _ _) = true\nis_access _ = false', 'is_access _ = true')
plant('homes-are-forgotten', 'Bodies', 'is_empty (_ ∷ _) = false', 'is_empty (_ ∷ _) = true')

# Floats
plant('float-operands-are-swapped', 'Bodies', "some (first' then second' then kept)", "some (second' then first' then kept)")
plant('float-less-is-at-most', 'Bodies', 'float_operation lt f = some (float_test f W.less)', 'float_operation lt f = some (float_test f W.at_most)')
plant('float-is-left-long', 'Bodies', 'from_float W.f32 = W.change (W.to_int W.f32) ⨾ W.change (W.extend_i32 W.unsigned) ⨾ done', 'from_float W.f32 = W.change (W.to_int W.f32) ⨾ W.change (W.extend_i32 W.signed) ⨾ done')
plant('float-minus-is-plus', 'Bodies', 'float_arith (Rvalue_sub _) W.f64 = some W.minus', 'float_arith (Rvalue_sub _) W.f64 = some W.plus')
plant('float-goes-in-a-word', 'Bodies', '| in_local index float ↦ cond (float && eqb (suc m) 8) (some (one (W.local_set index)))', '| in_local index float ↦ cond (eqb (suc m) 8) (some (one (W.local_set index)))')
plant('sum-for-any-constant', 'Bodies', 'is_two f (a_number n) = eqb n (two_bits f)', 'is_two f (a_number n) = true')
plant('two-is-four', 'Bodies', 'two_bits W.f64 = 2 ^ 62', 'two_bits W.f64 = 2 ^ 62 + 2 ^ 52')
plant('sum-with-two', 'Bodies', '(cond (is_two f second) (Rvalue_add mode, first, first)', '(cond (is_two f second) (Rvalue_add mode, first, second)')

# Atomics and the host
plant('swap-gives-the-new', 'Bodies', '''      old ← set home (load_integer own address)
      some (old ⨾ᶜ store_integer own address value)''', '''      old ← set home (load_integer own address)
      some (store_integer own address value ⨾ᶜ old)''')
plant('exchange-if-other', 'Bodies', '(store_integer own address value) Command.skip)', 'Command.skip (store_integer own address value))')
plant('fetch-reads-its-result', 'Bodies', '''        unless_among to [ pointer, amount ] (fetch_with subtract ty pointer amount to)''', '''        fetch_with subtract ty pointer amount to''')
plant('call-has-a-word-less', 'Bodies', '(replicate (6 - length passed) (number_code 0))', '(replicate (5 - length passed) (number_code 0))')
plant('call-word-is-not-extended', 'Bodies', 'call_modulus (scalar (Ty.int IntTy.u32)) = some (some (2 ^ 32))', 'call_modulus (scalar (Ty.int IntTy.u32)) = some none')
plant('unmaps-is-remaps', 'Bodies', 'special to (intrinsic unmap_pages [ a, b ]) = host_call to unmaps [ a, b ]', 'special to (intrinsic unmap_pages [ a, b ]) = host_call to remaps [ a, b, b ]')
plant('thread-starts', 'Bodies', 'zero_code to = bind (plan.home to) λ home. bind (keep_in home) λ kept. some (number_code 0 then kept)', 'zero_code to = bind (plan.home to) λ home. bind (keep_in home) λ kept. some (number_code 1 then kept)')

# ---- Selects

plant('picks-are-swapped', 'Selecting', 'value_in on_false x then (value_in on_true x then (test then W.eqz W.i64 ⨾ W.select ⨾ done))', 'value_in on_true x then (value_in on_false x then (test then W.eqz W.i64 ⨾ W.select ⨾ done))')
plant('sets-come-early', 'Selecting', 'set_all code (x ∷ rest) = code x then (set_all code rest then one (W.local_set x))', 'set_all code (x ∷ rest) = code x then (W.local_set x ⨾ set_all code rest)')
plant('select-divides-by-zero', 'Selecting', 'never_traps (W.div W.unsigned) b = is_divisor b', 'never_traps (W.div W.unsigned) b = true')
plant('arm-sees-the-old-local', 'Selecting', 'some ((ty, value_in now x) ∷ stack, now)', 'some ((ty, one (W.local_get x)) ∷ stack, now)')
plant('select-mixes-types', 'Selecting', 'only_if (same_ty own ty) (stack, (x, a) ∷ now)', 'only_if true (stack, (x, a) ∷ now)')

# ---- Calls

plant('calls-the-next-function', 'Bodies', '(one (W.call (first_own + index)))', '(one (W.call (first_own + index + 1)))')
plant('call-ignores-the-type', 'Bodies', 'cond (same_type (link.type_of callee) type) (one', 'cond true (one')
plant('callee-frame-overlaps', 'Bodies', 'W.local_get frame_pointer ⨾ number_code (plan.size + 16) then one (W.binary W.i64 W.sub)', 'W.local_get frame_pointer ⨾ number_code (plan.size + 8) then one (W.binary W.i64 W.sub)')
plant('indirect-call-has-another-type', 'Bodies', 'W.change W.wrap_i64 ⨾ W.call_indirect type ⨾ done', 'W.change W.wrap_i64 ⨾ W.call_indirect (function_type 6 true) ⨾ done')
plant('address-comes-first', 'Bodies', '(words then (place_code home then (how then kept)))', '(place_code home then (words then (how then kept)))')
plant('address-is-in-a-word', 'Bodies', 'result_local = 5', 'result_local = 4')
plant('words-are-not-padded', 'Bodies', 'first_words given by_address = cond by_address (padded_words given) (take 4 given)', 'first_words given _ = take 4 given')
plant('call-passes-three-words', 'Bodies', 'padded_words given = take 4 (given ++ replicate 4 (Words_number 0))', 'padded_words given = take 4 (take 3 given ++ replicate 4 (Words_number 0))')
plant('words-are-spilled-off', 'Bodies', 'words_to (spill_place plan.size) 0 (drop 6 given)', 'words_to (spill_place plan.size) 1 (drop 6 given)')
plant('spare-words-are-off', 'Bodies', 'spare_place size index = size + 16 + spare_depth index', 'spare_place size index = size + 8 + spare_depth index')
plant('spills-may-overlap', 'Bodies', '_ ← only_if (leb (plan.limit + 8 * (length given - 6)) plan.size) tt', '_ ← only_if true tt')
plant('nothing-is-put-back', 'Bodies', '(flush_code (passed_homes plan arguments frame.promoted)', '(flush_code []')
plant('last-is-not-put-back', 'Bodies', '''is_passed plan (Operand.copy local ∷ rest) p = elim (plan.home local) [''', '''is_passed plan (Operand.copy local ∷ []) p = false
is_passed plan (Operand.copy local ∷ rest) p = elim (plan.home local) [''')
plant('put-back-as-a-float', 'Words', '''    home_address p then W.local_get p.index ⨾ to_word p.float
      then W.store''', '''    home_address p then W.local_get p.index ⨾ done
      then W.store''')

# Results of two words
plant('results-are-swapped', 'Bodies', 'some (second then first))\n        (cond (misses_all', 'some (first then second))\n        (cond (misses_all')
plant('returns-are-swapped', 'Bodies', 'some (first then second then one W.return))', 'some (second then first then one W.return))')
plant('three-words-fit-two', 'Bodies', 'fits_two_words bytes = leb bytes 16', 'fits_two_words bytes = leb bytes 24')
plant('result-goes-off', 'Bodies', '''  place_code home = cond (fits_two_words home.size) done
      (W.local_get frame_pointer ⨾ number_code home.depth then''', '''  place_code home = cond (fits_two_words home.size) done
      (W.local_get frame_pointer ⨾ number_code (home.depth + 8) then''')
plant('result-pads-over-a-home', 'Bodies', '(cond (misses_all frame.promoted home.depth ((home.size + 7) / 8 * 8)) (some (W.drop ⨾ W.drop ⨾ done)) none)', '(cond (misses_all frame.promoted home.depth home.size) (some (W.drop ⨾ W.drop ⨾ done)) none)')
plant('large-result-is-not-written', 'Bodies', 'some (code then number_code 0 then number_code 0 then one W.return))', 'some (number_code 0 then number_code 0 then one W.return))')
plant('word-may-not-fit', 'Bodies', 'keep_in home = keep_as (λ _. false) home', 'keep_in home = keep_as (λ _. true) home')

# ---- Starting a function

plant('stack-check-ignores-the-frame', 'Bodies', 'number_code (plan.size + margin + link.lowest)', 'number_code (margin + link.lowest)')
plant('stack-check-is-inverted', 'Bodies', 'W.if W.plain (stops overflows) done ⨾ done)', 'W.if W.plain done (stops overflows) ⨾ done)')
plant('margin-is-narrow', 'Bodies', 'margin = 80', 'margin = 40')
plant('fifth-word-is-a-parameter', 'Bodies', 'in_arguments count = min count 4', 'in_arguments count = min count 5')
plant('words-are-in-other-locals', 'Bodies', 'record { depth = spare_depth index; index = argument_local index;', 'record { depth = spare_depth index; index = argument_local (3 - index);')
plant('homes-over-the-arguments', 'Bodies', 'first_temporary _ = 6', 'first_temporary _ = 5')
plant('address-is-lost', 'Bodies', '(not (fits_two_words bytes) && not kept) count', 'false count')
plant('argument-comes-in-part', 'Bodies', '(load w (binary Words_add from (Words_number at)))', '(load w from)')
plant('argument-goes-over-homes', 'Bodies', '| none ↦ cond (misses_all frame.promoted depth (suc n))', '| none ↦ cond true')
plant('homes-have-other-types', 'Bodies', 'promoted_types (p ∷ rest) = cond p.float (W.float W.f64) (int W.i64) ∷ promoted_types rest', 'promoted_types (_ ∷ rest) = int W.i64 ∷ promoted_types rest')
plant('homes-are-anywhere', 'Bodies', 'cond (valid homes && inside_homes plan.homes_end own && numbered_from (first_temporary count) own)', 'cond (valid homes && numbered_from (first_temporary count) own)')
plant('own-locals-start-lower', 'Bodies', 'locals = words (6 - parameter_count count', 'locals = words (5 - parameter_count count')
plant('type-forgets-the-address', 'Bodies', 'parameter_count count by_address = cond by_address 6 (1 + in_arguments count)', 'parameter_count count by_address = 1 + in_arguments count')
plant('callee-has-another-type', 'Bodies', '| some f ↦ function_type (length f.parameters) (gives_by_address declarations f callee.generic_args)', '| some f ↦ function_type (length f.parameters) false')
plant('stub-returns', 'Bodies', 'locals = []; body = stops overflows }', 'locals = []; body = number_code 0 then number_code 0 }')

# ---- Storage

plant('storage-is-forgotten', 'Bodies', 'rest ← run_body result body begun.1 depth exits', 'rest ← run_body result body top depth exits')
plant('storage-pointer-is-off', 'Bodies', 'command ← set (object (below home.depth) home.type) (of_word at.1)', 'command ← set (object (below (home.depth + 8)) home.type) (of_word at.1)')
plant('storage-has-no-limit', 'Bodies', '_ ← only_if (leb at.0 plan.limit && ltb 0 align) tt', '_ ← only_if (ltb 0 align) tt')
plant('storage-overlaps', 'Bodies', 'let at = storage_at context top bytes align', 'let at = storage_at context (top - 8) bytes align')
plant('storage-is-short', 'Bodies', 'let at = storage_at context top bytes align', 'let at = storage_at context top (bytes - 1) align')

# ---- The helper functions

plant('product-loses-a-carry', 'Helpers', '    ⨾ get 7 ⨾ k 32 ⨾ shr ⨾ op W.add\n    ⨾ get 8 ⨾ k 32 ⨾ shr ⨾ op W.add ⨾ done;', '    ⨾ get 7 ⨾ k 32 ⨾ shr ⨾ op W.add ⨾ done;')
plant('division-has-a-round-less', 'Helpers', 'k 128 ⨾ put 5', 'k 127 ⨾ put 5')
plant('remainder-is-the-quotient', 'Helpers', '⨾ get 4 ⨾ k 2 ⨾ W.compare W.i64 (W.ge W.unsigned) ⨾ W.select ⨾ done', '⨾ get 4 ⨾ k 2 ⨾ W.compare W.i64 (W.gt W.unsigned) ⨾ W.select ⨾ done')
plant('lower-is-higher', 'Helpers', '    get 4 ⨾ get 3 ⨾ W.compare W.i64 (W.lt W.unsigned) ⨾ W.change (W.extend_i32 W.unsigned)\n    ⨾ get 3 ⨾ get 4 ⨾', '    get 3 ⨾ get 4 ⨾ W.compare W.i64 (W.lt W.unsigned) ⨾ W.change (W.extend_i32 W.unsigned)\n    ⨾ get 4 ⨾ get 3 ⨾')

# ---- The two passes over MIR

plant('sinks-what-is-read', 'Sinking', 'operand_ok (copy z) = not (dead z)', 'operand_ok (copy z) = true')
plant('sinks-past-a-change', 'Sinking', '(not (dead y) && (rvalue_ok dead e && operands_ok (λ z. eqb z y) fields))', '(not (dead y) && rvalue_ok dead e)')
plant('facts-outlive-a-change', 'Checks', 'written x facts = cond (is_word (get_elem? types x)) [ small x ] [] ++ kill x facts', 'written x facts = cond (is_word (get_elem? types x)) [ small x ] [] ++ facts')
plant('largest-is-off', 'Checks', 'max_less_one = 18446744073709551614', 'max_less_one = 18446744073709551613')
plant('at-least-is-less', 'Checks', 'decide_on facts (at_least (copy x) (copy y)) = by_order facts x y false', 'decide_on facts (at_least (copy x) (copy y)) = by_order facts x y true')
plant('facts-outlive-a-round', 'Checks', '(loop (check_body (keep body facts) body).0 ⨾ skip, none)', '(loop (check_body facts body).0 ⨾ skip, none)')
plant('constant-of-another-local', 'Checks', 'constant_in (fixed z ty bits ∷ rest) x = cond (eqb z x) (some (ty, bits)) (constant_in rest x)', 'constant_in (fixed z ty bits ∷ rest) x = some (ty, bits)')
plant('constant-outlives-a-change', 'Checks', 'ignores x (fixed z _ _) = off x z', 'ignores _ (fixed _ _ _) = true')
plant('constant-may-be-a-nan', 'Checks', 'is_number f bits = is_pattern f bits && not (nan_bits f bits)', 'is_number f bits = is_pattern f bits')
plant('constant-is-off', 'Checks', '[ fixed x (maybe_nan f) bits ]', '[ fixed x (maybe_nan f) 0 ]')

# ---- The finished code, tidied

plant('opposite-of-less-is-greater', 'Tidy', 'opposite (W.lt sign) = W.ge sign', 'opposite (W.lt sign) = W.gt sign')
plant('any-number-is-a-flag', 'Tidy', 'is_flag _ = false', 'is_flag _ = true')
plant('even-mask-keeps-a-flag', 'Tidy', 'cond (is_flag a && eqb (m % 2) 1) (widened a)', 'cond (is_flag a) (widened a)')
plant('choice-of-a-negation-is-kept', 'Tidy', '(chosen b a test)', '(chosen a b test)')
plant('arms-of-a-negation-are-kept', 'Tidy', 'pushed test (W.if type on_false on_true ⨾ rest)', 'pushed test (W.if type on_true on_false ⨾ rest)')
plant('division-goes-unused', 'Tidy', 'may_trap (W.div _) = true', 'may_trap (W.div _) = false')
plant('cut-float-goes-unused', 'Tidy', 'is_total (W.truncate _ _ _) = false', 'is_total (W.truncate _ _ _) = true')
plant('code-after-a-test-is-dead', 'Tidy', 'leaves (W.br _) = true', 'leaves (W.br _) = true\nleaves (W.br_if _) = true')
plant('value-waits-across-a-set', 'Tidy', '(cond (any_reads x (before_last es)) (all_pushed es', '(cond false (all_pushed es')
plant('known-value-outlives-a-set', 'Tidy', 'cond (eqb x y || reads x e) (known_after x rest)', 'cond (eqb x y) (known_after x rest)')
plant('old-value-is-known', 'Tidy', '((x, last_of es) ∷ forgotten x now)', '((x, last_of es) ∷ now)')
plant('known-value-enters-a-loop', 'Tidy', 'walk (W.loop type body ⨾ rest) es _ = all_pushed es (W.loop type (walk body [] []) ⨾ walk rest [] [])', 'walk (W.loop type body ⨾ rest) es now = all_pushed es (W.loop type (walk body [] now) ⨾ walk rest [] [])')
plant('value-on-the-stack-is-not-dropped', 'Tidy', 'drop_from es now next = cond (has_top (last_of es)) (W.drop ⨾ next [] now)', 'drop_from es now next = cond (has_top (last_of es)) (next [] now)')
plant('lost-value-comes-out', 'Tidy', 'fine (W.frame _ _ _ _ ⨾ _) = false', 'fine (W.frame _ _ _ _ ⨾ rest) = fine rest')
plant('lost-values-are-not-looked-for', 'Tidy', 'cond (fine new) new (walked fuel', 'cond true new (walked fuel')

# ---- The module

plant('padding-comes-after-the-entry', 'Program', '(replicate (padding (length m.functions)) empty_function ++ [ entry ])', '(entry ∷ replicate (padding (length m.functions)) empty_function)')
plant('padding-shifts-the-functions', 'Program', 'functions = map tidied m.functions ++ (replicate (padding (length m.functions)) empty_function ++ [ entry ]);', 'functions = replicate (padding (length m.functions)) empty_function ++ (map tidied m.functions ++ [ entry ]);')

plant('functions-start-at-one', 'Program', '(numbered 0 layout.callees leaf)', '(numbered 1 layout.callees leaf)')
plant('functions-skip-a-number', 'Program', 'numbered (suc start) rest (insert', 'numbered (suc (suc start)) rest (insert')
plant('helpers-come-twice', 'Program', 'functions = helpers ++ functions_of frame layout.callees;', 'functions = helpers ++ helpers ++ functions_of frame layout.callees;')
plant('first-function-is-off', 'Bodies', 'first_own = 9', 'first_own = 10')
plant('table-has-the-hosts', 'Program', 'table_of start (suc count) = some (first_own + start) ∷ table_of (suc start) count', 'table_of start (suc count) = some start ∷ table_of (suc start) count')
plant('descriptor-is-off', 'Program', 'literal (word_bytes 8 index)', 'literal (word_bytes 8 (suc index))')
plant('pointer-loses-its-offset', 'Program', 'some (word_bytes 8 (n + addend) ++ later)', 'some (word_bytes 8 n ++ later)')
plant('data-is-misaligned', 'Program', '_ ← only_if (leb from at && eqb ((image + at) % it.align) 0) tt', '_ ← only_if (leb from at) tt')
plant('data-overlaps', 'Program', '_ ← only_if (leb from at && eqb ((image + at) % it.align) 0) tt', '_ ← only_if (eqb ((image + at) % it.align) 0) tt')
plant('data-has-no-memory', 'Program', 'pages = (image + length contents) / page + 2;', 'pages = image / page;')
plant('main-is-not-checked', 'Program', '_ ← only_if (main_is_first source layout.callees) tt', '_ ← only_if true tt')
plant('stack-starts-in-the-image', 'Program', 'number_code exit_number then number_code first_frame', 'number_code exit_number then number_code (first_frame + 32)')
plant('exits-with-the-second-word', 'Program', 'W.call first_own ⨾ W.drop ⨾ number_code 0', 'W.call first_own ⨾ W.const (W.i32_of 0) ⨾ W.select ⨾ number_code 0')
plant('exits-one-thread', 'Bodies', 'exit_number = number Sysno.exit_group', 'exit_number = number Sysno.exit')
plant('stops-are-swapped', 'Bodies', '''host_index overflows = 0
host_index panics = 1''', '''host_index overflows = 1
host_index panics = 0''')
plant('maps-are-swapped', 'Bodies', '''host_index maps = 3
host_index unmaps = 4''', '''host_index maps = 4
host_index unmaps = 3''')
plant('report-has-another-number', 'Bodies', 'report_number = 2 ^ 32', 'report_number = 2 ^ 32 + 1')
plant('calls-have-other-numbers', 'Bodies', 'λ it. some (number it.1)', 'λ it. some (number it.1 + 1)')
plant('stack-has-no-end', 'Program', 'lowest = stack_bottom;', 'lowest = 0;')

# ---- What the host promises (`HostContract`): each clause in turn says nothing

CONTRACT = 'Proof/Host'
plant('mapping-may-be-null', CONTRACT, 'pub not_null : 0 < address', 'pub not_null : 0 ≤ address')
plant('mapping-is-at-any-address', CONTRACT, 'pub at_page : address % page_size ≡ 0', 'pub at_page : address % page_size ≡ address % page_size')
plant('mapping-is-in-old-memory', CONTRACT, 'pub past : old.pages * page_size ≤ address', 'pub past : 0 ≤ address')
plant('mapping-ends-outside', CONTRACT, 'pub inside : address + size ≤ new.pages * page_size', 'pub inside : address ≤ new.pages * page_size')
plant('mapping-needs-more-bits', CONTRACT, 'pub small : new.pages * page_size < 2 ^ 32', 'pub small : new.pages * page_size < 2 ^ 33')
plant('mapping-changes-the-rest', CONTRACT, 'new.bytes a ≡ old.bytes a', 'new.bytes a ≡ new.bytes a')
plant('mapping-is-not-zero', CONTRACT, 'address ≤ a → a < address + size → received.bytes a ≡ 0))', 'address ≤ a → a < address + size → received.bytes a ≡ received.bytes a))')
plant('unmapping-does-anything', CONTRACT, '''      → h history (host_index unmaps) [ i64_of size, i64_of address ] wasm
        ≡ some (record { results = [ i64_of 0 ]; received = wasm })''', '''      → h history (host_index unmaps) [ i64_of size, i64_of address ] wasm
        ≡ h history (host_index unmaps) [ i64_of size, i64_of address ] wasm''')
plant('remapping-loses-the-bytes', CONTRACT, 'received.bytes (moved + i) ≡ wasm.bytes (address + i))', 'received.bytes (moved + i) ≡ received.bytes (moved + i))')
plant('remapping-is-not-zero', CONTRACT, 'size ≤ i → i < new_size → received.bytes (moved + i) ≡ 0))', 'size ≤ i → i < new_size → received.bytes (moved + i) ≡ received.bytes (moved + i)))')
plant('stops-may-return', CONTRACT, '''      → h history (host_index (trap_host kind)) [] wasm ≡ none

''', '''      → h history (host_index (trap_host kind)) [] wasm ≡ h history (host_index (trap_host kind)) [] wasm

''', 'stops = refusing_stops exits error;', 'stops = λ _ _ _. refl;')
plant('exit-may-return', CONTRACT, '(call_arguments exit_number [ word ]) wasm ≡ none', '(call_arguments exit_number [ word ]) wasm\n        ≡ h history (host_index calls_system) (call_arguments exit_number [ word ]) wasm',
      'grind_qf only (is_last, small, exit_true);', 'refl;')
plant('last-call-may-return', CONTRACT, 'row.exits ≡ true → h history (host_index calls_system) (call_arguments number words) wasm ≡ none)', 'row.exits ≡ true → row.exits ≡ true)',
      '(λ ends. grind_qf only (is_last, by_row, ends),', '(λ ends. ends,')
plant('call-result-may-be-long', CONTRACT, '× (fits (signed_word x86_64) result ≡ true)', '× (fits (signed_word x86_64) result ≡ fits (signed_word x86_64) result)', '            error_fits,\n', '            refl,\n')
plant('call-answers-anything', CONTRACT, 'row.allows trace (exchange_of opened received result) ≡ true)\n            ×', 'row.allows trace (exchange_of opened received result) ≡ row.allows trace (exchange_of opened received result))\n            ×',
      '(λ trace. allowed name row listed goes_on trace opened),', '(λ _. refl),')
plant('call-fills-too-much', CONTRACT, '× (fits_in opened.filled received ≡ true)', '× (fits_in opened.filled received ≡ fits_in opened.filled received)', '            nothing_fits opened.filled,\n', '            refl,\n')
plant('call-changes-other-bytes', CONTRACT, '((a : ℕ) → bytes a ≡ written_in wasm.bytes opened.filled received a))', '((a : ℕ) → bytes a ≡ bytes a))', 'λ a. sym (nothing_written wasm.bytes opened.filled a)));', 'λ _. refl));')


def copy_of(name):
    """A copy of the backend, with the mounts where they are now, and a copy of the cache."""
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copytree(os.path.join(ROOT, 'backend/src'), d + '/backend/src')
    project = json.load(open(os.path.join(ROOT, 'backend/antt-project.json')))
    project['mounts'] = {k: os.path.normpath(os.path.join(ROOT, 'backend', v)) for k, v in project['mounts'].items()}
    with open(d + '/backend/antt-project.json', 'w') as f:
        json.dump(project, f, indent=2, ensure_ascii=False)
    shutil.copytree(CACHE, d + '/cache')
    return d


def check(d, what, log):
    with open(f'{d}/{log}', 'w') as f:
        return subprocess.run(['nice', '-n', '15', 'timeout', os.environ.get('LIMIT', '600'), ANTT, 'check', '--memory-limit', '3GiB', what],
                              cwd=d + '/backend', stdout=f, stderr=subprocess.STDOUT,
                              env=dict(os.environ, ANTT_CACHE_DIR=d + '/cache')).returncode


def refusal(d):
    """The first error that isn't only about something else that failed: where, and its kind."""
    for line in open(d + '/library.log'):
        m = re.match(r'src/(\S+)\.antt:\d+:\d+: ([A-Z]\w+): (.*)', line)
        if m and m.group(2) != 'DependsOnUnadmitted':
            name = re.search(r'in `([^`]+)`', m.group(3))
            return f'{m.group(1)}: {name.group(1) if name else m.group(3)[:80]} ({m.group(2)})'
    return None


def run(error):
    name, module, texts = error
    d = copy_of(name)
    path = f'{d}/backend/src/{module}.antt'
    text = open(path, newline='').read()
    for old, new in texts:
        text = text.replace(old, new)
    with open(path, 'w', newline='') as f:
        f.write(text)
    try:
        if check(d, f'src/{module}.antt', 'module.log'):
            return name, 'broken', 'the changed module does not check by itself: see module.log'
        code = check(d, 'src', 'library.log')
        if code == 0:
            return name, 'NOT REFUSED', ''
        where = refusal(d)
        return (name, 'refused', where) if where else (name, 'broken', f'exit {code} without an error: see library.log')
    finally:
        shutil.rmtree(d + '/cache', ignore_errors=True)


def main():
    names = [a for a in sys.argv[1:] if not a.startswith('--')]
    chosen = [e for e in ERRORS if not names or e[0] in names]
    unknown = set(names) - {e[0] for e in ERRORS}
    source = {m: open(f'{ROOT}/backend/src/{m}.antt', newline='').read() for m in {e[1] for e in chosen}}
    gone = [e[0] for e in chosen if any(source[e[1]].count(old) != 1 or old == new for old, new in e[2])]
    if unknown or gone or len({e[0] for e in ERRORS}) != len(ERRORS):
        sys.exit(f'no such error: {sorted(unknown)}; its text is not in the module once: {gone}')
    if '--texts' in sys.argv:
        return print(f'{len(chosen)} errors, and the text of each is there once')
    start = time.time()
    d = copy_of('unchanged')
    if check(d, 'src', 'library.log'):
        sys.exit(f'the unchanged backend does not check: see {d}/library.log')
    shutil.rmtree(d + '/cache')
    print('unchanged: accepted', flush=True)
    results = {}
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('JOBS', '4'))) as pool:
        for name, what, where in pool.map(run, chosen):
            results.setdefault(what, []).append(name)
            print(f'{name}: {what}{", " if where else ""}{where or ""}', flush=True)
    print(f'{len(chosen)} errors in {time.time() - start:.0f} s: ' + ', '.join(f'{len(v)} {k}' for k, v in sorted(results.items())))
    sys.exit(set(results) != {'refused'})


main()
