param([string]$Name = "jepa-pure.exe")
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!(Test-Path '.compiler/ziglang/zig.exe')) {
        py -3.12 -m pip install --target .compiler ziglang==0.14.1
        if ($LASTEXITCODE) { throw 'Compiler installation failed' }
    }
    .compiler/ziglang/zig.exe c++ -std=c++17 -O3 -DNDEBUG -march=haswell -ffp-contract=fast -fno-math-errno -fno-trapping-math -s pure.cpp -o $Name
    if ($LASTEXITCODE) { throw 'Build failed' }
} finally { Pop-Location }
