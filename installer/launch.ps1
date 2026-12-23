# Run hidden by XiaoEr.exe: starts the studio, and the Telegram bot when it is switched on and has a token.
# A failure is written to data\logs\launch-error.txt, which XiaoEr.exe shows.
$root = Split-Path -Parent $PSScriptRoot
try {
  # right after an installation or update, antivirus can lock a new file for some seconds
  foreach ($try in 1..5) {
    try { & "$PSScriptRoot\start.ps1" -NoBrowser; break }
    catch { if ($try -eq 5 -or $_.Exception.GetBaseException() -isnot [UnauthorizedAccessException]) { throw } else { Start-Sleep 5 } }
  }
  . "$PSScriptRoot\env.ps1"
  Set-Location $root
  & $py -c "import sys; from app.config import get_settings; from app.telegram import config as t; s = get_settings(); sys.exit(0 if t.load(s).enabled and t.token(s) else 3)" 2>$null
  if ($LASTEXITCODE -eq 0) { & "$PSScriptRoot\start.ps1" -NoBrowser -Telegram }
} catch {
  New-Item -ItemType Directory -Force "$root\data\logs" | Out-Null
  [IO.File]::WriteAllText("$root\data\logs\launch-error.txt", "$($_.Exception.Message)`n`nLog: $root\data\logs\studio.err.log")
  exit 1
}
exit 0
