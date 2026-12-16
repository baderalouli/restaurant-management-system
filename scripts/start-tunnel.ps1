# Start/restart public tunnel (detached via WMI) + update QR base URL.
# Watchdog logic lives in ensure-tunnel.ps1; -Force always restarts.
& (Join-Path $PSScriptRoot 'ensure-tunnel.ps1') -Force
