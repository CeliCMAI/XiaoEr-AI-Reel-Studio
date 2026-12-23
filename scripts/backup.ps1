# Stop the studio first. Zips data\ (without models and logs) and .env into backups\.
$root = Split-Path -Parent $PSScriptRoot
if (Test-Path "$root\data\studio.pid") { throw "Run Stop.cmd first." }
New-Item -ItemType Directory -Force "$root\backups" | Out-Null
$zip = "$root\backups\xiaoer-data-$(Get-Date -Format yyyyMMdd-HHmmss).zip"
$items = @(Get-ChildItem "$root\data" | Where-Object { $_.Name -notin "models","logs" } | ForEach-Object FullName)
if (Test-Path "$root\.env") { $items += "$root\.env" }
Compress-Archive -Path $items -DestinationPath $zip
Write-Host "Backup written: $zip (it contains your keys: keep it private)"
