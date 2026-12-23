"""Prepare the folder that goes into the setup program, from an allow-list, and refuse to continue if anything private is in it.

python installer/stage.py <new empty stage folder> <ffmpeg bin folder>
"""

from __future__ import annotations

import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE, FFMPEG = Path(sys.argv[1]), Path(sys.argv[2])
BASE = Path(sys.base_prefix)  # the Python 3.12 installation behind .venv
SITE = Path(sys.prefix) / "Lib" / "site-packages"
SYSTEM32 = Path("C:/Windows/System32")
SCRIPTS = ("env.ps1", "start.ps1", "stop.ps1", "auth.ps1", "check-hardware.ps1", "host-helper.ps1", "start-local-ai.ps1", "lib")
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", "*.map")


def copy(src: Path, dest: str) -> None:
    target = STAGE / dest
    target.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, target, ignore=SKIP, dirs_exist_ok=True)
    else:
        shutil.copy2(src, target)


def python_runtime() -> None:
    for name in ("python.exe", "pythonw.exe", "python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt", "DLLs"):
        copy(BASE / name, f"runtime/python/{name}")
    for name in ("msvcp140.dll", "msvcp140_1.dll"):  # Microsoft Visual C++ runtime, needed by onnxruntime and ctranslate2
        copy(SYSTEM32 / name, f"runtime/python/{name}")
    drop = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "__pycache__"}
    for item in (BASE / "Lib").iterdir():
        if item.name not in drop:
            copy(item, f"runtime/python/Lib/{item.name}")
    for item in SITE.iterdir():
        if item.name not in ("pip", "__pycache__") and not item.name.startswith("pip-"):
            copy(item, f"runtime/python/Lib/site-packages/{item.name}")
    for f in STAGE.rglob("direct_url.json"):  # records where a package was installed from on this PC
        f.unlink()


def notices() -> None:
    rows = ["XiaoEr AI Reel Studio includes these third-party programs and packages.", "",
            "FFmpeg (GPL-3.0 build by gyan.dev) - runtime\\ffmpeg\\LICENSE - source: https://ffmpeg.org and https://www.gyan.dev/ffmpeg/builds/",
            "Python 3.12 (PSF License) - runtime\\python\\LICENSE.txt - https://www.python.org",
            "Microsoft Visual C++ runtime (Microsoft Software License)",
            "Microsoft Edge WebView2 SDK 1.0.4402.50 (BSD-style licence) - licenses\\webview2 - https://www.nuget.org/packages/Microsoft.Web.WebView2",
            "Noto Sans Khmer (SIL Open Font License 1.1) - https://github.com/google/fonts/tree/main/ofl/notosanskhmer", "",
            "Python packages (full licence texts: runtime\\python\\Lib\\site-packages\\*.dist-info):", ""]
    for d in sorted(metadata.distributions(path=[str(SITE)]), key=lambda x: (x.metadata["Name"] or "").lower()):
        m = d.metadata
        if m["Name"] == "pip":
            continue
        lic = m.get("License-Expression") or next((c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License ::")), "")
        lic = lic or (m.get("License") or "see package").splitlines()[0][:80]
        rows.append(f"{m['Name']} {d.version} - {lic}")
    (STAGE / "THIRD-PARTY-NOTICES.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")


def icon() -> None:
    from PIL import Image

    im = Image.open(ROOT / "frontend/public/logo_xiaoer_ai_reel_studio.png").convert("RGBA")
    side = max(im.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    square.save(STAGE / "xiaoer.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])


def check_private() -> None:
    """Nothing from this PC may ship: keys, tokens, databases, media, or its user name in a path."""
    env = ROOT / ".env"
    secrets = [m[1].strip().encode() for m in re.finditer(r"(?m)^\s*\w*(?:KEY|TOKEN|SECRET|PASS)\w*\s*=(.*)$", env.read_text("utf-8")) if len(m[1].strip()) > 7] if env.exists() else []
    home = Path.home().name.encode()
    patterns = [re.compile(rb"\b\d{8,11}:AA[A-Za-z0-9_-]{33}\b"), re.compile(rb"\bAIza[0-9A-Za-z_-]{35}\b"),
                re.compile(rb"(?i)users[\\/]+" + re.escape(home) + rb"\b")]
    bad = []
    for f in STAGE.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(STAGE).as_posix()
        if f.name in (".env", "secret.key", "studio.db") or f.suffix in (".db", ".sqlite", ".mp4", ".wav") and "site-packages" not in rel:
            bad.append(f"{rel}: private kind of file")
        b = f.read_bytes()
        if any(s in b for s in secrets):
            bad.append(f"{rel}: contains a key from .env")
        if not rel.startswith("runtime/ffmpeg/"):
            public = "/yt_dlp/extractor/" in rel  # yt-dlp ships the public Google keys of websites; .env keys are still searched there
            bad += [f"{rel}: matches {p.pattern[:40]!r}" for p in patterns if not (public and b"AIza" in p.pattern) and p.search(b)]
    if bad:
        sys.exit("STOPPED, private content found:\n" + "\n".join(bad[:30]))
    print(f"private-content check passed ({len(secrets)} known keys searched)")


if STAGE.exists() and any(STAGE.iterdir()):
    sys.exit(f"{STAGE} is not empty")
STAGE.mkdir(parents=True, exist_ok=True)
copy(ROOT / "app", "app")
copy(ROOT / "frontend/dist", "frontend/dist")
for name in SCRIPTS:
    copy(ROOT / "scripts" / name, f"scripts/{name}")
copy(ROOT / "installer/launch.ps1", "scripts/launch.ps1")
for name in ("server.py", "lowmem.py", "gpu_server.py"):  # used only when the owner sets up VoxCPM2 (LOCAL_GPU_SETUP.md)
    copy(ROOT / "services/voxcpm" / name, f"services/voxcpm/{name}")
copy(ROOT / "installer/env.template", "env.template")
copy(ROOT / "data/fonts/NotoSansKhmer.ttf", "data/fonts/NotoSansKhmer.ttf")
for name in ("USER_GUIDE.md", "USER_GUIDE_KM.md"):
    copy(ROOT / name, name)
for name in ("ffmpeg.exe", "ffprobe.exe"):
    copy(FFMPEG / name, f"runtime/ffmpeg/{name}")
copy(FFMPEG.parent / "LICENSE", "runtime/ffmpeg/LICENSE")
for name in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"):
    copy(ROOT / "installer/webview2" / name, name)
for name in ("LICENSE.txt", "NOTICE.txt"):
    copy(ROOT / "installer/webview2" / name, f"licenses/webview2/{name}")
python_runtime()
notices()
icon()
check_private()
files = [f for f in STAGE.rglob("*") if f.is_file()]
print(f"{len(files)} files, {sum(f.stat().st_size for f in files) / 1024**2:.0f} MB, longest path {max(len(f.relative_to(STAGE).as_posix()) for f in files)}")
