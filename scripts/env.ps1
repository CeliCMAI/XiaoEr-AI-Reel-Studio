# Loads .env into this PowerShell process (the app reads environment variables only).
$root = Split-Path -Parent $PSScriptRoot
if (Test-Path "$root\runtime\python\python.exe") {
  # installed app: keys come from its own .env or its settings pages. A key saved in Windows for another program would win over those.
  Get-ChildItem Env: | Where-Object { $_.Name -match '^(GEMINI|YOUTUBE|HF|KAGGLE|META|GOOGLE|TIKTOK|TELEGRAM)_' } | ForEach-Object { [Environment]::SetEnvironmentVariable($_.Name, $null, "Process") }
}
if (Test-Path "$root\.env") {
  foreach ($line in Get-Content "$root\.env" -Encoding UTF8) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
      $k = $Matches[1]; $v = $Matches[2].Trim('"').Trim("'")
      # an .env kept from the Docker setup points at container names
      if ($v -match '://(ollama|voxcpm|imagegen|voiceclean)\b') { $v = $(if ($Matches[1] -eq "ollama") { "http://127.0.0.1:11434" } else { "" }) }
      [Environment]::SetEnvironmentVariable($k, $v, "Process")
    }
  }
}
$env:DATA_DIR = "$root\data"
$env:FONTS_DIR = "$root\data\fonts"
$env:PYTHONUTF8 = "1"
$py = "$root\.venv\Scripts\python.exe"
if (Test-Path "$root\runtime\python\python.exe") {  # installed with the setup program: its own Python and FFmpeg
  $py = "$root\runtime\python\python.exe"
  $env:PYTHONNOUSERSITE = "1"; $env:PYTHONHOME = $null; $env:PYTHONPATH = $null
}
