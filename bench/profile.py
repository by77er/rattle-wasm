#!/usr/bin/env python3
"""profile.py PROFILE.json: the functions where a Wasmtime guest profile (--profile=guest) spent its
samples: self time, and time with callees, by function."""
import collections, json, sys
p = json.load(open(sys.argv[1]))
for t in p['threads']:
    strings = t['stringArray'] if 'stringArray' in t else p['shared']['stringArray']
    funcs, frames, stacks = t['funcTable'], t['frameTable'], t['stackTable']
    name = lambda fr: strings[funcs['name'][frames['func'][fr]]]
    own, total = collections.Counter(), collections.Counter()
    n = 0
    for s in t['samples']['stack']:
        if s is None:
            continue
        n += 1
        own[name(stacks['frame'][s])] += 1
        seen = set()
        while s is not None:
            f = name(stacks['frame'][s])
            if f not in seen:
                total[f] += 1
                seen.add(f)
            s = stacks['prefix'][s]
    print(f'{n} samples')
    for f, c in own.most_common(12):
        print(f'self {100 * c / n:5.1f}%  with callees {100 * total[f] / n:5.1f}%  {f}')
