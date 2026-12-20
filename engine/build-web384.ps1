# Build the 384-activation tuned Arena player independently of the historical workers.
[CmdletBinding()]
param([string]$Model = (Join-Path $PSScriptRoot '../models/named/dozen384.nnue'))
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path -LiteralPath $Model).Path
if ((Get-Item -LiteralPath $source).Length -ne 604452) { throw "Expected a 384 evaluator in $source" }
Push-Location $PSScriptRoot
try {
    $compiler = '.compiler/ziglang/zig.exe'
    if (!(Test-Path -LiteralPath $compiler)) {
        py -3.12 -m pip install --target .compiler ziglang==0.14.1
        if ($LASTEXITCODE) { throw 'Compiler installation failed' }
    }
    $dest = '../public/engine'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $opts = @('-target','wasm32-wasi','-mexec-model=reactor','-std=c++17','-O3','-DNDEBUG',
        '-fno-exceptions','-DCHESS_NO_EXCEPTIONS','-DJEPA_WIDTH384','-msimd128','-s',
        '-Wl,--export=setup','-Wl,--export=inputBuffer','-Wl,--export=think')
    & $compiler c++ @opts web.cpp -o "$dest/JEPAfish-384.wasm"
    if ($LASTEXITCODE) { throw 'Browser build failed' }
    Copy-Item -LiteralPath $source -Destination "$dest/JEPAfish-384.nnue" -Force
} finally { Pop-Location }
