// SPDX-License-Identifier: GPL-3.0-or-later
// Host half of the FUNCTION-level differential test: runs real lifted functions from this game's own code and prints
// their final state, so func_diff.py can compare it with Unicorn running the same guest function.
//
//   func_host.exe <in.bin> <out.bin>
//
// Each input record is one case (packed, little endian, 780 bytes):
//   uint64 addr | uint64 x[31] | uint64 sp | uint8 v[32][16] | uint32 nzcv
// Each output record (776 bytes): uint32 status | uint64 x[31] | uint64 sp | uint8 v[32][16] | uint32 nzcv
// status: 0 the function returned, 1 it faulted (the caller treats "both sides faulted" as a skip).
//
// The functions come from the lift output itself (func_diff.py extracts them verbatim from c_XXXX.cpp), so what runs here
// is the code that ships, not a re-lift.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include <nxrecomp/cxx.h>

extern "C" {
extern const FnEntry funcs[];
extern const int func_count;
}

// ---- runtime-provided symbols the lifted code calls (same set oracle/difftest/host.cpp stubs) ----------------------
extern "C" {
void call_indirect(Ctx *c, uint64_t a) { (void)c; (void)a; }
void host_import(Ctx *c, uint32_t s) { (void)c; (void)s; }
void guest_trap(const char *what, uint64_t addr) { (void)what; (void)addr; }
void guest_unimpl(uint64_t pc, uint32_t insn, const char *what) { (void)pc; (void)insn; (void)what; }
void guest_svc(Ctx *c, uint32_t n) { (void)c; (void)n; }
uint64_t guest_mrs(Ctx *c, uint32_t r) { (void)c; (void)r; return 0; }
void guest_msr(Ctx *c, uint32_t r, uint64_t v) { (void)c; (void)r; (void)v; }
void stx_diag(Ctx *c, uint64_t a, uint64_t e, uint64_t s, uint64_t v, int b) { (void)c; (void)a; (void)e; (void)s; (void)v; (void)b; }
void nx_catch_call(Ctx *c, void (*body)(Ctx *, uint64_t)) { body(c, 0); }
}

#pragma pack(push, 1)
struct InRec { uint64_t addr; uint64_t x[31]; uint64_t sp; uint8_t v[32][16]; uint32_t nzcv; };
struct OutRec { uint32_t status; uint64_t x[31]; uint64_t sp; uint8_t v[32][16]; uint32_t nzcv; };
#pragma pack(pop)

static int run_one(const InRec *in, OutRec *out) {
    Ctx c;
    memset(&c, 0, sizeof c);
    for (int i = 0; i < 31; i++) c.x[i] = in->x[i];
    c.x[31] = in->sp;
    memcpy(c.v, in->v, sizeof c.v);
    c.N = (in->nzcv >> 3) & 1;
    c.Z = (in->nzcv >> 2) & 1;
    c.C = (in->nzcv >> 1) & 1;
    c.V = in->nzcv & 1;
    c.ex_addr = ~0ull;
    void (*fn)(Ctx *) = nullptr;
    for (int i = 0; i < func_count; i++)
        if (funcs[i].addr == in->addr) { fn = funcs[i].fn; break; }
    if (!fn) return 2;
    __try {
        fn(&c);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 1;
    }
    for (int i = 0; i < 31; i++) out->x[i] = c.x[i];
    out->sp = c.x[31];
    memcpy(out->v, c.v, sizeof out->v);
    out->nzcv = ((uint32_t)c.N << 3) | ((uint32_t)c.Z << 2) | ((uint32_t)c.C << 1) | (uint32_t)c.V;
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: func_host.exe <in.bin> <out.bin>\n"); return 2; }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "cannot open %s\n", argv[1]); return 2; }
    fseek(f, 0, SEEK_END);
    const long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size <= 0 || size % (long)sizeof(InRec)) { fprintf(stderr, "bad input size %ld\n", size); return 2; }
    const int n = (int)(size / (long)sizeof(InRec));
    InRec *in = (InRec *)malloc((size_t)size);
    if (!in || fread(in, sizeof(InRec), (size_t)n, f) != (size_t)n) { fprintf(stderr, "short read\n"); return 2; }
    fclose(f);
    OutRec *out = (OutRec *)calloc((size_t)n, sizeof(OutRec));
    if (!out) return 2;
    for (int i = 0; i < n; i++) out[i].status = (uint32_t)run_one(&in[i], &out[i]);
    FILE *g = fopen(argv[2], "wb");
    if (!g) { fprintf(stderr, "cannot write %s\n", argv[2]); return 2; }
    fwrite(out, sizeof(OutRec), (size_t)n, g);
    fclose(g);
    printf("%d cases\n", n);
    return 0;
}
