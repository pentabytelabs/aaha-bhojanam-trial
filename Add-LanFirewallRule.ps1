$ErrorActionPreference = 'Stop'
New-NetFirewallRule -DisplayName 'Aaha Bhojanam Hotel LAN' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -Profile Private -RemoteAddress LocalSubnet -ErrorAction SilentlyContinue | Out-Null
