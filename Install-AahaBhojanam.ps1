$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $MyInvocation.MyCommand.Path
$installRoot = Join-Path $env:LOCALAPPDATA 'Programs\AahaBhojanam'
$dataDir = Join-Path $env:LOCALAPPDATA 'AahaBhojanam\data'
$logPath = Join-Path $env:LOCALAPPDATA 'AahaBhojanam\installer.log'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $logPath) | Out-Null

function Write-InstallLog([string]$Message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    Add-Content -LiteralPath $logPath -Value $line
    Write-Host $Message
}

trap {
    $message = $_.Exception.Message
    try { Write-InstallLog "FAILED: $message" } catch {}
    Write-Host "Installation stopped. Details are in $logPath" -ForegroundColor Red
    exit 1
}

Write-InstallLog 'Starting Aaha Bhojanam installation.'

function Ensure-Command([string]$Name, [string]$PackageId) {
    if (Get-Command $Name -ErrorAction SilentlyContinue) { return }
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw "Install $Name and try this installer again. Windows Package Manager (winget) was not found." }
    Write-Host "Installing required runtime: $PackageId"
    & $winget.Source install --id $PackageId --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Could not install $PackageId. Install it manually, then run this installer again." }
}

function Refresh-ProcessPath {
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machinePath;$userPath"
}

function Find-Python312 {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
        (Join-Path $env:ProgramFiles 'Python312\python.exe'),
        (Join-Path $env:ProgramFiles 'Python311\python.exe')
    )
    $command = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($command -and $command.Source -notlike '*\WindowsApps\*') { $candidates += $command.Source }
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path $candidate)) { continue }
        $parts = & $candidate -c 'import sys; print(sys.version_info[0], sys.version_info[1])' 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $parts) { continue }
        $versionParts = "$parts".Trim() -split '\s+'
        if ($versionParts.Count -lt 2) { continue }
        $runtimeVersion = [version]("{0}.{1}" -f $versionParts[0], $versionParts[1])
        if ($runtimeVersion -ge [version]'3.11') {
            return [pscustomobject]@{ Path = $candidate; Version = $runtimeVersion }
        }
    }
    return $null
}

function Install-WingetPackage([string]$PackageId) {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw "Windows Package Manager (winget) is needed to install $PackageId." }
    Write-Host "Installing required runtime: $PackageId"
    & $winget.Source install --id $PackageId --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "Could not install $PackageId. Install it manually, then run this installer again." }
    Refresh-ProcessPath
}

Ensure-Command 'node.exe' 'OpenJS.NodeJS.LTS'
Refresh-ProcessPath
$nodeVersion = ((& node.exe --version) -replace '^v', '').Split('.')[0]
if ($LASTEXITCODE -ne 0 -or [int]$nodeVersion -lt 20) { throw 'Node.js 20 or later is required.' }
Write-InstallLog "Using Node.js $nodeVersion."
$pythonRuntime = Find-Python312
if (-not $pythonRuntime) {
    Install-WingetPackage 'Python.Python.3.12'
    $pythonRuntime = Find-Python312
}
if (-not $pythonRuntime) { throw 'Python 3.11 or later was not found. Install Python 3.12 from python.org, then run this installer again.' }
Write-InstallLog "Using Python $($pythonRuntime.Version)."

New-Item -ItemType Directory -Force -Path $installRoot,$dataDir | Out-Null
& robocopy $source $installRoot /E /XJ /R:2 /W:1 /XD 'node_modules' '.venv' 'data' 'build' 'AahaBhojanam-Setup' /XF '.env' '.env.local' '.backend.pid' '.lan-test.pid' 'backend.log' 'backend-error.log' 'AahaBhojanam-Setup.zip' | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Could not copy the app files (robocopy exit code $LASTEXITCODE)." }
Write-InstallLog 'App files copied.'

$venv = Join-Path $installRoot 'backend\.venv'
if (-not (Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
    & $pythonRuntime.Path -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the private app runtime.' }
}
$venvPython = Join-Path $venv 'Scripts\python.exe'
Write-InstallLog 'Installing backend dependencies (this may take several minutes).'
& $venvPython -m pip install --disable-pip-version-check -r (Join-Path $installRoot 'backend\requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install app backend dependencies. Check your internet connection and run the installer again.' }

$frontend = Join-Path $installRoot 'frontend'
Push-Location $frontend
try {
    Write-InstallLog 'Installing screen dependencies (this may take several minutes).'
    & npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'Could not install app screen dependencies. Check your internet connection and run the installer again.' }
    & node .\node_modules\@craco\craco\dist\bin\craco.js build
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the app screens.' }
} finally { Pop-Location }

Write-InstallLog 'App screens built successfully.'

$env:AAHA_CONFIG_PATH = Join-Path $installRoot 'backend\.env'
$env:AAHA_DATA_DIR = $dataDir
$credentialOutput = & $venvPython (Join-Path $installRoot 'backend\create_local_config.py') 2>&1
if ($LASTEXITCODE -ne 0) { throw 'Could not create the private app configuration.' }

$desktop = [Environment]::GetFolderPath('Desktop')
$startScript = Join-Path $installRoot 'Start-AahaBhojanam.ps1'
$stopScript = Join-Path $installRoot 'Stop-AahaBhojanam.ps1'
$shell = New-Object -ComObject WScript.Shell
foreach ($entry in @(@{Name='Aaha Bhojanam'; Script=$startScript},@{Name='Stop Aaha Bhojanam'; Script=$stopScript})) {
    $shortcut = $shell.CreateShortcut((Join-Path $desktop ($entry.Name + '.lnk')))
    $shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$($entry.Script)`""
    $shortcut.WorkingDirectory = $installRoot
    $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,13"
    $shortcut.Save()
}

Write-Host 'Installed Aaha Bhojanam. Adding a private-network-only firewall rule for LAN devices.'
Write-InstallLog 'Requesting the Private-network firewall rule.'
$firewallScript = Join-Path $installRoot 'Add-LanFirewallRule.ps1'
try {
    $elevated = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -Verb RunAs -Wait -PassThru -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$firewallScript`""
    if ($elevated.ExitCode -ne 0) { Write-Warning 'Firewall rule was not added. The app will run locally, but LAN devices may not reach it until the Private network firewall allows TCP port 8765.' }
} catch {
    Write-Warning 'Firewall access was declined. The app will run locally; allow TCP port 8765 on Private networks to enable other hotel devices.'
}

$loginText = ($credentialOutput | Out-String).Trim()
if ($loginText -notmatch 'Local admin password:') {
    $loginText = "Local manager login: admin@aaha.local`r`nThe current password is in $env:AAHA_CONFIG_PATH"
}
$startShortcut = Join-Path $desktop 'Aaha Bhojanam.lnk'
try {
    $running = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 2
} catch { $running = $null }
if ($running) {
    Write-InstallLog 'Restarting the existing app server so it loads the updated backend.'
    $stopScript = Join-Path $installRoot 'Stop-AahaBhojanam.ps1'
    $stopper = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') `
        -WindowStyle Hidden -Wait -PassThru `
        -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$stopScript`""
    if ($stopper.ExitCode -ne 0) { throw 'Could not stop the previous app process. Use Stop Aaha Bhojanam, then run the installer again.' }
    $stillRunning = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 1
            $stillRunning = $true
        } catch { $stillRunning = $false; break }
    }
    if ($stillRunning) { throw 'The previous app process is still running. Use Stop Aaha Bhojanam, then run the installer again.' }
}
Start-Process -FilePath $startShortcut
$urlFile = Join-Path $dataDir 'app-url.txt'
for ($i = 0; $i -lt 60 -and -not (Test-Path $urlFile); $i++) { Start-Sleep -Milliseconds 500 }
$lanUrl = if (Test-Path $urlFile) { (Get-Content $urlFile -Raw).Trim() } else { 'The app URL is saved in the local data folder.' }
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.MessageBox]::Show("Installation complete. Save this first-login information:`r`n`r`n$loginText`r`n`r`nHotel LAN address: $lanUrl`r`nUse this address on staff devices. Save it in your network notes; QR codes will use this address.", 'Aaha Bhojanam installed', 'OK', 'Information') | Out-Null
