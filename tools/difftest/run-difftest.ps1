# SPDX-License-Identifier: GPL-3.0-or-later
# The differential oracle, wired to this game's own code.
#
#   pwsh -File tools/difftest/run-difftest.ps1                     # sample from the dump, then gen/build/check
#   pwsh -File tools/difftest/run-difftest.ps1 -Corpus synthetic   # the oracle's own synthetic corpus (baseline)
#   pwsh -File tools/difftest/run-difftest.ps1 -Stage gen          # one stage only
#
# Why: third_party/nxrecomp/recomp/oracle/difftest compares the lifter's C++ against a Unicorn AArch64 reference over
# a corpus of instruction shapes, and gen_corpus.py says in its own header that upstream sampled that corpus from the
# game's binary while we could not ("there is no binary yet"). We can now; harvest_corpus.py does it. Nothing under
# oracle/ is modified - it is locked (oracle/LOCKED) and --corpus is a command-line argument.
#
# Machine-local prerequisites (both live in third_party/nxrecomp, which .gitignore keeps out of the repository; see
# tools/difftest/README.md): recomp/scripts/nx_env.cmd must exist, and recomp/cmake/clang-cl.cmake must point at the
# LLVM that is actually installed.
param(
    [ValidateSet("xc2", "synthetic")] [string]$Corpus = "xc2",
    [ValidateSet("gen", "build", "check", "all")] [string]$Stage = "all",
    [string]$Work = "",
    [switch]$Reharvest,
    [int]$States = 2,
    [string]$Filter = ""
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$nx = Join-Path $repo "third_party/nxrecomp/recomp"
$oracle = Join-Path $nx "oracle/difftest"
if (-not $Work) { $Work = Join-Path $repo "work/difftest" }
$Work = [System.IO.Path]::GetFullPath($Work)
$venv = Join-Path $Work "venv"
$py = Join-Path $venv "Scripts/python.exe"

if (-not (Test-Path -LiteralPath $py)) {
    Write-Host "== creating the venv at $venv"
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    & uv venv $venv
    if ($LASTEXITCODE -ne 0) { throw "uv venv failed (dot-source E:/Tools/dev/env.ps1 first)" }
}
$have = & $py -c "import capstone, unicorn, lz4; print(1)" 2>$null
if ($have -ne "1") {
    Write-Host "== installing capstone, unicorn==2.1.4, lz4"
    & uv pip install --python $py "capstone" "unicorn==2.1.4" "lz4"
    if ($LASTEXITCODE -ne 0) { throw "uv pip install failed" }
}

$corpusFile = Join-Path $Work ("corpus-" + $Corpus + ".json")
if ($Corpus -eq "xc2") {
    if ($Reharvest -or -not (Test-Path -LiteralPath $corpusFile)) {
        Write-Host "== sampling the corpus from the dump"
        & $py (Join-Path $PSScriptRoot "harvest_corpus.py") --out $corpusFile
        if ($LASTEXITCODE -ne 0) { throw "harvest failed" }
    }
} else {
    $corpusFile = Join-Path $oracle "corpus.json"
}

Push-Location $oracle
try {
    $common = @("--corpus", $corpusFile, "--work", $Work, "--states", $States)
    if ($Filter) { $common += @("--filter", $Filter) }
    foreach ($s in @("gen", "build", "check")) {
        if ($Stage -ne "all" -and $Stage -ne $s) { continue }
        Write-Host ("== " + $s)
        & $py "difftest.py" $s @common
        if ($LASTEXITCODE -ne 0) { throw ("difftest.py " + $s + " failed, exit " + $LASTEXITCODE) }
    }
} finally { Pop-Location }
Write-Host ""
Write-Host ("work:   " + $Work)
Write-Host ("corpus: " + $corpusFile)
