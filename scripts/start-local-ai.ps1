# Start (or stop) the native GPU services on Windows, without Docker:
#   comfyui   ComfyUI portable (NVIDIA build) on http://127.0.0.1:8188  -> local AI video (Wan 2.1 T2V 1.3B template)
#   voxcpm    services\voxcpm\server.py on http://127.0.0.1:8100           -> VoxCPM2 speech (int8 language model, 4 GB cards)
#   imagegen  services\imagegen\server.py on http://127.0.0.1:8110       -> AI pictures (posters, character sheets, scenes)
# All bind to localhost only. Ollama for Windows runs as its own tray app on 127.0.0.1:11434.
# Nothing is downloaded here; see LOCAL_GPU_SETUP.md for the one-time setup (owner-approved downloads).
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\start-local-ai.ps1                 # all services
#   powershell -ExecutionPolicy Bypass -File scripts\start-local-ai.ps1 -Services comfyui
#   powershell -ExecutionPolicy Bypass -File scripts\start-local-ai.ps1 -Stop
param(
  [string]$LocalAiRoot = "",
  [string[]]$Services = @("comfyui", "imagegen", "voxcpm"),
  [string]$ComfyArgs = "",
  [switch]$Stop
)
. "$PSScriptRoot\lib\xiaoer-common.ps1"
$root = Get-XiaoErRoot
if (-not $LocalAiRoot) { $LocalAiRoot = Join-Path (Split-Path -Parent $root) "xiaoer-local-ai" }
$Services = @($Services | ForEach-Object { $_ -split "," } | Where-Object { $_ })  # "-File ... -Services a,b" arrives as one text
$logs = Join-Path $root "data\logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$pidDir = Join-Path $LocalAiRoot "pids"
New-Item -ItemType Directory -Force -Path $pidDir | Out-Null

function Stop-LocalService([string]$name) {
  $pf = Join-Path $pidDir "$name.pid"
  if (-not (Test-Path $pf)) { Write-XiaoErLog "${name}: not started by this script" "local-ai"; return }
  $id = [int](Get-Content $pf)
  $p = Get-Process -Id $id -ErrorAction SilentlyContinue
  # Windows reuses process numbers: only a program from the local AI folder is stopped, together with its child processes
  # (the image service's python.exe is a launcher; the server itself runs in a child).
  if ($p -and $p.Path -and $p.Path.StartsWith($LocalAiRoot, [StringComparison]::OrdinalIgnoreCase)) {
    $null = & taskkill.exe /PID $id /T /F
    if ($LASTEXITCODE -ne 0) { Write-XiaoErLog "${name}: could not be stopped (pid $id)" "local-ai"; return }
    Write-XiaoErLog "${name}: stopped (pid $id)" "local-ai"
  } else { Write-XiaoErLog "${name}: was not running any more" "local-ai" }
  Remove-Item $pf -Force
}

function Test-Url([string]$url) {
  try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 $url; return $true } catch { return $false }
}

function Start-LocalService([string]$name, [string]$exe, [string[]]$argList, [string]$workDir, [string]$health, [hashtable]$envVars) {
  if (Test-Url $health) { Write-XiaoErLog "${name}: already running ($health)" "local-ai"; return $true }
  if (-not (Test-Path $exe)) { Write-XiaoErLog "${name}: missing $exe (see LOCAL_GPU_SETUP.md)" "local-ai"; return $false }
  foreach ($k in $envVars.Keys) { Set-Item -Path "Env:$k" -Value $envVars[$k] }
  $p = Start-Process -FilePath $exe -ArgumentList $argList -WorkingDirectory $workDir -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.err.log")
  Set-Content -Path (Join-Path $pidDir "$name.pid") -Value $p.Id
  $deadline = (Get-Date).AddSeconds(600)
  while ((Get-Date) -lt $deadline) {
    if ($p.HasExited) { Write-XiaoErLog "${name}: exited with code $($p.ExitCode); see data\logs\$name.err.log" "local-ai"; return $false }
    if (Test-Url $health) { Write-XiaoErLog "${name}: ready on $health (pid $($p.Id))" "local-ai"; return $true }
    Start-Sleep -Seconds 2
  }
  Write-XiaoErLog "${name}: not healthy after 600 s; see data\logs\$name.err.log" "local-ai"
  return $false
}

if ($Stop) { foreach ($s in $Services) { Stop-LocalService $s }; exit 0 }

$ok = $true
if ($Services -contains "comfyui") {
  $cu = Join-Path $LocalAiRoot "ComfyUI_windows_portable"
  $a = @("-s", "ComfyUI\main.py", "--windows-standalone-build", "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch")
  if ($ComfyArgs) { $a += $ComfyArgs.Split(" ", [StringSplitOptions]::RemoveEmptyEntries) }
  $ok = (Start-LocalService "comfyui" (Join-Path $cu "python_embeded\python.exe") $a $cu "http://127.0.0.1:8188/system_stats" @{}) -and $ok
}
if ($Services -contains "imagegen") {
  $py = Join-Path $LocalAiRoot "imagegen-venv\Scripts\python.exe"
  $envs = @{
    IMAGEGEN_DEVICE = $(if ($env:IMAGEGEN_DEVICE) { $env:IMAGEGEN_DEVICE } else { "auto" })
    IMAGEGEN_OFFLOAD = $(if ($env:IMAGEGEN_OFFLOAD) { $env:IMAGEGEN_OFFLOAD } else { "none" })
    IMAGEGEN_MODEL_DIR = Join-Path $root "data\models\LCM_Dreamshaper_v7"
    HF_HUB_OFFLINE = "1"
  }
  $a = @("-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8110")
  $ok = (Start-LocalService "imagegen" $py $a (Join-Path $root "services\imagegen") "http://127.0.0.1:8110/health" $envs) -and $ok
}
if ($Services -contains "voxcpm") {
  $py = Join-Path $LocalAiRoot "voxcpm-venv\Scripts\python.exe"
  # without an NVIDIA card the voice service runs on the processor: slow, about 8 GB of memory (RAM and page file)
  $device = $(if ($env:VOXCPM_DEVICE) { $env:VOXCPM_DEVICE } elseif (Get-NvidiaGpu) { "cuda" } else { "cpu" })
  $envs = @{
    VOXCPM_DEVICE = $device; VOXCPM_THREADS = $(if ($env:VOXCPM_THREADS) { $env:VOXCPM_THREADS } else { [string][Math]::Max(1, [int]([Environment]::ProcessorCount / 2)) }); VOXCPM_LOWMEM = $(if ($device -eq "cpu") { "bf16" } else { "int8-lm" }); VOXCPM_MAX_LENGTH = $(if ($device -eq "cpu") { "1024" } else { "2048" }); VOXCPM_IDLE_UNLOAD = "300"
    VOXCPM_MODEL_DIR = Join-Path $root "data\models\VoxCPM2"
    HF_HUB_OFFLINE = "1"; PYTHONUTF8 = "1"
  }
  if ($device -eq "cpu") {  # measured on Windows: 7.8 GB instead of 9.5 GB, and 14 instead of 18 times slower than real time
    $envs += @{ VOXCPM_FP32_SCOPES = "feat_decoder."; MIMALLOC_PURGE_DELAY = "0"; MIMALLOC_ARENA_EAGER_COMMIT = "0"; MIMALLOC_EAGER_COMMIT = "0"
      MIMALLOC_ARENA_RESERVE = "0"; MIMALLOC_PURGE_DECOMMITS = "1" }
  }
  # Intel graphics (optional folder with the Intel build of PyTorch): only the sound step runs there. Experimental: only with VOXCPM_SOUND_DEVICE=xpu.
  $intel = Join-Path $LocalAiRoot "voxcpm-xpu-venv\Scripts\python.exe"
  if ($device -eq "cpu" -and $env:VOXCPM_SOUND_DEVICE -eq "xpu" -and (Test-Path $intel)) {
    $py = $intel
    $cache = Join-Path $LocalAiRoot "gpu-cache"  # without it every start prepares the graphics again for about 4 minutes
    New-Item -ItemType Directory -Force -Path "$cache\sycl", "$cache\neo" | Out-Null
    $envs += @{ VOXCPM_SOUND_DEVICE = "xpu"; SYCL_CACHE_PERSISTENT = "1"; SYCL_CACHE_DIR = "$cache\sycl"; NEO_CACHE_PERSISTENT = "1"; NEO_CACHE_DIR = "$cache\neo" }
  } else { $envs += @{ VOXCPM_SOUND_DEVICE = "" } }
  # Graphics card without NVIDIA (Intel, AMD): the compressed model through llama.cpp and Vulkan. VOXCPM_ENGINE=cpu keeps the processor version.
  $llama = Join-Path $LocalAiRoot "llama-vulkan-b13604\llama-server.exe"
  $gguf = Join-Path $root "data\models\VoxCPM2-GGUF"
  $module = "server:app"
  if ($device -eq "cpu" -and $env:VOXCPM_ENGINE -ne "cpu" -and (Test-Path $llama) -and (Test-Path "$gguf\VoxCPM2-Q8_0.gguf") -and (Test-Path "$gguf\mmproj-VoxCPM2-BF16.gguf")) {
    $py = Join-Path $LocalAiRoot "voxcpm-venv\Scripts\python.exe"
    $module = "gpu_server:app"
    $envs += @{ VOXCPM_LLAMA_SERVER = $llama; VOXCPM_GGUF = "$gguf\VoxCPM2-Q8_0.gguf"; VOXCPM_GGUF_SOUND = "$gguf\mmproj-VoxCPM2-BF16.gguf"; VOXCPM_GPU_LOG = "$logs\voxcpm-gpu.log" }
  }
  $a = @("-m", "uvicorn", $module, "--host", "127.0.0.1", "--port", "8100")
  $ok = (Start-LocalService "voxcpm" $py $a (Join-Path $root "services\voxcpm") "http://127.0.0.1:8100/health" $envs) -and $ok
}
if (-not $ok) { exit 1 }
