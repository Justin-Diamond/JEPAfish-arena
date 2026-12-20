$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".openbench/manage.py")) {
  git clone https://github.com/AndyGrant/OpenBench.git .openbench
  git -C .openbench checkout 176bffcb79e3bbfff2602cf88eb66700866fb74a
}
if (!(Test-Path ".venv/Scripts/python.exe")) {
  py -3.12 -m venv .venv
  .venv/Scripts/python.exe -m pip install -r .openbench/requirements.txt
}
if (!(Test-Path "node_modules/vite")) { npm.cmd ci }
$python = (Resolve-Path ".venv/Scripts/python.exe").Path
& $python -c "import importlib.util,sys;sys.exit(importlib.util.find_spec('chess') is None)"
if ($LASTEXITCODE) { & $python -m pip install chess==2.0.0 }
if (!(Test-Path "engine/jepa.exe")) { & .\engine\build.ps1 }
& $python bench/guard_nps.py
if ($LASTEXITCODE) { throw "OpenBench compatibility check failed." }
Push-Location .openbench
try {
  if (!(Test-Path "db.sqlite3")) { & $python manage.py migrate --noinput }
  if (!(Get-NetTCPConnection -LocalPort 8007 -State Listen -ErrorAction SilentlyContinue)) {
    Start-Process -WindowStyle Hidden -FilePath $python -ArgumentList "manage.py runserver 127.0.0.1:8007 --noreload" -RedirectStandardError ../bench.log
  }
} finally { Pop-Location }
if (!(Get-NetTCPConnection -LocalPort 5180 -State Listen -ErrorAction SilentlyContinue)) {
  Start-Process -WindowStyle Hidden -FilePath node -ArgumentList "node_modules/vite/bin/vite.js" -RedirectStandardError vite.log
  Start-Sleep -Seconds 2
}
Start-Process "http://127.0.0.1:5180"

