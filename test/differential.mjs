// Runs random programs in the AnTT model and in Node's engine, and compares what they leave.
//   node differential.mjs FIRST_SEED MODULES
// Both run the same bytes: the model's own encoder makes them.
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';

const [first, count] = process.argv.slice(2).map(Number);
const antt = process.env.ANTT ?? `${homedir()}/Code/ext/rattle/rattle/build/cargo/release/antt`;
const root = new URL('..', import.meta.url).pathname;
const CALLS = 6;

let state;
const random = (n) => { // mulberry32
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) % n;
};
const pick = (xs) => xs[random(xs.length)];
const chance = (percent) => random(100) < percent;
const wide = () => (BigInt(random(2 ** 32)) << 32n) | BigInt(random(2 ** 32));
const bits = (ty) => (ty === 'i32' ? 32n : 64n);
const number = (ty) => {
  const w = bits(ty);
  const top = 1n << w;
  const n = pick([
    () => BigInt(random(20)), () => top - 1n - BigInt(random(20)), () => top / 2n - BigInt(random(3)),
    () => top / 2n + BigInt(random(3)), () => wide() % top, () => 1n << BigInt(random(Number(w))),
    () => 0xffffffffn - BigInt(random(2)),
  ])();
  return n % top;
};
const TY = ['i32', 'i64'];
const WORDS = [0, 8, 16, 24, 32, 40, 48, 56, 64, 72, 65520, 65528];

function generate(seed) {
  state = seed * 7919 + 13;
  const globals = Array.from({ length: 3 }, () => { const ty = pick(TY); return [ty, number(ty)]; });
  const functions = [];
  const signature = () => ({
    parameters: Array.from({ length: random(4) }, () => pick(TY)),
    result: chance(80) ? pick(TY) : null,
  });
  const total = 3 + random(3);
  const types = Array.from({ length: total }, signature);
  const table = Array.from({ length: 6 }, () => (chance(80) ? random(total) : null));

  for (let x = 0; x < total; x++) {
    const type = types[x];
    const locals = Array.from({ length: 3 }, () => pick(TY));
    const COUNTERS = 3;
    const all = [...type.parameters, ...locals];
    const counter = all.length;
    let counters = 0;
    let budget = 90;
    const used = [];
    const op = (s) => { used.push(/^(unary|binary|compare|load|store|extend_i32) /.test(s) ? s.replace(/ \d+$/, '') : s.split(' ')[0]); return s; };
    const of = (ty, pool) => pool.map((t, i) => [t, i]).filter(([t]) => t === ty).map(([, i]) => i);
    const constant = (ty) => [`const (${ty}_of ${number(ty)})`];

    const address = (d) => (chance(88) ? [`const (i32_of ${random(80)})`]
      : chance(75) ? [`const (i32_of ${65536 - random(12)})`] : value('i32', d));
    const offset = () => (chance(98) ? random(12) : pick([65530, 4294967295]));

    // labels: result types of the enclosing labels, innermost first (null: nothing, for a loop)
    const value = (ty, d, labels = []) => {
      budget--;
      if (d <= 0 || budget <= 0) {
        const mine = of(ty, all);
        const shared = of(ty, globals.map(([t]) => t));
        if (mine.length && chance(60)) return [op(`local_get ${pick(mine)}`)];
        if (shared.length && chance(30)) return [op(`global_get ${pick(shared)}`)];
        return constant(ty);
      }
      const v = (t) => value(t, d - 1, labels);
      return pick([
        () => {
          const o = pick(['add', 'sub', 'mul', 'and', 'or', 'xor', 'shl', 'rotl', 'rotr', '(shr signed)',
            '(shr unsigned)', '(div signed)', '(div unsigned)', '(rem signed)', '(rem unsigned)']);
          const safe = /div|rem/.test(o) && chance(85); // mostly not by zero
          if (/div signed|rem signed/.test(o) && chance(12)) {
            return [`const (${ty}_of ${1n << (bits(ty) - 1n)})`, `const (${ty}_of ${(1n << bits(ty)) - 1n})`,
              op(`binary ${ty} ${o}`)];
          }
          return [...v(ty), ...v(ty), ...(safe ? [`const (${ty}_of 1)`, `binary ${ty} or`] : []),
            op(`binary ${ty} ${o}`)];
        },
        () => {
          const o = pick(['add', 'sub', 'mul', 'xor', 'shl', '(shr signed)', '(shr unsigned)']);
          return [...v(ty), ...v(ty), op(`binary ${ty} ${o}`)];
        },
        () => [...v(ty), op(`unary ${ty} ${pick(['clz', 'ctz', 'popcnt'])}`)],
        () => {
          const t = pick(TY);
          const c = pick(['eq', 'ne', ...['lt', 'gt', 'le', 'ge'].flatMap((o) => [`(${o} signed)`, `(${o} unsigned)`])]);
          const flag = chance(80) ? [...v(t), ...v(t), op(`compare ${t} ${c}`)] : [...v(t), op(`eqz ${t}`)];
          return ty === 'i32' ? flag : [...flag, op('extend_i32 unsigned')];
        },
        () => (ty === 'i32' ? [...v('i64'), op('wrap_i64')]
          : [...v('i32'), op(`extend_i32 ${pick(['signed', 'unsigned'])}`)]),
        () => {
          const w = pick(ty === 'i32' ? ['bits8', 'bits16', 'bits32'] : ['bits8', 'bits16', 'bits32', 'bits64']);
          // A load as wide as its type has no sign.
          const s = w === `bits${bits(ty)}` ? 'unsigned' : pick(['signed', 'unsigned']);
          return [...address(d - 1), op(`load ${ty} ${w} ${s} ${offset()}`)];
        },
        () => [...v(ty), ...v(ty), ...v('i32'), op('select')],
        () => {
          const mine = of(ty, all);
          return mine.length ? [...v(ty), op(`local_tee ${pick(mine)}`)] : constant(ty);
        },
        () => (ty === 'i32' ? [op('memory_size')] : constant(ty)),
        () => [op(`block (some ${ty}) ${code([...body(d - 1, [ty, ...labels]), ...value(ty, d - 1, [ty, ...labels])])}`)],
        () => [...v('i32'), op(`if (some ${ty}) ${code(value(ty, d - 1, [ty, ...labels]))} ${code(value(ty, d - 1, [ty, ...labels]))}`)],
        () => {
          const found = types.map((t, i) => [t, i]).filter(([t, i]) => i < x && t.result === ty);
          return found.length ? called(pick(found)[1], d, labels) : constant(ty);
        },
        () => {
          const found = types.map((t, i) => [t, i]).filter(([t, i]) => i < x && t.result === ty);
          return found.length ? indirect(pick(found)[1], d, labels) : constant(ty);
        },
      ])();
    };
    const parameters = (i, d, labels) => types[i].parameters.flatMap((t) => value(t, d - 1, labels));
    const called = (i, d, labels) => [...parameters(i, d, labels), op(`call ${i}`)];
    const indirect = (i, d, labels) => {
      // Entries at or above x would recurse; only a function that is below is called by its entry.
      const at = table.flatMap((t, n) => (t === i ? [n] : []));
      const differs = (t) => t === null || JSON.stringify(types[t]) !== JSON.stringify(types[i]);
      const wrong = table.flatMap((t, n) => (differs(t) ? [n] : []));
      const n = at.length && chance(85) ? pick(at) : wrong.length && chance(70) ? pick(wrong) : 6 + random(3);
      return [...parameters(i, d, labels), `const (i32_of ${n})`, op(`call_indirect ${anttType(types[i])}`)];
    };
    const statement = (d, labels) => {
      budget--;
      const v = (t) => value(t, Math.min(d, 2), labels);
      const exits = labels.flatMap((t, i) => (t === null ? [i] : []));
      return pick([
        () => { const i = random(all.length); return [...v(all[i]), op(`local_set ${i}`)]; },
        () => { const i = random(all.length); return [...v(all[i]), op(`local_set ${i}`)]; },
        () => { const i = random(3); return [...v(globals[i][0]), op(`global_set ${i}`)]; },
        ...Array(3).fill(() => {
          const ty = pick(TY);
          const w = pick(ty === 'i32' ? ['bits8', 'bits16', 'bits32'] : ['bits8', 'bits16', 'bits32', 'bits64']);
          return [...address(1), ...v(ty), op(`store ${ty} ${w} ${offset()}`)];
        }),
        () => [...v(pick(TY)), op('drop')],
        () => [op('nop')],
        () => (d > 0 ? [op(`block none ${code(body(d - 1, [null, ...labels]))}`)] : []),
        () => (d > 0 ? [...v('i32'), op(`if none ${code(body(d - 1, [null, ...labels]))} ${code(body(d - 1, [null, ...labels]))}`)] : []),
        ...Array(2).fill(() => {
          if (d <= 0 || counters >= COUNTERS) return [];
          const c = counter + counters++;
          return [`const (i32_of ${1 + random(5)})`, `local_set ${c}`, op(`loop none ${code([
            ...body(d - 1, ['loop', ...labels]),
            `local_get ${c}`, 'const (i32_of 1)', 'binary i32 sub', `local_tee ${c}`, 'br_if 0'])}`)];
        }),
        () => (exits.length ? [...v('i32'), op(`br_if ${pick(exits)}`)] : []),
        () => (exits.length && chance(50) ? [op(`br ${pick(exits)}`)] : []),
        () => (exits.length ? [...v('i32'), op(`br_table ${list(exits)} ${pick(exits)}`)] : []),
        () => (chance(15) ? [...(type.result ? v(type.result) : []), op('return')] : []),
        () => (chance(3) ? [op('unreachable')] : []),
        () => (chance(30) ? [`const (i32_of ${pick([0, 1, 1, 2, 5, 65536, 4294967295])})`, op('memory_grow'),
          of('i32', all).length ? `local_set ${pick(of('i32', all))}` : 'drop'] : []),
      ])();
    };
    const body = (d, labels) => {
      const out = [];
      for (let n = 1 + random(4); n > 0 && budget > 0; n--) {
        const next = statement(d, labels);
        out.push(...next);
        if (/^(br |return|unreachable)/.test(next.at(-1) ?? '')) break;
      }
      return out;
    };
    // The function's own label takes its result, so statements leave by it only without one.
    const main = [];
    for (let n = 0; n < 5; n++) main.push(...statement(3, [type.result]));
    if (type.result) main.push(...value(type.result, 3, [type.result]));
    functions.push({ type, locals: [...locals, 'i32', 'i32', 'i32'], body: main, used });
  }
  const calls = Array.from({ length: CALLS }, (_, i) => {
    const x = i < total ? total - 1 - i : random(total);
    return { x, arguments: types[x].parameters.map((ty) => [ty, number(ty)]) };
  });
  return { globals, functions, table, calls };
}

const code = (instrs) => `(${[...instrs, 'done'].join(' ⨾ ')})`;
const list = (xs) => `[${xs.length ? ` ${xs.join(', ')} ` : ''}]`;
const anttValue = ([ty, n]) => `${ty}_of ${n}`;
const anttType = (t) => `(record { parameters = ${list(t.parameters)}; results = ${list(t.result ? [t.result] : [])} })`;

function text(cases) {
  const out = [
    'from Prim.Native.Nat use ℕ', 'from Wasm.Observed use module_bytes, observed',
    `from Wasm.Syntax use
    Function, FunctionType, Module, Value, add, and, binary, bits8, bits16, bits32, bits64, block, br, br_if,
    br_table, call, call_indirect, clz, compare, const, ctz, div, done, drop, eq, eqz, extend_i32, ge,
    global_get, global_set, gt, i32, i32_of, i64, i64_of, if, le, load, local_get, local_set, local_tee,
    loop, lt, memory_grow, memory_size, mul, ne, nop, or, popcnt, rem, return, rotl, rotr, select, shl, shr,
    signed, store, sub, unary, unreachable, unsigned, wrap_i64, xor, ◌⨾◌`,
    'from std.List use List, [], ◌∷◌', 'from std.Option use Option, none, some', '',
  ];
  cases.forEach((c, k) => {
    c.functions.forEach((f, i) => out.push(`f${k}_${i} : Function`, `f${k}_${i} = record {
  type = ${anttType(f.type)};
  locals = ${list(f.locals)};
  body = ${code(f.body)};
}`, ''));
    out.push(`m${k} : Module`, `m${k} = record {
  functions = ${list(c.functions.map((_, i) => `f${k}_${i}`))};
  table = ${list(c.table.map((t) => (t === null ? 'none' : `some ${t}`)))};
  max_pages = 4;
}`, '', `g${k} : List Value`, `g${k} = ${list(c.globals.map(anttValue))}`, '');
  });
  const results = cases.flatMap((c, k) => [`module_bytes m${k} 1 g${k}`,
    ...c.calls.map(({ x, arguments: a }) =>
      // The stack has the last argument on top.
      `observed m${k} 1 g${k} ${x} ${list(a.map(anttValue).reverse())} ${list(WORDS)}`)]);
  out.push('pub results : List (List ℕ)', `results = [\n  ${results.join(',\n  ')}\n]`, '');
  return out.join('\n');
}

function engine(bytes, c, { x, arguments: a }) {
  const e = new WebAssembly.Instance(new WebAssembly.Module(new Uint8Array(bytes))).exports;
  const unsigned = ([ty, n]) => BigInt.asUintN(ty === 'i32' ? 32 : 64, BigInt(n));
  let result;
  try {
    result = e[`f${x}`](...a.map(([ty, n]) => (ty === 'i32' ? Number(n) | 0 : n)));
  } catch (error) {
    if (!(error instanceof WebAssembly.RuntimeError)) throw error;
    return ['1', error.message];
  }
  const ty = c.functions[x].type.result;
  const memory = new DataView(e.m.buffer);
  return [[0n, BigInt(e.m.buffer.byteLength / 65536), ...(ty ? [unsigned([ty, result])] : []),
    ...c.globals.map(([t], i) => unsigned([t, e[`g${i}`].value])),
    ...WORDS.map((at) => memory.getBigUint64(at, true))].join(' ')];
}

const cases = Array.from({ length: count }, (_, i) => generate(first + i));
const directory = `${process.env.OUT ?? `${root}out`}/random${first}`;
mkdirSync(`${directory}/src`, { recursive: true });
const project = { name: 'WasmTest', mounts: { native: `${homedir()}/Code/ext/rattle/antt/lib/native`,
  std: `${homedir()}/Code/ext/rattle/antt/lib`, Wasm: process.env.MODEL ?? `${root}model` }, 'native-extensions': ['nat'] };
writeFileSync(`${directory}/antt-project.json`, JSON.stringify(project));
writeFileSync(`${directory}/src/Lib.antt`, text(cases));
const printed = execFileSync(antt, ['nf', '--whole', '--memory-limit', '3GiB', 'src/Lib.antt', 'results'], {
  cwd: directory, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'inherit'],
  env: { ...process.env, ANTT_CACHE_DIR: `${root}.cache` } });
writeFileSync(`${directory}/printed`, printed);
const lists = [...printed.matchAll(/\((\d[\d\s∷]*)∷ \[\]\)/g)].map((m) => m[1].match(/\d+/g));
if (lists.length !== count * (CALLS + 1)) throw new Error(`${lists.length} lists`);

const endings = {}, used = {};
let failures = 0;
cases.forEach((c, k) => {
  const [bytes, ...seen] = lists.slice(k * (CALLS + 1), (k + 1) * (CALLS + 1));
  c.functions.forEach((f) => f.used.forEach((o) => { used[o] = (used[o] ?? 0) + 1; }));
  c.calls.forEach((call, i) => {
    let expected;
    try { expected = engine(bytes.map(Number), c, call); } catch (error) { expected = [`${error}`]; }
    const model = seen[i].join(' ');
    const ending = expected[1] ?? 'finished';
    endings[ending] = (endings[ending] ?? 0) + 1;
    if (model !== expected[0]) {
      failures++;
      if (failures < 4) console.log(`seed ${first + k} call ${i} of f${call.x}\n  model  ${model}\n  engine ${expected}`);
    }
  });
});
console.log(JSON.stringify({ seeds: [first, first + count - 1], calls: count * CALLS, failures, endings, kinds: Object.keys(used).length, used }));
process.exitCode = failures ? 1 : 0;
