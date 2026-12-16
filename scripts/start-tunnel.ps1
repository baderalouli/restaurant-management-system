# Cloudflare quick tunnel (free, no account) exposing the RMS frontend.
# Single origin: Vite proxies /api and /ws to the backend, so the tunnel
# URL serves the public QR menu AND the staff app. Anyone with the URL can
# reach the login page - keep a strong admin password.
# The quick-tunnel URL changes on every restart; this script updates
# qr_public_base_url automatically, then REGENERATE the table QR codes.
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$Tools = Join-Path $Root 'tools'; New-Item -ItemType Directory -Force $Tools | Out-Null
$Exe = Join-Path $Tools 'cloudflared.exe'
if (-not (Test-Path $Exe)) {
  Write-Host 'Downloading cloudflared...'
  $dl = 'https://github.com/cloudflare/cloudflared/releases/latest/download/' + 'cloudflared-windows-amd64.exe'
  Invoke-WebRequest $dl -OutFile $Exe
}
$Log = Join-Path $Tools 'cloudflared.log'
if (Test-Path $Log) { Remove-Item $Log -Force }
Start-Process -WindowStyle Hidden $Exe "tunnel --protocol http2 --url http://localhost:5173 --logfile `"$Log`""
$url = $null
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 1
  if (Test-Path $Log) {
    $m = Select-String -Path $Log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
    if ($m) { $url = $m.Matches[0].Value; break }
  }
}
if (-not $url) { Write-Host 'Tunnel URL not found - check tools\cloudflared.log'; exit 1 }
Write-Host "Public URL: $url"
$user = if ($env:RMS_ADMIN_USER) { $env:RMS_ADMIN_USER } else { 'admin' }
$pass = if ($env:RMS_ADMIN_PASS) { $env:RMS_ADMIN_PASS } else { 'Admin123!' }
try {
  $login = Invoke-RestMethod 'http://127.0.0.1:8000/api/auth/login' -Method Post -ContentType 'application/json' `
    -Body (@{ username = $user; password = $pass } | ConvertTo-Json)
  Invoke-RestMethod 'http://127.0.0.1:8000/api/qr/settings' -Method Put -ContentType 'application/json' `
    -Headers @{ Authorization = "Bearer $($login.access_token)" } `
    -Body (@{ qr_public_base_url = $url } | ConvertTo-Json) | Out-Null
  Write-Host 'qr_public_base_url updated. Regenerate table QR codes in QR codes page.'
} catch { Write-Host "Could not update qr_public_base_url automatically: $_" }
$url | Out-File (Join-Path $Tools 'tunnel-url.txt') -Encoding ascii
