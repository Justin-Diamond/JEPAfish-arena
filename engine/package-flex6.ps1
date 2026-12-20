# From the repository root, run .\engine\package-flex6.ps1.
# The legacy build uses training/flex.py --six. JEPAfish uses training/million.py.
# For the 50-position smoke test, run .venv\Scripts\python.exe engine/test_flex6_release.py.
param([switch]$JEPAfish)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if ($JEPAfish) {
        $product = 'JEPAfish-v1'
        $network = "$product.nnue"
        $weights = "models/$network"
        $instructions = 'engine/PLAY-JEPAFISH.md'
    } else {
        $product = 'HQ-JEPA-Flex6'
        $network = 'flex6.nnue'
        $weights = 'models/flex6.nnue'
        $instructions = 'engine/PLAY-FLEX6.md'
    }
    $folder = "release/$product"
    if ((Get-Item -LiteralPath $weights).Length -ne 805924 -or
        (Get-Item -LiteralPath "$weights.pred").Length -ne 793344) {
        throw "Unexpected weights for $product. Check $weights and its predictor file."
    }
    if ($JEPAfish) { & ./engine/build.ps1 -JEPAfish }
    else { & ./engine/build.ps1 -Flex6 }
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    Copy-Item -LiteralPath "engine/$product.exe" -Destination $folder -Force
    Copy-Item -LiteralPath $weights -Destination "$folder/$network" -Force
    Copy-Item -LiteralPath "$weights.pred" -Destination "$folder/$network.pred" -Force
    Copy-Item -LiteralPath $instructions -Destination "$folder/README.md" -Force
    Copy-Item -LiteralPath engine/vendor/LICENSE -Destination "$folder/chess-library-LICENSE.txt" -Force
    $files = "$product.exe",$network,"$network.pred",'README.md','chess-library-LICENSE.txt'
    if ($JEPAfish) {
        Copy-Item -LiteralPath public/jepafish.png -Destination "$folder/$product.png" -Force
        $files += "$product.png"
        Copy-Item -LiteralPath LICENSE -Destination "$folder/LICENSE" -Force
        $files += "LICENSE"
    }

    # Fixed entry order and timestamps make repeated packaging deterministic.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archivePath = Join-Path (Get-Location) "$folder.zip"
    $stream = [System.IO.File]::Create($archivePath)
    try {
        $zip = [System.IO.Compression.ZipArchive]::new($stream, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($name in $files) {
                $file = (Get-Item -LiteralPath "$folder/$name").FullName
                $entry = $zip.CreateEntry($name, [System.IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = [DateTimeOffset]::new(2000,1,1,0,0,0,[TimeSpan]::Zero)
                $data = [System.IO.File]::ReadAllBytes($file)
                $target = $entry.Open()
                try { $target.Write($data, 0, $data.Length) }
                finally { $target.Dispose() }
            }
        } finally { $zip.Dispose() }
    } finally { $stream.Dispose() }
    Get-FileHash -LiteralPath $archivePath
} finally { Pop-Location }
