$port = 8765
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 2
} catch {
    Write-Host 'Aaha Bhojanam is not running.'
    exit 0
}
$data = Join-Path $env:LOCALAPPDATA 'AahaBhojanam\data'
$pidFile = Join-Path $data 'server.pid'
if (Test-Path $pidFile) {
    $serverPid = [int](Get-Content $pidFile -Raw)
    Stop-Process -Id $serverPid -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    Write-Host 'Aaha Bhojanam server stopped.'
} else {
    Write-Host 'Could not find the server process id; close it from Task Manager.'
}
$listeners = netstat.exe -ano -p tcp | Select-String ':8765\s+.*LISTENING\s+(\d+)\s*$'
foreach ($line in $listeners) {
    $listenerPid = [int]$line.Matches[0].Groups[1].Value
    Stop-Process -Id $listenerPid -Force -ErrorAction SilentlyContinue
}
