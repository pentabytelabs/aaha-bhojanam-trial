$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidPath = Join-Path $project '.backend.pid'
if (Test-Path $pidPath) {
    $backendPid = Get-Content $pidPath -Raw
    Stop-Process -Id ([int]$backendPid) -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
    Write-Host 'Stopped the local API.'
} else {
    Write-Host 'No backend process id file found.'
}
