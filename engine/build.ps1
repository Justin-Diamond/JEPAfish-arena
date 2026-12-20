param([string]$Name = "jepa.exe", [switch]$Arena, [switch]$Flex6, [switch]$JEPAfish)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!(Test-Path '.compiler/ziglang/zig.exe')) {
        py -3.12 -m pip install --target .compiler ziglang==0.14.1
        if ($LASTEXITCODE) {throw 'Compiler installation failed'}
    }
    $defines = @()
    if ($Arena -or $Flex6 -or $JEPAfish) { $defines += '-DJEPA_ARENA' }
    if ($JEPAfish) {
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'JEPAfish-v1.exe' }
        $defines += '-DJEPA_FISH_V1','-s'
    } elseif ($Flex6) {
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'HQ-JEPA-Flex6.exe' }
        $defines += '-DJEPA_FLEX6','-s'
    }
    .compiler/ziglang/zig.exe c++ -std=c++17 -O3 -DNDEBUG -march=haswell -ffp-contract=fast -fno-math-errno -fno-trapping-math @defines main.cpp -o $Name
    if ($LASTEXITCODE) {throw 'Build failed'}
} finally { Pop-Location }
