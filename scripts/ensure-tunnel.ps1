# RMS tunnel watchdog (Windows). Ensures public tunnel to frontend 5173.
# Saved URL healthy -> nothing. Else restart cloudflared detached via WMI,
# wait DNS, update qr_public_base_url. Run via Task Scheduler every 3 min.
# Free quick-tunnel URL changes on restart -> regenerate table QR codes.
# Permanent fix: Tailscale Funnel stable ts.net URL once tailnet-enabled.
param([switch]$Force)
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$Tools = Join-Path $Root 'tools'; New-Item -ItemType Directory -Force $Tools | Out-Null
$Exe = Join-Path $Tools 'cloudflared.exe'
$Log = Join-Path $Tools 'cloudflared.log'
$UrlFile = Join-Path $Tools 'tunnel-url.txt'
$WatchLog = Join-Path $Tools 'watchdog.log'
function WLog($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m" | Out-File $WatchLog -Append -Encoding ascii }
function Test-Tunnel($url) {
  if (-not $url) { return $false }
  try {
    $r = Invoke-WebRequest "$url/api/health" -UseBasicParsing -TimeoutSec 10
    return ($r.StatusCode -eq 200 -and $r.Content -match 'ok')
  } catch { return $false }
}
try {
  $h = Invoke-WebRequest 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 5
  if ($h.StatusCode -ne 200) { WLog 'backend not healthy, skipping'; exit 0 }
} catch { WLog 'backend unreachable, skipping'; exit 0 }
if (-not $Force -and (Test-Path $UrlFile)) {
  $saved = (Get-Content $UrlFile -Raw).Trim()
  if (Test-Tunnel $saved) { WLog "tunnel OK $saved"; exit 0 }
  WLog "saved tunnel dead: $saved"
}
if (-not (Test-Path $Exe)) { WLog 'ERROR cloudflared.exe missing in tools'; exit 1 }
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
if (Test-Path $Log) { Remove-Item $Log -Force -ErrorAction SilentlyContinue }
$cmd = "`"$Exe`" tunnel --url http://localhost:5173 --logfile `"$Log`""
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $Root }
WLog "cloudflared started pid=$($r.ProcessId) rc=$($r.ReturnValue)"
$pat = 'https' + '://[a-z0-9-]+\.trycloudflare\.com'
$url = $null
for ($i = 0; $i -lt 90; $i++) {
  Start-Sleep -Seconds 1
  if (Test-Path $Log) {
    $m = Select-String -Path $Log -Pattern $pat -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($m) { $url = $m.Matches[0].Value; break }
  }
}
if (-not $url) { WLog 'ERROR no tunnel URL in log'; exit 1 }
WLog "new tunnel URL $url, waiting DNS/health"
$ok = $false
for ($i = 0; $i -lt 24; $i++) { Start-Sleep -Seconds 5; if (Test-Tunnel $url) { $ok = $true; break } }
WLog "health check ok=$ok"
$url | Out-File $UrlFile -Encoding ascii
$user = if ($env:RMS_ADMIN_USER) { $env:RMS_ADMIN_USER } else { 'admin' }
$pass = if ($env:RMS_ADMIN_PASS) { $env:RMS_ADMIN_PASS } else { 'Admin123!' }
try {
  $login = Invoke-RestMethod 'http://127.0.0.1:8000/api/auth/login' -Method Post -ContentType 'application/json' -Body (@{ username = $user; password = $pass } | ConvertTo-Json)
  Invoke-RestMethod 'http://127.0.0.1:8000/api/qr/settings' -Method Put -ContentType 'application/json' -Headers @{ Authorization = "Bearer $($login.access_token)" } -Body (@{ qr_public_base_url = $url } | ConvertTo-Json) | Out-Null
  WLog 'qr_public_base_url updated'
} catch { WLog "ERROR updating qr_public_base_url: $_" }
Write-Host "Public URL: $url (health ok=$ok). Regenerate table QR codes."
