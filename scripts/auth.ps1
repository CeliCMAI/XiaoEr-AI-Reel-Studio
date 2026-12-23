# Create or reset a login:  scripts\auth.ps1 [USERNAME]
param([string]$User = "")
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot\env.ps1"
if ($User) { & $py -m app.auth $User } else { & $py -m app.auth }
