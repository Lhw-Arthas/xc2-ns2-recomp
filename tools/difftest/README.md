# The differential oracle, wired to this game

`third_party/nxrecomp/recomp/oracle/difftest` compares the lifter's C++ against a Unicorn AArch64 reference over a
corpus of instruction shapes: for every case both sides start from the same pseudo-random `Ctx` and the same memory,
and the result (x0..x30, SP, v0..v31 bit-exact, NZCV, TPIDR/TPIDRRO, FPCR, a 0x13000-byte memory window) is compared.

Its corpus generator says in its own header that upstream sampled that corpus **from the game's binary**, and that
this project could not, because at the time there was no binary:

> smo-recomp sampled its corpus from the game's binary; there is no binary yet, so this enumerates the encoding space
> instead  --  `gen_corpus.py:4-5`

We have the binary now (the operator's own dump). `harvest_corpus.py` samples the corpus from it, so the oracle runs
on the encodings this game actually contains instead of on the encoding space.

Nothing under `oracle/` is modified: that directory is locked (`oracle/LOCKED`, `oracle/SHA256SUMS`), and
`difftest.py --corpus <path>` already takes the corpus as an argument.

## Run it

```powershell
. E:/Tools/dev/env.ps1                                              # cmake, ninja, clang-cl, uv
pwsh -File tools/difftest/run-difftest.ps1                          # sample from the dump, then gen/build/check
pwsh -File tools/difftest/run-difftest.ps1 -Corpus synthetic        # the synthetic corpus, as a control
pwsh -File tools/difftest/run-difftest.ps1 -Stage gen               # one stage only
```

Everything it writes goes under `work/difftest/` (private, never committed): the venv, the corpus, the build tree,
`tests.json`, `coverage.json`, `bad.json`.

To read one case's registers: `python difftest.py show <index> --work work/difftest`.

## Machine-local prerequisites

Both live in `third_party/nxrecomp`, which `.gitignore` keeps out of this repository, so they are machine setup
rather than a change to the project:

1. `recomp/scripts/nx_env.cmd` does not exist in a bare nxrecomp checkout, and `difftest.py` runs every build step as
   `cmd /c scripts/nx_env.cmd <cmd...>`. Without it the oracle cannot build at all. It must activate the toolchain and
   then `exit /b %ERRORLEVEL%` (no `setlocal`, which swallows the child's exit code and makes a failed configure look
   like a successful one).
2. `recomp/cmake/clang-cl.cmake` hard-codes `C:/Program Files/LLVM/bin`. On a machine that keeps LLVM elsewhere, point
   it at the real directory, or make it read `NX_LLVM_BIN`.
3. Python needs `capstone`, `unicorn==2.1.4` (the version the oracle targets) and `lz4` (the NSO reader).
   `run-difftest.ps1` creates the venv and installs them.

## Scope: what the corpus leaves out, and why

`harvest_corpus.py` applies the oracle's own declared scope (`gen_corpus.py`'s `CONTROL`, `SYSTEM`, `SVE_RE`, plus
pointer authentication): control transfers are covered by the end-to-end oracle, system instructions by hand-written
cases, and PAC/SVE are not instructions of the console CPU. The report file records how many shapes each reason
removed, so nothing disappears silently.

## Result on this game (2026-11-29)

| | |
|---|---|
| modules sampled | main, sdk, subsdk0-3, rtld (24.7 MiB of `.text`, 6.47M instructions) |
| distinct words | 989,746 |
| shapes in scope | 1,951 |
| shapes the synthetic corpus already had | 1,925 |
| **shapes the synthetic corpus did not have** | **26** |
| shapes the synthetic corpus has that this game never contains | 9,678 |
| cases generated | 137,166 |
| **identical** | **137,000** |
| different | 166 |

The 166 are all `reference fault: Unhandled CPU exception` - the Unicorn A57 reference cannot execute the
instruction, so there is no reference answer to agree with. They fall in three families, and the first two are in the
game's own code:

| family | cases | note |
|---|---|---|
| `fneg v.8h, v.8h` | 126 | FP16 arithmetic; `gen_corpus.py` declares it out of scope for a Cortex-A57 (ARMv8.0) |
| `ldapr` / `ldaprb` | 38 | ARMv8.3 RCpc acquire loads; also outside the declared A57 scope, and not in the LSE set |
| `stg x, [x]` | 2 | ARMv8.5 MTE tag store; almost certainly data inside `.text`, not executed code |

So: **on the instructions this game actually contains, the lifted C++ reproduces the A57 reference bit-exactly in
137,000 of 137,166 cases, and every one of the 166 exceptions is a limit of the reference model rather than a
disagreement.** Two of those families (FP16, RCpc) are instructions the game contains and the oracle cannot check;
covering them needs a newer Unicorn CPU model or another reference.

## Function level

The instruction corpus cannot see how instructions interact inside a function: a flag carried across a branch, a
shift whose amount came from an earlier result, a conditional select that depends on a compare three instructions
back. `func_diff.py` closes that for the simplest slice: **leaf functions that are straight-line, touch no guest
memory and no vector register**. For those the only inputs are x0..x30, SP and NZCV, and the only outputs are the
same, so both sides can start from one state and be compared exactly.

```
python tools/difftest/func_diff.py --n 20            # the pilot slice
python tools/difftest/func_diff.py --n 500 --seed 2  # the larger sample
```

It extracts the selected function bodies **verbatim from the lift output** (`c_*.cpp`), so what runs is the code that
ships rather than a re-lift, compiles them with `func_host.cpp` (which supplies the runtime symbols the lifted code
calls and runs each case under SEH), and drives Unicorn with the module image mapped at its guest base, the same
registers, PC = entry and LR = a sentinel the emulator stops at.

A case where **both** sides fault is reported as SKIP, not as a failure: an unmapped read is a host access violation
on one side and a `UcError` on the other, so "both faulted" is the only fair reading.

| sample | pool | identical | different | skipped |
|---|---|---|---|---|
| `--n 20` (seed 1) | 768 | **20** | 0 | 0 |
| `--n 500` (seed 2) | 768 | **499** | 0 | 1 |

The pool is what `func_diff.py`'s census finds in `main` under the strict rule above: 768 of the module's 48,972
functions (1.6%). **That is the whole claim this makes**: on those 768 the lifter's C++ agrees with the reference
bit for bit. It says nothing about the other 98.4%, and nothing about functions that call, branch or touch memory.

## What this does not do

Neither half covers functions that call other functions (37,452 of 48,972), functions with control flow, guest memory
access, vector registers, TLS, or anything that reaches an SVC or an import. FPCR/FPSR are not modelled
(`docs/GAPS.md`), so FPSR is not compared. Extending the pool is the next step, and it needs an environment: mapped
memory for the addresses the function touches, a stubbed import table, and "both sides faulted" handling for every
new class.
