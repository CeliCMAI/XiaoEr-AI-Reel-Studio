# Start XiaoEr natively. The render worker runs inside the web process to save RAM.
param([switch]$Telegram, [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot\env.ps1"
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
if (Test-Path "$root\runtime\ffmpeg\ffmpeg.exe") { $env:Path = "$root\runtime\ffmpeg;$env:Path" }
$env:WORKER_MODE = "embedded"
if (-not (Test-Path $py)) { throw "Run Install.cmd first." }
$port = $(if ($env:STUDIO_PORT) { $env:STUDIO_PORT } else { "8091" })
New-Item -ItemType Directory -Force "$root\data\logs" | Out-Null

# true for a python that belongs to this folder; Windows reuses process numbers, also for another studio copy
function Test-Own($p) { $p -and $p.ProcessName -like "python*" -and "$($p.Path)".StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase) }
function Start-Part($name, $arguments) {
  $pidFile = "$root\data\$name.pid"
  if (Test-Path $pidFile) {
    $old = Get-Process -Id ([int](Get-Content $pidFile)) -ErrorAction SilentlyContinue
    if (Test-Own $old) { Write-Host "$name is already running"; return }
  }
  $p = Start-Process $py -ArgumentList $arguments -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$root\data\logs\$name.out.log" -RedirectStandardError "$root\data\logs\$name.err.log"
  Set-Content $pidFile $p.Id
}
$studio = $(if (Test-Path "$root\data\studio.pid") { Get-Process -Id ([int](Get-Content "$root\data\studio.pid")) -ErrorAction SilentlyContinue })
if (-not (Test-Own $studio) -and (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) {
  throw "Port $port is used by another program. Close it, or change STUDIO_PORT in $root\.env"
}
if ($env:STUDIO_NO_LOGIN -eq "1") { & $py -m app.firstrun; if ($LASTEXITCODE -ne 0) { throw "The first start could not prepare the data folder." } }
Start-Part "studio" "-m uvicorn app.main:app --host 127.0.0.1 --port $port"
$up = $false
foreach ($i in 1..60) {
  try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 "http://127.0.0.1:$port/api/health"; $up = $true; break } catch { Start-Sleep 2 }
}
if (-not $up) { throw "Studio did not start. See data\logs\studio.err.log" }
# Windows helper: live GPU numbers and the "Local AI on this PC" buttons. It ends by itself when one already runs for this folder.
if (Test-Path "$PSScriptRoot\host-helper.ps1") {
  $old = $(if (Test-Path "$root\data\helper.pid") { Get-CimInstance Win32_Process -Filter "ProcessId=$([int](Get-Content "$root\data\helper.pid"))" })
  if (-not ($old -and "$($old.CommandLine)".Contains("$PSScriptRoot\host-helper.ps1"))) {
    $p = Start-Process powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\host-helper.ps1`"" -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Set-Content "$root\data\helper.pid" $p.Id
  }
}
if ($Telegram) { Start-Part "telegram" "-m app.telegram" }
Write-Host "XiaoEr is running: http://localhost:$port"
if (-not $NoBrowser) { Start-Process "http://localhost:$port" }
