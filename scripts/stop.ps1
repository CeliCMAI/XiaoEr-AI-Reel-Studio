$root = Split-Path -Parent $PSScriptRoot
# true for a python that belongs to this folder; Windows reuses process numbers, also for another studio copy
function Test-Own($p) { $p -and $p.ProcessName -like "python*" -and "$($p.Path)".StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase) }
foreach ($name in "telegram","studio") {
  $pidFile = "$root\data\$name.pid"
  if (-not (Test-Path $pidFile)) { continue }
  $p = Get-Process -Id ([int](Get-Content $pidFile)) -ErrorAction SilentlyContinue
  # /T also ends the child python and any ffmpeg it started
  if (Test-Own $p) { taskkill /PID $p.Id /T /F | Out-Null; Write-Host "$name stopped" }
  Remove-Item $pidFile
}
if (Test-Path "$root\data\helper.pid") {
  $id = [int](Get-Content "$root\data\helper.pid")
  $h = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
  if ($h -and "$($h.CommandLine)".Contains("$PSScriptRoot\host-helper.ps1")) { Stop-Process -Id $id -Force; Write-Host "helper stopped" }
  Remove-Item "$root\data\helper.pid", "$root\data\host\status.json" -Force -ErrorAction SilentlyContinue
}
