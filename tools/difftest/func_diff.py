#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Function-level differential test: run REAL lifted functions from this game's code against Unicorn.

The instruction-level oracle (oracle/difftest) compares one instruction at a time. It cannot see how instructions
interact inside a function: flags carried across a branch, a shift whose amount comes from an earlier result, a
conditional select that depends on a compare three instructions back. This harness closes that gap for the simplest
and largest slice we can test without a full guest environment: leaf functions that are straight-line, touch no guest
memory and no vector register. For those the only inputs are the 31 general registers, SP and NZCV, and the only
outputs are the same - so both sides can start from one state and be compared exactly.

Lifted side: the function bodies are EXTRACTED VERBATIM from the lift output (xc2/build/<ver>/lift/<module>/c_*.cpp),
so what runs is the code that ships, not a re-lift. They are compiled with func_host.cpp, which supplies the runtime
symbols the lifted code calls and runs each case under SEH.

Reference side: Unicorn (Cortex-A57) with the module image mapped at its guest base, the same registers, PC = entry,
LR = a sentinel the emulator stops at.

    python func_diff.py --n 20                 # the pilot slice
    python func_diff.py --n 500 --seed 1       # the larger sample
    python func_diff.py --n 20 --keep-going    # keep the generated tree for inspection

A case where BOTH sides fault is reported as SKIP, not as a failure: an unmapped read is a host access violation on one
side and a UcError on the other, so "both faulted" is the only fair reading.
"""
import argparse
import json
import os
import random
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
NX = os.path.join(REPO, 'third_party', 'nxrecomp', 'recomp')
sys.path.insert(0, NX)

from nxrecomp.image import Image                       # noqa: E402

BASES = {'main': 0x7100000000, 'sdk': 0x7500000000, 'subsdk0': 0x7600000000, 'subsdk1': 0x7640000000,
         'subsdk2': 0x7680000000, 'subsdk3': 0x76C0000000, 'rtld': 0x7700000000}
SENTINEL = 0x7107FFF000            # LR: the emulator stops when PC reaches it; never executed
BUDGET = 200000                    # instructions per case before we call it a runaway

IN_REC = struct.Struct('<Q 31Q Q 512s I')          # 780 bytes, must match func_host.cpp
OUT_REC = struct.Struct('<I 31Q Q 512s I')         # 776 bytes

# What makes a function testable with no guest memory at all: it calls nothing, jumps nowhere but forward, and never
# touches guest memory or a vector register. Anything else needs an environment we do not have yet.
CALL_RE = re.compile(r'\bf_[0-9a-f]+\(c\)|call_indirect\(|host_import\(|guest_|nx_site_|nx_hook_|fps_c')
MEM_RE = re.compile(r'\b(rd8|rd16|rd32|rd64|rdv|wr8|wr16|wr32|wr64|wrv|stx8|stx16|stx32|stx64|stx128|ldxr|ldxp128|stxp)\b')
VEC_RE = re.compile(r'c->v\[')


def census(lift_dir):
    """-> [(file, addr, start_line, end_line, statements)] for the testable pool."""
    out = []
    files = sorted(f for f in os.listdir(lift_dir) if f.endswith('.cpp'))
    for name in files:
        path = os.path.join(lift_dir, name)
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
        starts = [i for i, l in enumerate(lines) if l.startswith('void f_') or l.startswith('NX_OPTNONE void f_')]
        for k, i in enumerate(starts):
            end = starts[k + 1] if k + 1 < len(starts) else len(lines)
            body = lines[i:end]
            text = ''.join(body)
            m = re.search(r'void (f_[0-9a-f]+)\(Ctx \*__restrict c\)', body[0])
            if not m:
                continue
            if CALL_RE.search(text) or MEM_RE.search(text) or VEC_RE.search(text):
                continue
            if 'goto ' in text or 'switch (' in text or 'while (' in text:
                continue
            stmts = sum(1 for l in body if l.strip().endswith(';') and not l.strip().startswith('c->fn =') and l.strip() != 'return;')
            if stmts < 2:
                continue
            # the body must end with its own closing brace on a line of its own
            last = max(j for j, l in enumerate(body) if l.rstrip('\r\n') == '}')
            out.append((name, int(m.group(1)[2:], 16), i, i + last + 1, stmts))
    return out


def sample(pool, n, seed):
    """Stratified by size, so a pool of three-statement getters does not make the pass rate look better than it is."""
    rng = random.Random(seed)
    bands = [(2, 6), (7, 20), (21, 10 ** 9)]
    per = max(1, n // len(bands))
    picked = []
    for lo, hi in bands:
        cand = [p for p in pool if lo <= p[4] <= hi]
        rng.shuffle(cand)
        picked += cand[:per]
    if len(picked) < n:                                   # top up from the whole pool
        rest = [p for p in pool if p not in picked]
        rng.shuffle(rest)
        picked += rest[:n - len(picked)]
    return picked[:n]


def extract(lift_dir, entries):
    """Verbatim function bodies + the {addr, fn} table."""
    parts, table = [], []
    for name, addr, a, b, _ in entries:
        with open(os.path.join(lift_dir, name), 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
        body = ''.join(lines[a:b])
        if not body.rstrip().endswith('}'):
            raise RuntimeError('could not slice %s from %s' % (hex(addr), name))
        parts.append('// from lift/%s\n%s' % (name, body))
        table.append('  { 0x%xULL, f_%x },' % (addr, addr))
    return '\n'.join(parts), '\n'.join(table)


def build(gen_cpp, exe, nx_env):
    cmd = ['clang-cl', '/nologo', '/std:c++20', '/O2', '/MT', '/EHsc', '/W3', '/DNOMINMAX',
           '/I' + os.path.join(NX, 'include'), gen_cpp, os.path.join(HERE, 'func_host.cpp'), '/Fe:' + exe]
    r = subprocess.run(['cmd', '/c', nx_env] + cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exefs', default=os.path.join(REPO, 'xc2', 'game', 'xc2ns301'))
    ap.add_argument('--lift', default=os.path.join(REPO, 'xc2', 'build', '301', 'lift', 'main'))
    ap.add_argument('--module', default='main')
    ap.add_argument('--n', type=int, default=20)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--work', default=os.path.join(REPO, 'work', 'difftest-func'))
    ap.add_argument('--nx-env', default=os.path.join(NX, 'scripts', 'nx_env.cmd'))
    ap.add_argument('--keep-going', action='store_true')
    ap.add_argument('--json-out', default='')
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)

    print('censusing %s ...' % a.lift)
    pool = census(a.lift)
    print('  testable pool: %d functions (leaf, straight-line, no guest memory, no vector register)' % len(pool))
    entries = sample(pool, a.n, a.seed)
    print('  sampled %d: %s' % (len(entries), ', '.join('f_%x' % e[1] for e in entries[:6]) + (' ...' if len(entries) > 6 else '')))

    body, table = extract(a.lift, entries)
    gen = os.path.join(a.work, 'gen_func.cpp')
    with open(gen, 'w', encoding='utf-8') as f:
        f.write('// generated by func_diff.py\n#include <nxrecomp/cxx.h>\n\n')
        f.write(body)
        f.write('\nextern "C" const FnEntry funcs[] = {\n%s\n};\nextern "C" const int func_count = %d;\n' % (table, len(entries)))
    exe = os.path.join(a.work, 'func_host.exe')
    print('compiling ...')
    build(gen, exe, a.nx_env)

    # ---- states: the same bytes for both sides ---------------------------------------------------------------
    rng = random.Random(a.seed * 7919 + 17)
    states, recs = [], []
    for _name, addr, _a, _b, _s in entries:
        x = [rng.getrandbits(64) for _ in range(31)]
        x[30] = SENTINEL                      # LR: the return address both sides must see
        sp = 0x7107FFE000 + (rng.getrandbits(12) & ~0xf)
        v = b''.join(struct.pack('<I', rng.getrandbits(32)) for _ in range(128))
        nzcv = rng.getrandbits(4)
        states.append((addr, x, sp, v, nzcv))
        recs.append(IN_REC.pack(addr, *x, sp, v, nzcv))
    inp = os.path.join(a.work, 'in.bin')
    outp = os.path.join(a.work, 'out.bin')
    with open(inp, 'wb') as f:
        f.write(b''.join(recs))
    r = subprocess.run([exe, inp, outp], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit('func_host failed: %s %s' % (r.stdout[-2000:], r.stderr[-2000:]))
    with open(outp, 'rb') as f:
        raw = f.read()
    def unpack_out(i):
        r = OUT_REC.unpack_from(raw, i * OUT_REC.size)      # struct returns one flat tuple
        return r[0], list(r[1:32]), r[32], r[33], r[34]
    host = [unpack_out(i) for i in range(len(states))]

    # ---- reference side --------------------------------------------------------------------------------------
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UcError
    from unicorn import arm64_const as A

    with open(os.path.join(a.exefs, a.module), 'rb') as f:
        img = Image.from_nso(f.read(), BASES[a.module], name=a.module)

    def xreg(i):
        return getattr(A, 'UC_ARM64_REG_X%d' % i) if i < 29 else getattr(A, 'UC_ARM64_REG_X29' if i == 29 else 'UC_ARM64_REG_X30')

    nzcv_reg = getattr(A, 'UC_ARM64_REG_NZCV', None)
    if nzcv_reg is None:
        raise SystemExit('this unicorn has no UC_ARM64_REG_NZCV')

    results = []
    for idx, (addr, x, sp, v, nzcv) in enumerate(states):
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        try:
            uc.ctl_set_cpu_model(getattr(A, 'UC_CPU_ARM64_A57'))
        except Exception:
            pass
        size = (len(img.mem) + 0xFFF) & ~0xFFF
        uc.mem_map(img.base, size)
        uc.mem_write(img.base, bytes(img.mem))
        for i in range(31):
            uc.reg_write(xreg(i), x[i])
        uc.reg_write(A.UC_ARM64_REG_SP, sp)
        for i in range(32):
            uc.reg_write(getattr(A, 'UC_ARM64_REG_Q%d' % i), int.from_bytes(v[i * 16:(i + 1) * 16], 'little'))
        uc.reg_write(nzcv_reg, nzcv << 28)          # PSTATE.NZCV is bits 31..28 of the flag register
        uc.reg_write(xreg(30), SENTINEL)
        st = 0
        try:
            uc.emu_start(addr, SENTINEL, count=BUDGET)
        except UcError:
            st = 1
        if st == 0:
            rx = [uc.reg_read(xreg(i)) for i in range(31)]
            rsp = uc.reg_read(A.UC_ARM64_REG_SP)
            rv = b''.join(int(uc.reg_read(getattr(A, 'UC_ARM64_REG_Q%d' % i))).to_bytes(16, 'little') for i in range(32))
            rn = (uc.reg_read(nzcv_reg) >> 28) & 0xf
        else:
            rx, rsp, rv, rn = None, None, None, None
        results.append((st, rx, rsp, rv, rn))

    # ---- compare ---------------------------------------------------------------------------------------------
    same = skip = diff = 0
    fails = []
    for idx, (_name, addr, _a, _b, stmts) in enumerate(entries):
        hs, hx, hsp, hv, hn = host[idx]
        rs, rx, rsp, rv, rn = results[idx]
        if hs == 1 and rs == 1:
            skip += 1
            continue
        if hs != rs:
            diff += 1
            fails.append((addr, stmts, 'one side faulted: lifted=%d reference=%d' % (hs, rs)))
            continue
        bad = []
        for i in range(31):
            if hx[i] != rx[i]:
                bad.append('x%d lifted=%016x reference=%016x' % (i, hx[i], rx[i]))
        if hsp != rsp:
            bad.append('sp lifted=%016x reference=%016x' % (hsp, rsp))
        if bytes(hv) != bytes(rv):
            bad.append('v registers differ')
        if (hn & 0xf) != (rn & 0xf):
            bad.append('nzcv lifted=%x reference=%x' % (hn & 0xf, rn & 0xf))
        if bad:
            diff += 1
            fails.append((addr, stmts, '; '.join(bad[:4])))
        else:
            same += 1

    total = len(entries)
    print('')
    print('functions: %d   identical: %d   different: %d   skipped (both faulted): %d' % (total, same, diff, skip))
    for addr, stmts, why in fails[:20]:
        print('  DIFF f_%x (%d stmts): %s' % (addr, stmts, why))
    if a.json_out:
        with open(a.json_out, 'w') as f:
            json.dump({'total': total, 'identical': same, 'different': diff, 'skipped': skip,
                       'pool': len(pool), 'seed': a.seed,
                       'failures': [{'addr': hex(ad), 'stmts': s, 'why': w} for ad, s, w in fails]}, f, indent=1)
    return 1 if diff else 0


if __name__ == '__main__':
    sys.exit(main())
