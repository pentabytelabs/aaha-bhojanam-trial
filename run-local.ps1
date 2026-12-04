$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $project 'backend'
$frontend = Join-Path $project 'frontend'
$localVenvPython = Join-Path $backend '.venv\Scripts\python.exe'
$sharedVenvPython = Join-Path $project '..\backend\.venv\Scripts\python.exe'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python 3.11+ is required. Install it from python.org, then reopen PowerShell.' }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Node.js 20+ is required. Install it from nodejs.org, then reopen PowerShell.' }
if (Test-Path $localVenvPython) {
    $venvPython = $localVenvPython
} elseif (Test-Path $sharedVenvPython) {
    $venvPython = (Resolve-Path $sharedVenvPython).Path
    Write-Host 'Using the existing workspace Python environment for this checkout.'
} else {
    python -m venv (Join-Path $backend '.venv')
    $venvPython = $localVenvPython
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $backend 'requirements.txt')
}
& $venvPython (Join-Path $backend 'create_local_config.py')
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) { Push-Location $frontend; npm.cmd install; Pop-Location }

$pidPath = Join-Path $project '.backend.pid'
$stdoutPath = Join-Path $project 'backend.log'
$stderrPath = Join-Path $project 'backend-error.log'
$proc = Start-Process -FilePath $venvPython -WindowStyle Hidden -PassThru -WorkingDirectory $backend -ArgumentList @('-m','uvicorn','server:app','--host','127.0.0.1','--port','8000') -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
Set-Content -Path $pidPath -Value $proc.Id
Write-Host 'Starting Aaha Bhojanam local app at http://localhost:3000'
Write-Host 'API health: http://localhost:8000/api/health'
Write-Host 'Keep this window open while the app is in use. Press Ctrl+C to stop the frontend.'
Push-Location $frontend
try { node ./node_modules/@craco/craco/dist/bin/craco.js start } finally { Pop-Location }
