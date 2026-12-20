# Build the browser engines from the two evaluators trained on one million games.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $compiler = '.compiler/ziglang/zig.exe'
    if (!(Test-Path -LiteralPath $compiler)) {
        py -3.12 -m pip install --target .compiler ziglang==0.14.1
        if ($LASTEXITCODE) { throw 'Compiler installation failed' }
    }
    $dest = '../public/engine'
    $files = @{
        '../models/JEPAfish-v1.nnue' = "$dest/JEPAfish-v1.nnue"
        '../models/JEPAfish-v1.nnue.pred' = "$dest/JEPAfish-v1.nnue.pred"
        '../models/million-baseline.nnue' = '../public/opponents/hq-baseline.nnue'
    }
    foreach ($path in $files.Keys) {
        $size = if ($path.EndsWith('.pred')) { 793344 } else { 805924 }
        if ((Get-Item -LiteralPath $path).Length -ne $size) {
            throw "Unexpected model size for $path"
        }
    }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $opts = @('-target','wasm32-wasi','-mexec-model=reactor','-std=c++17','-O3','-DNDEBUG',
        '-fno-exceptions','-DCHESS_NO_EXCEPTIONS','-msimd128','-s','-Wl,--export=setup',
        '-Wl,--export=predictors','-Wl,--export=inputBuffer','-Wl,--export=think')
    & $compiler c++ @opts web.cpp -o "$dest/JEPAfish-v1.wasm"
    if ($LASTEXITCODE) { throw 'Browser build failed' }
    New-Item -ItemType Directory -Force -Path '../public/opponents' | Out-Null
    foreach ($path in $files.Keys) {
        Copy-Item -LiteralPath $path -Destination $files[$path] -Force
    }
    Copy-Item -LiteralPath 'vendor/LICENSE' -Destination "$dest/chess-library-LICENSE.txt" -Force
} finally { Pop-Location }
