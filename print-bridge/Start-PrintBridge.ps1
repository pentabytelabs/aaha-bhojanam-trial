$ErrorActionPreference = 'Stop'
$config = Join-Path $PSScriptRoot 'bridge.env'
if (!(Test-Path -LiteralPath $config)) { throw 'Create print-bridge\bridge.env from bridge.env.example and set the EC2 URL, restaurant ID, and bridge token.' }
Get-Content -LiteralPath $config | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith('#')) {
        $parts = $line -split '=', 2
        if ($parts.Length -eq 2) { [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), 'Process') }
    }
}
python -m pip install --user pywin32
python (Join-Path $PSScriptRoot 'bridge.py')
