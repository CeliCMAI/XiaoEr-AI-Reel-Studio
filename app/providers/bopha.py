"""Bopha: an offline Khmer voice for the CPU (``kh-tts`` + ``kh-phonemizer``, MIT code by Sethar TyKun).

One female voice, a 64 MB Piper-style ONNX model, downloaded on request from a pinned revision and checked by SHA-256.
The package is young ("alpha") and its author says the sound can be a little robotic and rare sounds unclear, so Edge TTS
stays the default Khmer voice.

The voice is CC BY-SA 4.0 (trained on Google's OpenSLR 42 recordings). Its author asks everybody who shares audio made with
it to give credit and keep the same licence: ``ATTRIBUTION`` is written into every video's metadata and CREDITS.txt.
"""

from __future__ import annotations

import hashlib
import importlib.util
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..config import Settings
from . import ProviderError

REVISION = "0731d5be346c32d2b0dfa70a04a154fc27de0e25"
REPO = f"https://huggingface.co/sethartykun/kh-tts-bopha/resolve/{REVISION}"
MODEL = "km_KH-bopha-medium.onnx"
FILES = {  # name -> (bytes, sha256)
    MODEL: (63516051, "6703a5f66b7cdd164bd24e8a94a199bd92b18f319523a2524220ee04e9a6e0f0"),
    MODEL + ".json": (5564, "fec1704906f6cf9d70132bb624d555ae067096c7cb60b592afaadac7c2cf967f"),
}
LICENSE = "CC BY-SA 4.0"
ATTRIBUTION = ("Khmer narration: Bopha voice by Sethar TyKun (AI-generated voice), trained on Google's "
               "\"High quality TTS data for Khmer\" (OpenSLR 42), CC BY-SA 4.0")
NOTE = "Bopha (kh-tts): one offline female Khmer voice. It can sound a little robotic; listen before you publish."
LENGTH = 1.05  # kh-tts default: a bigger number is slower
PAUSE = 0.45  # seconds of silence after each sentence
_loaded: dict[str, Any] = {}


def models_dir(settings: Settings) -> Path:
    return settings.data_dir / "models" / "bopha"


def _installed() -> bool:
    return all(importlib.util.find_spec(m) for m in ("kh_tts", "kh_phonemizer", "onnxruntime"))


def status(settings: Settings) -> dict:
    installed = _installed()
    present = all((models_dir(settings) / name).exists() for name in FILES)
    reason = ("" if installed and present else "kh-tts is not installed (pip install -r requirements.txt)" if not installed
              else "The Bopha voice is not downloaded yet (Voices page, 64 MB)")
    return {"installed": installed, "downloaded": present, "ready": installed and present, "reason": reason,
            "size_mb": round(FILES[MODEL][0] / 1e6), "license": LICENSE, "attribution": ATTRIBUTION, "note": NOTE}


def download(settings: Settings, check: Callable[[], None] | None = None) -> dict:
    """Fetch the pinned voice files; a file whose SHA-256 differs is never kept."""
    from ..net import download as fetch

    d = models_dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    for name, (size, sha) in FILES.items():
        dest = d / name
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
            continue
        tmp = d / (name + ".part")
        fetch(f"{REPO}/{name}", tmp, limit_bytes=size + 1024, deadline_s=900, check=check)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
            tmp.unlink(missing_ok=True)
            raise ProviderError(f"The Bopha voice download is damaged or was changed ({name}); retry")
        tmp.replace(dest)
    _loaded.clear()
    return status(settings)


def require(settings: Settings, lang: str) -> None:
    if lang != "km":
        raise ProviderError("The Bopha voice only speaks Khmer. Use Edge TTS or Piper for other languages.")
    st = status(settings)
    if not st["ready"]:
        raise ProviderError(st["reason"])


def _engine(settings: Settings) -> Any:
    model = str(models_dir(settings) / MODEL)
    if model not in _loaded:
        from kh_tts import KhmerTTS  # type: ignore[import-not-found]

        _loaded.clear()
        _loaded[model] = KhmerTTS(model)  # a path, so kh-tts never downloads anything itself
    return _loaded[model]


def synthesize(settings: Settings, text: str, lang: str, rate: int, path: Path,
               check: Callable[[], None] | None = None):  # type: ignore[no-untyped-def]
    """WAV narration + sentence timings (each sentence is spoken on its own, so its length is known)."""
    import numpy as np

    from ..media.captions import split_sentences
    from ..media.ffmpeg import media_info
    from .tts import TTSResult

    require(settings, lang)
    try:
        engine = _engine(settings)
        hz = int(engine.sample_rate)
        parts, spans, silent, t = [], [], False, 0.0
        for sentence in split_sentences(text) or [text]:
            if check:
                check()
            audio = engine.synthesize(sentence, speed=round(LENGTH / max(0.5, 1 + rate / 100), 3), pause=PAUSE)
            if not len(audio):  # nothing readable, e.g. only an emoji
                silent = True
                continue
            d = len(audio) / hz
            spans.append((t, t + max(0.1, d - PAUSE), sentence))
            parts.append((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            t += d
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, IndexError) as e:
        raise ProviderError(f"The Bopha voice failed ({type(e).__name__}: {str(e)[:150]})") from e
    if not parts:
        raise ProviderError("The Bopha voice found no Khmer text it can read")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        for b in parts:
            w.writeframes(b)
    # a skipped sentence has no time of its own: proportional captions keep its text visible
    return TTSResult(path, media_info(path).duration, [] if silent else spans, [])
