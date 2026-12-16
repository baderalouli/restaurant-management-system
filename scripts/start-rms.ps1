# Restaurant Manager launcher (Windows).
# Starts backend + frontend if not already running, then opens the browser.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\start-rms.ps1 [-Tunnel]
# -Tunnel also starts a Cloudflare quick tunnel so clients can scan the
# table QR over mobile data (no same-WiFi needed). Quick-tunnel URLs change
# on every restart: regenerate the table QR codes afterwards.
param([switch]$Tunnel)
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
function Test-Port($port) {
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $port); $c.Close(); return $true }
  catch { return $false }
}
if (-not (Test-Port 8000)) {
  $py = Join-Path $Root 'apps\backend\.venv\Scripts\python.exe'
  if (-not (Test-Path $py)) { $py = 'python' }
  Start-Process -WindowStyle Minimized -WorkingDirectory (Join-Path $Root 'apps\backend') `
    $py '-m uvicorn app.main:app --host 0.0.0.0 --port 8000'
}
if (-not (Test-Port 5173)) {
  # Production build + preview (not Vite dev): dev HMR/module graph breaks
  # through free tunnels -> blank page on client phones. Preview serves
  # static assets and still proxies /api + /ws (see vite.config preview).
  Start-Process -WindowStyle Minimized -WorkingDirectory (Join-Path $Root 'apps\desktop') `
    'cmd.exe' '/c npm run build && npm run preview'
}
for ($i = 0; $i -lt 60; $i++) {
  try { if ((Invoke-WebRequest 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { break } } catch {}
  Start-Sleep -Seconds 1
}
if ($Tunnel) { & (Join-Path $PSScriptRoot 'ensure-tunnel.ps1') }
Start-Process 'http://127.0.0.1:5173'
