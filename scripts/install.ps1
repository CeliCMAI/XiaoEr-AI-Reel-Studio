# One-time setup on Windows. Safe to run again. -Khmer also pulls the Khmer script model (about 3 GB).
param([switch]$Khmer)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }
function Update-Path { $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") }
function Need($cmd, $id) {
  if (Get-Command $cmd -ErrorAction SilentlyContinue) { return }
  Write-Host "Installing $id ..."
  winget install -e --id $id --accept-package-agreements --accept-source-agreements
  Check "winget install $id"
  Update-Path
}
Update-Path
& py -3.12 -c "pass" 2>$null
if ($LASTEXITCODE -ne 0) { winget install -e --id Python.Python.3.12; Check "Python install"; Update-Path }
Need node OpenJS.NodeJS.LTS
Need ffmpeg Gyan.FFmpeg
Need ollama Ollama.Ollama
if (-not (Test-Path ".venv")) { & py -3.12 -m venv .venv; Check "venv" }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt -r requirements-ml.txt; Check "pip install"
Push-Location frontend
npm ci --no-audit --no-fund; Check "npm ci"
npm run build; Check "UI build"
Pop-Location
New-Item -ItemType Directory -Force data\fonts, data\logs | Out-Null
$font = "data\fonts\NotoSansKhmer.ttf"
if (-not (Test-Path $font)) {
  Invoke-WebRequest -UseBasicParsing "https://github.com/google/fonts/raw/main/ofl/notosanskhmer/NotoSansKhmer%5Bwdth%2Cwght%5D.ttf" -OutFile $font
}
if (-not (Test-Path ".env")) { Copy-Item .env.windows .env }
# Keep Ollama light on 16 GB RAM (takes effect after Ollama is restarted)
[Environment]::SetEnvironmentVariable("OLLAMA_MAX_LOADED_MODELS","1","User")
[Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL","1","User")
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE","2m","User")
ollama pull qwen2.5:3b; Check "ollama pull (is the Ollama app running?)"
if ($Khmer) { ollama pull gemma3:4b; Check "ollama pull" }
Write-Host "Done. Double-click Start.cmd"
