# RMS tunnel watchdog (Windows). Ensures public tunnel to frontend 5173.
# Saved URL healthy -> nothing. Else restart tunnel detached via WMI,
# wait health, update qr_public_base_url. Task Scheduler every 3 min.
# Free tunnel URL changes on restart -> regenerate table QR codes.
# Permanent fix: Tailscale Funnel stable ts.net URL once tailnet-enabled
# (then set qr_public_base_url to it and disable this watchdog).
# Provider order: serveo (worked 2026-12-16), cloudflare quick tunnel
# (DNS for trycloudflare was broken that night), localhost.run (dies ~1h).
param([switch]$Force)
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$Tools = Join-Path $Root 'tools'; New-Item -ItemType Directory -Force $Tools | Out-Null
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
function Start-Detached($cmd) {
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $Root }
  WLog "started pid=$($r.ProcessId) rc=$($r.ReturnValue): $cmd"
}
function Wait-Url($log, $pat, $secs) {
  for ($i = 0; $i -lt $secs; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
      $m = Select-String -Path $log -Pattern $pat -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($m) { return $m.Matches[0].Value }
    }
  }
  return $null
}
function Wait-Health($url) {
  for ($i = 0; $i -lt 18; $i++) { if (Test-Tunnel $url) { return $true }; Start-Sleep -Seconds 5 }
  return $false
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
# kill previous tunnel processes (cloudflared + ssh tunnels to providers)
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='ssh.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -match 'serveo|localhost\.run' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
$url = $null
# 1) serveo
$log = Join-Path $Tools 'serveo.log'; if (Test-Path $log) { Remove-Item $log -Force }
Start-Detached "cmd /c ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -R 80:localhost:5173 serveo.net > `"$log`" 2>&1"
$cand = Wait-Url $log ('https' + '://[a-z0-9-]+\.serveousercontent\.com') 45
if ($cand -and (Wait-Health $cand)) { $url = $cand; WLog "serveo OK $url" } else { WLog "serveo failed cand=$cand" }
# 2) cloudflare quick tunnel
if (-not $url) {
  $exe = Join-Path $Tools 'cloudflared.exe'
  if (Test-Path $exe) {
    $log = Join-Path $Tools 'cloudflared.log'; if (Test-Path $log) { Remove-Item $log -Force }
    Start-Detached "`"$exe`" tunnel --url http://localhost:5173 --logfile `"$log`""
    $cand = Wait-Url $log ('https' + '://[a-z0-9-]+\.trycloudflare\.com') 60
    if ($cand -and (Wait-Health $cand)) { $url = $cand; WLog "cloudflare OK $url" } else { WLog "cloudflare failed cand=$cand" }
  }
}
# 3) localhost.run
if (-not $url) {
  $log = Join-Path $Tools 'localhostrun.log'; if (Test-Path $log) { Remove-Item $log -Force }
  Start-Detached "cmd /c ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -T -R 80:localhost:5173 nokey@localhost.run > `"$log`" 2>&1"
  $cand = Wait-Url $log ('https' + '://[a-z0-9]+\.app\.lhr\.life') 45
  if ($cand -and (Wait-Health $cand)) { $url = $cand; WLog "localhost.run OK $url" } else { WLog "localhost.run failed cand=$cand" }
}
if (-not $url) { WLog 'ERROR all tunnel providers failed'; exit 1 }
$url | Out-File $UrlFile -Encoding ascii
$user = if ($env:RMS_ADMIN_USER) { $env:RMS_ADMIN_USER } else { 'admin' }
$pass = if ($env:RMS_ADMIN_PASS) { $env:RMS_ADMIN_PASS } else { 'Admin123!' }
try {
  $login = Invoke-RestMethod 'http://127.0.0.1:8000/api/auth/login' -Method Post -ContentType 'application/json' -Body (@{ username = $user; password = $pass } | ConvertTo-Json)
  Invoke-RestMethod 'http://127.0.0.1:8000/api/qr/settings' -Method Put -ContentType 'application/json' -Headers @{ Authorization = "Bearer $($login.access_token)" } -Body (@{ qr_public_base_url = $url } | ConvertTo-Json) | Out-Null
  WLog 'qr_public_base_url updated'
} catch { WLog "ERROR updating qr_public_base_url: $_" }
Write-Host "Public URL: $url . Regenerate table QR codes."
