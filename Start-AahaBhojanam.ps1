$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$data = Join-Path $env:LOCALAPPDATA 'AahaBhojanam\data'
$config = Join-Path $backend '.env'
$pythonw = Join-Path $backend '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) {
    $workspacePythonw = Join-Path $root '..\backend\.venv\Scripts\pythonw.exe'
    if (Test-Path $workspacePythonw) { $pythonw = (Resolve-Path $workspacePythonw).Path }
}
$launcher = Join-Path $backend 'launcher.py'
$port = 8765
$env:AAHA_CONFIG_PATH = $config
$env:AAHA_DATA_DIR = $data

function Get-HotelLanAddress {
    try {
        $address = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | ForEach-Object { $_.IPv4Address } | Where-Object { $_.IPAddress -and $_.IPAddress -notlike '127.*' } | Select-Object -First 1
        if ($address) { return $address.IPAddress }
    } catch {}
    try {
        $address = [System.Net.Dns]::GetHostAddresses($env:COMPUTERNAME) | Where-Object { $_.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and $_.ToString() -notlike '127.*' } | Select-Object -First 1
        if ($address) { return $address.ToString() }
    } catch {}
    return '127.0.0.1'
}

function Open-AahaWindow([string]$url) {
    $edgePaths = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe')
    )
    $edge = $edgePaths | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if ($edge) { Start-Process -FilePath $edge -ArgumentList @("--app=$url",'--start-maximized') }
    else { Start-Process $url }
}

$health = $null
try { $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 2 } catch {}
if ($health) {
    $urlFile = Join-Path $data 'app-url.txt'
    $url = if (Test-Path $urlFile) { (Get-Content $urlFile -Raw).Trim() } else { "http://localhost:$port/" }
    Open-AahaWindow $url
    exit 0
}

if (-not (Test-Path $config)) { throw 'App configuration is missing. Re-run the installer.' }
if (-not (Test-Path $pythonw)) { throw 'App runtime is missing. Re-run the installer.' }
New-Item -ItemType Directory -Force -Path $data | Out-Null
$env:AAHA_LAN_IP = Get-HotelLanAddress
$proc = Start-Process -FilePath $pythonw -ArgumentList "`"$launcher`"" -WorkingDirectory $backend -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 1
        break
    } catch {}
    if ($proc.HasExited) { throw "Aaha Bhojanam did not start. Check $data\server.log or backend\server.log." }
}
if (-not $health) { throw 'Aaha Bhojanam did not become ready within 30 seconds.' }
$url = (Get-Content (Join-Path $data 'app-url.txt') -Raw).Trim()
Open-AahaWindow $url
