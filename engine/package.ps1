$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $product = "release/HQ-JEPA"
    New-Item -ItemType Directory -Path $product -Force | Out-Null
    & ./engine/build.ps1 -Name 'HQ-JEPA.exe' -Arena
    Copy-Item -LiteralPath engine/HQ-JEPA.exe,models/arena.nnue,models/arena.nnue.pred -Destination $product -Force
    Copy-Item -LiteralPath engine/PLAY.md -Destination "$product/README.md" -Force
    Copy-Item -LiteralPath engine/vendor/LICENSE -Destination "$product/chess-library-LICENSE.txt" -Force
    $artifacts = 'HQ-JEPA.exe','arena.nnue','arena.nnue.pred','README.md','chess-library-LICENSE.txt' | ForEach-Object { Join-Path $product $_ }
    Compress-Archive -LiteralPath $artifacts -DestinationPath "release/HQ-JEPA.zip" -Force
} finally { Pop-Location }
