$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = '.\.venv\Scripts\python.exe'
    & $python -m PyInstaller --clean --noconfirm --onefile --windowed --name vpscreat --add-data 'vpscreat/scripts/install-xray-reality.sh:vpscreat/scripts' vpscreat_gui.py
    if ($LASTEXITCODE) { throw 'PyInstaller build failed' }
} finally { Pop-Location }
