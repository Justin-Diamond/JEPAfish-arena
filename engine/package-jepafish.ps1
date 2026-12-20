# Build the portable release without changing any research or archived engine.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'package-flex6.ps1') -JEPAfish
