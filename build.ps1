# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
param([switch]$UseExistingPainter)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw 'Create a .venv with Python 3.12 and install requirements.txt first.'
}
function Invoke-StudioPython {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw "Python failed with exit code $LASTEXITCODE." }
}
if (!$UseExistingPainter) { Invoke-StudioPython engine.py }
Invoke-StudioPython prepare.py
Invoke-StudioPython -m unittest -v test_live test_addons test_studio
Invoke-StudioPython preview_test.py
Invoke-StudioPython -m PyInstaller 'RiftWii Theme Studio.spec'
Copy-Item -LiteralPath 'examples\Studio Aurora.rws' -Destination 'dist\Studio Aurora.rws'
Invoke-StudioPython verify_package.py
Invoke-StudioPython verify_package.py --bundle
