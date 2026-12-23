"""VoxCPM2 on any graphics card with Vulkan (Intel, AMD, NVIDIA), through llama.cpp's `llama-server`.

Same HTTP API as server.py, so the studio does not notice the difference, but the model is the compressed GGUF version
(ggml-org/VoxCPM2-GGUF, about 3.4 GB) and PyTorch is not used. Graphics built into the processor have no memory of their own:
they borrow normal RAM, so the free memory is checked before loading.

Limits of llama.cpp's VoxCPM2: a voice is cloned from the reference clip only (the transcript is not used), no denoiser.
The program and the model are never downloaded here.
"""

from __future__ import annotations

import atexit
import ctypes
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

LLAMA = Path(os.getenv("VOXCPM_LLAMA_SERVER", "llama-server"))
MODEL = Path(os.getenv("VOXCPM_GGUF", "VoxCPM2-Q8_0.gguf"))
MMPROJ = Path(os.getenv("VOXCPM_GGUF_SOUND", "mmproj-VoxCPM2-BF16.gguf"))
NEED_GB = float(os.getenv("VOXCPM_GPU_NEED_GB", "7"))  # measured peak on Iris Xe: 6.3 GB; also a hard limit: Windows refuses the voice program more than this
SPARE_GB = float(os.getenv("VOXCPM_GPU_SPARE_GB", "1"))  # must stay free for the other programs
IDLE_UNLOAD = float(os.getenv("VOXCPM_IDLE_UNLOAD", "300"))
QUEUE_WAIT = float(os.getenv("VOXCPM_QUEUE_WAIT", "1800"))
LOAD_WAIT = float(os.getenv("VOXCPM_LOAD_WAIT", "300"))
SPEAK_WAIT = float(os.getenv("VOXCPM_SPEAK_WAIT", "1150"))
LOG = Path(os.getenv("VOXCPM_GPU_LOG", "voxcpm-gpu.log"))
CONTEXT = os.getenv("VOXCPM_MAX_LENGTH", "2048")

app = FastAPI(title="XiaoEr VoxCPM2 service (graphics card)")
_lock = threading.Lock()  # one load / voice at a time
_state: dict = {"proc": None, "port": 0, "key": "", "gpu": None, "last_used": 0.0, "load_s": None, "busy": False, "error": None}


def _command(port: int, key_file: Path) -> list[str]:
    return [str(LLAMA), "-m", str(MODEL), "-mm", str(MMPROJ), "--host", "127.0.0.1", "--port", str(port), "--api-key-file", str(key_file),
            "-ngl", "99", "-np", "1", "-c", CONTEXT, "--cache-ram", "0", "--fit", "off", "--no-webui",
            "-b", "256", "-ub", "128", "--no-warmup", "-lv", "4"]  # small batches: less memory


def _model_present() -> bool:
    return MODEL.is_file() and MMPROJ.is_file()


def _running() -> bool:
    p = _state["proc"]
    return p is not None and p.poll() is None


def _rss_mb() -> float:
    try:
        import psutil

        p = psutil.Process(_state["proc"].pid) if _running() else psutil.Process()
        return round(p.memory_info().rss / 1e6, 1)
    except Exception:  # noqa: BLE001
        return -1.0


def _check_memory() -> None:
    """Windows only: really reserve the memory for a moment (the page file may grow, so the reported free amount is too low)."""
    if sys.platform != "win32" or NEED_GB <= 0:
        return
    k = ctypes.WinDLL("kernel32")
    k.VirtualAlloc.restype = ctypes.c_void_p
    k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong, ctypes.c_ulong]
    k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]
    a = k.VirtualAlloc(None, int((NEED_GB + SPARE_GB) * 1e9), 0x3000, 0x04)
    if not a:
        raise MemoryError(f"VoxCPM2 needs about {NEED_GB + SPARE_GB:g} GB of free memory (RAM and Windows page file) on the graphics card. Close other programs and try again.")
    k.VirtualFree(a, 0, 0x8000)


class _Basic(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32), ("min_ws", ctypes.c_size_t),
                ("max_ws", ctypes.c_size_t), ("processes", ctypes.c_uint32), ("affinity", ctypes.c_size_t), ("priority", ctypes.c_uint32),
                ("scheduling", ctypes.c_uint32)]


class _Limits(ctypes.Structure):
    _fields_ = [("basic", _Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


def _limit(proc: subprocess.Popen) -> None:
    """Windows only: a job object caps the program's memory and ends it together with this service, so it can never starve the PC."""
    if sys.platform != "win32" or NEED_GB <= 0:
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    if _state.get("job"):
        k.CloseHandle(_state["job"])
    job = _state["job"] = k.CreateJobObjectW(None, None)
    lim = _Limits()
    lim.basic.flags = 0x100 | 0x2000  # JOB_OBJECT_LIMIT_PROCESS_MEMORY | KILL_ON_JOB_CLOSE
    lim.process_memory = int(NEED_GB * 1e9)
    if not (k.SetInformationJobObject(job, 9, ctypes.byref(lim), ctypes.sizeof(lim)) and k.AssignProcessToJobObject(job, int(proc._handle))):  # type: ignore[attr-defined]
        raise OSError(ctypes.get_last_error(), "Windows did not accept the memory limit")


def _stop() -> None:
    p, _state["proc"] = _state["proc"], None
    if p is not None and p.poll() is None:
        p.kill()
        p.wait(20)


atexit.register(_stop)


def _call(path: str, body: dict | None = None, timeout: float = 5) -> bytes:
    req = urllib.request.Request(f"http://127.0.0.1:{_state['port']}{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {_state['key']}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - our own program on localhost
        return r.read()


def _gpu_name() -> str | None:
    """The card llama.cpp says it uses (from its log)."""
    try:
        after = LOG.read_text("utf-8", "replace").partition("using device Vulkan0 (")[2]
        return after.partition(") (")[0].strip()[:80] or None
    except OSError:
        return None


def _load() -> None:
    if _running():
        return
    _stop()
    if not _model_present():
        raise HTTPException(503, f"The VoxCPM2 graphics card model is not complete in {MODEL.parent} (see LOCAL_GPU_SETUP.md)")
    _check_memory()
    t = time.time()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        _state["port"] = s.getsockname()[1]
    _state["key"] = secrets.token_hex(16)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    key_file = LOG.with_suffix(".key")
    key_file.write_text(_state["key"])
    try:
        with LOG.open("wb") as out:
            _state["proc"] = subprocess.Popen(_command(_state["port"], key_file), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _limit(_state["proc"])
        while time.time() - t < LOAD_WAIT:
            if not _running():
                tail = LOG.read_text("utf-8", "replace")[-300:]
                raise RuntimeError(f"the graphics card version stopped while loading: {tail}")
            try:
                _call("/health")
                _state["load_s"], _state["gpu"] = round(time.time() - t, 1), _gpu_name()
                return
            except (OSError, urllib.error.URLError):
                time.sleep(0.5)
        raise TimeoutError(f"the graphics card version was not ready after {LOAD_WAIT:.0f} s")
    except BaseException:
        _stop()
        raise
    finally:
        key_file.unlink(missing_ok=True)


def _idle_watch() -> None:
    while True:
        time.sleep(15)
        if IDLE_UNLOAD > 0 and _running() and time.time() - _state["last_used"] > IDLE_UNLOAD and _lock.acquire(blocking=False):
            try:
                _stop()
            finally:
                _lock.release()


threading.Thread(target=_idle_watch, daemon=True).start()


class SynthRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    cfg_value: float = Field(default=2.0, ge=0.5, le=5.0)
    inference_timesteps: int = Field(default=10, ge=2, le=50)
    seed: int | None = None
    reference_wav_b64: str | None = None
    prompt_wav_b64: str | None = None  # accepted for the same API; the reference clip alone is used
    prompt_text: str | None = None
    normalize: bool = False
    denoise: bool = False


@app.get("/health")
def health() -> dict:
    return {"ok": True, "model": "ggml-org/VoxCPM2-GGUF", "model_dir": str(MODEL.parent), "model_present": _model_present(), "loaded": _running(),
            "busy": _state["busy"], "load_s": _state["load_s"], "idle_unload_s": IDLE_UNLOAD, "rss_mb": _rss_mb(), "device": "gpu", "sound_device": "gpu",
            "gpu_name": _state["gpu"], "engine": "llama.cpp (Vulkan)", "need_gb": NEED_GB, "allow_download": False, "last_error": _state["error"]}


def _guarded(wait: float, work):  # type: ignore[no-untyped-def]
    if not _lock.acquire(timeout=wait):
        raise HTTPException(429, "VoxCPM2 is busy with another request")
    try:
        out = work()
        _state["error"] = None
        return out
    except HTTPException:
        raise
    except urllib.error.HTTPError as e:
        _state["error"] = f"llama.cpp: {e.read()[:300].decode('utf-8', 'replace')}"
        raise HTTPException(500, _state["error"]) from e
    except Exception as e:  # noqa: BLE001 - tell the caller what went wrong
        if not isinstance(e, MemoryError):
            _stop()  # an unfinished voice must not keep the card busy
        _state["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        raise HTTPException(500, _state["error"]) from e
    finally:
        _state["busy"], _state["last_used"] = False, time.time()
        _lock.release()


@app.post("/load")
def load() -> dict:
    _guarded(QUEUE_WAIT, _load)
    return {"loaded": True, "load_s": _state["load_s"], "rss_mb": _rss_mb()}


@app.post("/unload")
def unload() -> dict:
    _guarded(60, _stop)
    return {"loaded": False, "rss_mb": _rss_mb()}


@app.post("/synthesize")
def synthesize(req: SynthRequest) -> Response:
    def work() -> Response:
        _state["busy"] = True
        was_loaded = _running()
        _load()
        body: dict = {"input": req.text, "cfg_scale": req.cfg_value, "flow_steps": min(req.inference_timesteps, 32),
                      "seed": -1 if req.seed is None else req.seed, "response_format": "wav"}
        ref = req.reference_wav_b64 or req.prompt_wav_b64
        if ref:
            body["speaker_ref_b64"] = ref
        t = time.time()
        wav = _call("/tts", body, SPEAK_WAIT)
        gen_s = time.time() - t
        with wave.open(io.BytesIO(wav)) as w:
            rate, audio_s = w.getframerate(), w.getnframes() / w.getframerate()
        if audio_s < 0.1:
            raise RuntimeError("the graphics card version returned no sound")
        return Response(wav, media_type="audio/wav", headers={
            "X-Gen-Seconds": f"{gen_s:.2f}", "X-Audio-Seconds": f"{audio_s:.2f}", "X-RTF": f"{gen_s / audio_s:.2f}", "X-RSS-MB": f"{_rss_mb():.0f}",
            "X-Load-Seconds": f"{0 if was_loaded else (_state['load_s'] or 0):.1f}", "X-Sample-Rate": str(rate)})

    return _guarded(QUEUE_WAIT, work)
