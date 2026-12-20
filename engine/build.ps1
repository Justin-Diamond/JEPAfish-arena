param([string]$Name = "jepa.exe", [switch]$Arena, [switch]$Flex6, [switch]$JEPAfish, [switch]$Conv, [switch]$First, [switch]$Boosted, [switch]$Selective, [switch]$Policy, [switch]$Focus, [switch]$Wide, [switch]$Large, [switch]$Focus200, [switch]$Delta, [switch]$Width712, [switch]$Horizon, [switch]$Named, [switch]$Single, [switch]$Drift, [switch]$Width520, [switch]$Width384, [switch]$Presearch, [switch]$Presearch384)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!(Test-Path '.compiler/ziglang/zig.exe')) {
        py -3.12 -m pip install --target .compiler ziglang==0.14.1
        if ($LASTEXITCODE) {throw 'Compiler installation failed'}
    }
    $defines = @()
    if ($Presearch384) {
        if ($PSBoundParameters.Keys | Where-Object { $_ -notin 'Name','Presearch384' }) {throw 'Presearch384 requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-order384.exe' }
        $defines += '-DJEPA_WIDTH384','-DJEPA_SINGLE','-DJEPA_PRESEARCH','-s'
    }
    if ($Width384) {
        if ($PSBoundParameters.Keys | Where-Object { $_ -notin 'Name','Width384' }) {throw 'Width384 requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-384.exe' }
        $defines += '-DJEPA_WIDTH384','-s'
    }
    if ($Presearch) {
        if ($PSBoundParameters.Keys | Where-Object { $_ -notin 'Name','Presearch' }) {throw 'Presearch requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-presearch.exe' }
        $defines += '-DJEPA_WIDTH520','-DJEPA_SINGLE','-DJEPA_PRESEARCH','-s'
    }
    if ($Width520) {
        if ($Single -or $Drift -or $Named -or $Horizon -or $Width712 -or $Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide -or $Large -or $Focus200 -or $Delta) {
            throw 'Width520 requires a separate research build'
        }
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-520.exe' }
        $defines += '-DJEPA_WIDTH520','-s'
    }
    if ($Single -or $Drift) {
        if ($Named -or $Horizon -or $Width712 -or $Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide -or $Large -or $Focus200 -or $Delta) {
            throw 'Single and Drift each require a separate research build'
        }
        if ($Single -and $Drift) {throw 'Choose a single research build switch'}
        if ($Drift) {
            if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-drift.exe' }
            $defines += '-DJEPA_DRIFT'
        } elseif (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-single.exe' }
        $defines += '-DJEPA_WIDTH712','-DJEPA_SINGLE','-s'
    }
    if ($Named) {
        if ($Horizon -or $Width712 -or $Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide -or $Large -or $Focus200 -or $Delta) {
            throw 'Named requires a separate research build'
        }
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-named.exe' }
        $defines += '-DJEPA_WIDTH712','-DJEPA_NAMED','-s'
    }
    if ($Horizon) {
        if ($Width712 -or $Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide -or $Large -or $Focus200 -or $Delta) {
            throw 'Horizon requires a separate research build'
        }
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-horizon.exe' }
        $defines += '-DJEPA_WIDTH712','-DJEPA_POLICY','-DJEPA_HORIZON','-s'
    }
    if ($Width712) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide -or $Large -or $Focus200 -or $Delta) {
            throw 'Width712 requires a separate research build'
        }
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-712.exe' }
        $defines += '-DJEPA_WIDTH712','-s'
    }
    if ($Large -or $Focus200 -or $Delta) {
        if (($Large -and ($Focus200 -or $Delta)) -or ($Focus200 -and $Delta) -or $Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus -or $Wide) {
            throw 'Large, Focus200, and Delta each require a separate research build'
        }
        if ($Large) {
            if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-large.exe' }
            $defines += '-DJEPA_LARGE','-s'
        } elseif ($Delta) {
            if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-delta.exe' }
            $defines += '-DJEPA_DELTA','-DJEPA_SELECTIVE','-DJEPA_POLICY','-DJEPA_FOCUS','-s'
        } else {
            if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-focus200.exe' }
            $defines += '-DJEPA_FOCUS200','-DJEPA_SELECTIVE','-DJEPA_POLICY','-DJEPA_FOCUS','-s'
        }
    }
    if ($Wide) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective -or $Policy -or $Focus) {throw 'Wide requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-wide.exe' }
        $defines += '-DJEPA_CONV','-DJEPA_WIDE','-s'
    }
    if ($Focus) {
        if ($Policy) {throw 'Focus is a separate policy build'}
        $defines += '-DJEPA_FOCUS'
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-focus.exe' }
    }
    if ($Policy -or $Focus) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted -or $Selective) {throw 'Policy requires a separate research build'}
        if (!$PSBoundParameters.ContainsKey('Name') -and !$Focus) { $Name = 'jepa-policy.exe' }
        $defines += '-DJEPA_SELECTIVE','-DJEPA_POLICY','-s'
    }
    if ($Selective) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First -or $Boosted) {throw 'Selective requires a research build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-select.exe' }
        $defines += '-DJEPA_SELECTIVE','-s'
    }
    if ($Boosted) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv -or $First) {throw 'Boosted requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'JEPA-Boosted.exe' }
        $defines += '-DJEPA_ARENA','-DJEPA_BOOSTED','-s'
    }
    if ($First) {
        if ($Arena -or $Flex6 -or $JEPAfish -or $Conv) {throw 'First requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'JEPA-first.exe' }
        $defines += '-DJEPA_ARENA','-DJEPA_FIRST','-s'
    }
    if ($Conv) {
        if ($Arena -or $Flex6 -or $JEPAfish) {throw 'Conv requires a standalone build'}
        if (!$PSBoundParameters.ContainsKey('Name')) { $Name = 'jepa-conv.exe' }
        $defines += '-DJEPA_CONV','-s'
    }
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
