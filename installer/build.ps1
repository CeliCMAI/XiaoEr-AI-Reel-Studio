# Build release\XiaoEr-Setup-<version>.exe. Needs Install.cmd to have run on this PC, and Inno Setup 6.
# Build the interface first when frontend\src changed: npm.cmd run build (in frontend).
# -Test: a quick build with its own identity, to try it next to an installed copy.
param([string]$Version, [switch]$Test, [string]$Stage = "$env:TEMP\xiaoer-stage-$(Get-Date -Format yyyyMMddHHmmss)")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Version) { $Version = [regex]::Match((Get-Content "$root\app\config.py" -Raw), '(?m)^VERSION = "([\d.]+)"').Groups[1].Value }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 is not installed (https://jrsoftware.org/isinfo.php)" }
$ffmpeg = Split-Path -Parent (Get-Command ffmpeg).Source
if (-not (Test-Path "$ffmpeg\ffprobe.exe") -or -not (Test-Path "$(Split-Path -Parent $ffmpeg)\LICENSE")) { throw "FFmpeg with its LICENSE file was not found next to $ffmpeg" }
(Get-Process -Id $PID).PriorityClass = "BelowNormal"  # keep the PC usable, and running renders fast
& "$root\.venv\Scripts\python.exe" -X utf8 "$PSScriptRoot\stage.py" $Stage $ffmpeg
if ($LASTEXITCODE -ne 0) { throw "Preparing the files failed" }
# XiaoEr.exe, the app window
$info = "$Stage-version.cs"
Set-Content $info "[assembly: System.Reflection.AssemblyVersion(`"$Version.0`")]" -Encoding utf8
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ /warnaserror+ /codepage:65001 `
  "/out:$Stage\XiaoEr.exe" "/win32icon:$Stage\xiaoer.ico" "/win32manifest:$PSScriptRoot\app\XiaoEr.manifest" `
  "/reference:$PSScriptRoot\webview2\Microsoft.Web.WebView2.Core.dll" "/reference:$PSScriptRoot\webview2\Microsoft.Web.WebView2.WinForms.dll" `
  /reference:System.dll /reference:System.Core.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll "$PSScriptRoot\app\XiaoEr.cs" $info
if ($LASTEXITCODE -ne 0) { throw "Compiling XiaoEr.exe failed" }
Remove-Item $info
$name = $(if ($Test) { "XiaoEr-TEST-Setup-$Version" } else { "XiaoEr-Setup-$Version" })
$out = $(if ($Test) { "$Stage-out" } else { "$root\release" })
$extra = @($(if ($Test) { "/DTest" }))
& $iscc /Qp @extra "/DName=$name" "/DStage=$Stage" "/DVersion=$Version" "/DOut=$out" "$PSScriptRoot\xiaoer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
$exe = Get-Item "$out\$name.exe"
"{0}  {1:n0} MB" -f $exe.FullName, ($exe.Length / 1MB)
"SHA-256 $((Get-FileHash $exe.FullName).Hash)"
"Prepared files (can be deleted): $Stage"
