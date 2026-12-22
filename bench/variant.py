#!/usr/bin/env python3
"""variant.py PASSES IN.wat OUT.wat: hand-made optimisations of this backend's output, to measure
what each cause of slowness costs. Not part of the compiler, and not proved: a variant is checked
only by its output agreeing with the original's. PASSES is a comma-separated list of:

  copies  a memory.copy of a constant 1, 2, 4 or 8 bytes becomes a load and a store.
  locals  a frame slot (an address `frame pointer - K`) whose address never escapes, and which is
          only ever loaded and stored whole with one width, becomes a WebAssembly local. Implies
          `copies`. An escaping address blocks the 256 bytes above it (80 for a callee's frame
          pointer, 8 for the result address of a call whose result is a word), so this is a lower
          bound on what keeping locals in locals gives.
  wide    with `locals`: a memory.copy of a constant 9 to 64 bytes becomes loads and stores.
"""
import re
import sys

passes = set(sys.argv[1].split(','))
text = open(sys.argv[2]).read().split('\n')

LOAD_WIDTH = {'i64.load': 8, 'i64.load32_u': 4, 'i64.load16_u': 2, 'i64.load8_u': 1}
STORE_WIDTH = {'i64.store': 8, 'i64.store32': 4, 'i64.store16': 2, 'i64.store8': 1}


def copies(lines):
    out = []
    for line in lines:
        s = line.strip()
        if s == 'memory.copy' and out and re.fullmatch(r'\s*i32\.const (1|2|4|8)', out[-1]):
            n = int(out[-1].split()[-1])
            ind = out[-1][:len(out[-1]) - len(out[-1].lstrip())]
            load = {8: 'i64.load', 4: 'i64.load32_u', 2: 'i64.load16_u', 1: 'i64.load8_u'}[n]
            store = {8: 'i64.store', 4: 'i64.store32', 2: 'i64.store16', 1: 'i64.store8'}[n]
            out[-1] = f'{ind}{load} align=1'
            out.append(f'{ind}{store} align=1')
        else:
            out.append(line)
    return out


# ---- Types, for the stack's effects
def parse_types(lines):
    types, funcs = {}, {}
    for line in lines:
        m = re.match(r'\s*\(type \(;(\d+);\) \(func(.*)\)\)\s*$', line)
        if m:
            sig = m.group(2)
            p = sum(len(g.split()) for g in re.findall(r'\(param ([^)]*)\)', sig))
            r = sum(len(g.split()) for g in re.findall(r'\(result ([^)]*)\)', sig))
            types[int(m.group(1))] = (p, r)
        m = re.match(r'\s*\(import .*\(func \(;(\d+);\) \(type (\d+)\)', line)
        if m:
            funcs[int(m.group(1))] = int(m.group(2))
        m = re.match(r'\s*\(func \(;(\d+);\) \(type (\d+)\)', line)
        if m:
            funcs[int(m.group(1))] = int(m.group(2))
    return types, funcs


types, funcs = parse_types(text)
STATS = {"aborted": 0}
BINARY = re.compile(r'^[if](32|64)\.(add|sub|mul|div(_[su])?|rem_[su]|and|or|xor|shl|shr_[su]|rotl|rotr|'
                    r'eq|ne|lt(_[su])?|gt(_[su])?|le(_[su])?|ge(_[su])?|min|max|copysign)$')
UNARY = re.compile(r'^[if](32|64)\.(eqz|clz|ctz|popcnt|wrap_i64|extend.*|convert.*|trunc.*|reinterpret.*|'
                   r'promote.*|demote.*|neg|abs|sqrt|ceil|floor|nearest)$')


def promote(body, nlocals):
    """body: list of instruction lines of one function. Returns the new lines and the count of new locals."""
    accesses = []   # (K, width, kind, ...) kind: 'load'/'store'/'other'
    blocked = []    # (lo, hi) ranges of K, inclusive, that can't be promoted
    abort = False
    stack, frames = [], []  # frames: (height, results, dead)
    dead = False
    toks = [l.strip().split(';;')[0].strip() for l in body]

    def escape(entry, span):
        if entry and entry[0] in ('raw', 'addr'):
            k = entry[1]
            blocked.append((k - span + 1, k))
        if entry and entry[0] == 'fp':
            nonlocal abort
            abort = True

    def pop(n, span=256):
        got = []
        for _ in range(n):
            e = stack.pop() if stack else None
            escape(e, span)
            got.append(e)
        return got

    for i, t in enumerate(toks):
        if not t:
            continue
        op = t.split()[0]
        if op in ('block', 'loop', 'if'):
            res = 1 if '(result' in t else 0
            if op == 'if' and not dead:
                pop(1)
            frames.append((len(stack), res, dead))
            continue
        if op == 'else':
            h, res, d0 = frames[-1]
            del stack[h:]
            dead = d0
            continue
        if op == 'end':
            h, res, d0 = frames.pop()
            del stack[h:]
            stack.extend([None] * res)
            dead = d0
            continue
        if dead:
            continue
        if op in ('br', 'return', 'unreachable', 'br_table'):
            # what is on the stack goes somewhere we don't follow
            pop(len(stack) - (frames[-1][0] if frames else 0))
            dead = True
            continue
        if op == 'local.get':
            n = int(t.split()[1])
            stack.append(('fp', i) if n == 0 else None)
        elif op in ('local.set', 'local.tee'):
            n = int(t.split()[1])
            if n == 0:
                abort = True
            pop(1)
            if op == 'local.tee':
                stack.append(None)
        elif op in ('i64.const', 'i32.const', 'f64.const', 'f32.const'):
            stack.append(('const', int(t.split()[1]) if op[1] in '36' and 'i' in op else None, i))
        elif op == 'i64.sub' and len(stack) >= 2 and stack[-2] and stack[-2][0] == 'fp' \
                and stack[-1] and stack[-1][0] == 'const' and stack[-1][1] is not None:
            k = stack[-1][1]
            start = stack[-2][1]
            stack[-2:] = [('raw', k, start)]
        elif op == 'i32.wrap_i64' and stack and stack[-1] and stack[-1][0] == 'raw':
            stack[-1] = ('addr', stack[-1][1], stack[-1][2])
        elif op in LOAD_WIDTH or op.startswith(('i32.load', 'f64.load', 'f32.load', 'i64.load')):
            a = stack.pop() if stack else None
            if a and a[0] == 'addr':
                off = re.search(r'offset=(\d+)', t)
                kind = 'load' if op in LOAD_WIDTH and not off else 'other'
                w = LOAD_WIDTH.get(op, 8)
                accesses.append((a[1], w, kind, op, a[2], i))
            else:
                escape(a, 256)
            stack.append(None)
        elif op in STORE_WIDTH or op.startswith(('i32.store', 'f64.store', 'f32.store', 'i64.store')):
            v = stack.pop() if stack else None
            escape(v, 256)
            a = stack.pop() if stack else None
            if a and a[0] == 'addr':
                off = re.search(r'offset=(\d+)', t)
                kind = 'store' if op in STORE_WIDTH and not off else 'other'
                w = STORE_WIDTH.get(op, 8)
                accesses.append((a[1], w, kind, op, a[2], i))
            else:
                escape(a, 256)
        elif op in ('memory.copy', 'memory.fill'):
            n = stack.pop() if stack else None
            size = n[1] if n and n[0] == 'const' and n[1] is not None else 256
            for e in (stack.pop() if stack else None, stack.pop() if stack else None):
                if e and e[0] in ('addr', 'raw'):
                    blocked.append((e[1] - size + 1, e[1]))
                else:
                    escape(e, 256)
        elif op == 'call' or op == 'call_indirect':
            if op == 'call':
                p, r = types[funcs[int(t.split()[1])]]
            else:
                p, r = types[int(re.search(r'\(type (\d+)\)', t).group(1))]
                p += 1
            args = stack[len(stack) - p:] if p else []
            del stack[len(stack) - p:]
            later = [x.split()[0] for x in toks[i + 1:i + 4] if x]
            nxt = later[0] if later else ''
            # a call that never returns (a panic) lets nothing escape into the rest of this function
            never = later[:1] == ['unreachable'] or later[:2] == ['drop', 'unreachable']
            for j, e in enumerate(args):
                if never:
                    pass
                elif op == 'call' and p == 8 and j == 0:
                    escape(e, 80)
                elif op == 'call' and p == 8 and j == 1 and nxt != 'drop':
                    escape(e, 8)
                else:
                    escape(e, 256)
            stack.extend([None] * r)
        elif op == 'drop':
            pop(1)
        elif op == 'select':
            pop(3)
            stack.append(None)
        elif op == 'br_if':
            pop(1)
        elif op == 'memory.size':
            stack.append(None)
        elif op == 'memory.grow':
            pop(1)
            stack.append(None)
        elif op == 'global.get':
            stack.append(None)
        elif op == 'global.set':
            pop(1)
        elif BINARY.match(op):
            a, b = stack[-2:] if len(stack) >= 2 else (None, None)
            del stack[-2:]
            compare = re.search(r'\.(eq|ne|lt|gt|le|ge)', op)
            for e in (a, b):
                if e and e[0] == 'fp':
                    # the stack check compares the frame pointer; `fp + K` reaches the caller's frame
                    if not compare and not (op == 'i64.add' and b and b[0] == 'const'):
                        abort = True
                else:
                    escape(e, 256)
            stack.append(None)
        elif UNARY.match(op):
            pop(1)
            stack.append(None)
        elif op == 'nop':
            pass
        else:
            raise SystemExit(f'unknown instruction {t!r}')
    if abort:
        STATS["aborted"] += 1
        return body, 0

    def touches(k, w, lo, hi):  # access at K, w bytes covers depths K-w+1 .. K
        return not (k < lo or k - w + 1 > hi)

    by_k = {}
    for a in accesses:
        by_k.setdefault(a[0], []).append(a)
    chosen = {}
    for k, acc in by_k.items():
        w = acc[0][1]
        if any(x[2] == 'other' or x[1] != w for x in acc):
            continue
        if any(touches(k, w, lo, hi) for lo, hi in blocked):
            continue
        if any(k2 != k and any(touches(k, w, k2 - x[1] + 1, k2) for x in a2) for k2, a2 in by_k.items()):
            continue
        chosen[k] = (nlocals + len(chosen), w)
    if not chosen:
        return body, 0
    new = list(body)
    for k, w, kind, op, start, at in accesses:
        if k not in chosen:
            continue
        local, w = chosen[k]
        ind = body[at][:len(body[at]) - len(body[at].lstrip())]
        for j in range(start, start + 4):
            new[j] = None
        if kind == 'load':
            new[at] = f'{ind}local.get {local}'
        else:
            mask = f'{ind}i64.const {(1 << (8 * w)) - 1}\n{ind}i64.and\n' if w < 8 else ''
            new[at] = f'{mask}{ind}local.set {local}'
    return [l for l in new if l is not None], len(chosen)


def wide(body, first):
    """A memory.copy of a constant 9 to 64 bytes becomes loads and stores of 8, 4, 2 and 1 bytes,
    through two new locals (the addresses, as i32)."""
    out, used = [], False
    dst, src = first, first + 1
    for line in body:
        s = line.strip()
        m = re.fullmatch(r'\s*i32\.const (\d+)', out[-1]) if out else None
        if s == 'memory.copy' and m and 8 < int(m.group(1)) <= 64:
            n = int(m.group(1))
            ind = out[-1][:len(out[-1]) - len(out[-1].lstrip())]
            out.pop()
            # the addresses are i32; keep them in i64 locals, as the rest
            out += [f'{ind}i64.extend_i32_u', f'{ind}local.set {src}',
                    f'{ind}i64.extend_i32_u', f'{ind}local.set {dst}']
            at = 0
            for w, ld, st in ((8, 'i64.load', 'i64.store'), (4, 'i64.load32_u', 'i64.store32'),
                              (2, 'i64.load16_u', 'i64.store16'), (1, 'i64.load8_u', 'i64.store8')):
                while n - at >= w:
                    out += [f'{ind}local.get {dst}', f'{ind}i32.wrap_i64', f'{ind}local.get {src}',
                            f'{ind}i32.wrap_i64', f'{ind}{ld} offset={at} align=1',
                            f'{ind}{st} offset={at} align=1']
                    at += w
            used = True
        else:
            out.append(line)
    return out, 2 if used else 0


def parens(line):
    line = re.sub(r'\(;.*?;\)', '', line).split(';;')[0]
    return line.count('(') - line.count(')')


if 'copies' in passes or 'locals' in passes:
    text = copies(text)
if 'locals' in passes:
    out, i, total = [], 0, 0
    while i < len(text):
        line = text[i]
        m = re.match(r'\s*\(func \(;(\d+);\) \(type (\d+)\)', line)
        if not m:
            out.append(line)
            i += 1
            continue
        nparams = types[int(m.group(2))][0]
        depth = parens(line)
        if depth == 0:  # an empty body
            out.append(line)
            i += 1
            continue
        head = [line]
        i += 1
        nloc = 0
        while re.match(r'\s*\(local ', text[i]):
            nloc += len(text[i].strip()[len('(local '):-1].split())
            head.append(text[i])
            i += 1
        body = []
        # the body runs to the line that closes the function
        while True:
            body.append(text[i])
            depth += parens(text[i])
            if depth == 0:
                break
            i += 1
        i += 1
        last = body[-1]
        tail = ''
        # wasm2wat closes the function on its last instruction's line: `unreachable)`
        stripped = last.rstrip()
        cut = len(stripped) - 1
        body[-1], tail = stripped[:cut], stripped[cut:]
        newbody, added = promote(body, nparams + nloc)
        total += added
        if 'wide' in passes:
            newbody, more = wide(newbody, nparams + nloc + added)
            added += more
        if added:
            ind = head[0][:len(head[0]) - len(head[0].lstrip())] + '  '
            head.append(f'{ind}(local' + ' i64' * added + ')')
        newbody[-1] = newbody[-1] + tail
        out.extend(head)
        out.extend(newbody)
    text = out
    print(f"promoted {total} slots to locals; {STATS['aborted']} functions left alone", file=sys.stderr)
open(sys.argv[3], 'w').write('\n'.join(text))
