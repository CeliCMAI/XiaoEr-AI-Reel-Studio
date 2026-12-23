"""Bopha offline Khmer voice (kh-tts engine mocked; no model download)."""
from __future__ import annotations

import hashlib
import json
import types

import numpy as np
import pytest

KM = "សួស្តី។ នេះជាការសាកល្បង។"


@pytest.fixture()
def fake_bopha(settings, monkeypatch):
    from app.providers import bopha

    d = bopha.models_dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    for name in bopha.FILES:
        (d / name).write_bytes(b"x")
    calls = []

    def speak(text, speed, pause):
        calls.append((text, speed))
        return np.zeros(0 if text == "🙂" else 22050, dtype=np.float32)

    monkeypatch.setattr(bopha, "_installed", lambda: True)
    monkeypatch.setattr(bopha, "_engine", lambda s: types.SimpleNamespace(sample_rate=22050, synthesize=speak))
    return calls


def test_status_needs_package_and_voice(settings, monkeypatch):
    from app.providers import bopha

    monkeypatch.setattr(bopha, "_installed", lambda: False)
    assert "not installed" in bopha.status(settings)["reason"]
    monkeypatch.setattr(bopha, "_installed", lambda: True)
    st = bopha.status(settings)
    assert not st["ready"] and "not downloaded" in st["reason"] and "CC BY-SA 4.0" in st["attribution"]


def test_sentence_timings_speed_and_khmer_only(settings, fake_bopha, tmp_path):
    from app.providers import ProviderError, bopha

    res = bopha.synthesize(settings, KM, "km", 25, tmp_path / "n.wav")
    assert abs(res.duration - 2.0) < 0.05
    assert [(round(a, 2), round(b, 2)) for a, b, _ in res.sentences] == [(0.0, 0.55), (1.0, 1.55)]
    assert len(fake_bopha) == 2 and fake_bopha[0][1] == 0.84  # +25 % -> shorter sounds
    with pytest.raises(ProviderError, match="only speaks Khmer"):
        bopha.synthesize(settings, "Hello", "en", 0, tmp_path / "e.wav")


def test_unreadable_text(settings, fake_bopha, tmp_path):
    from app.providers import ProviderError, bopha

    res = bopha.synthesize(settings, "សួស្តី។\n🙂", "km", 0, tmp_path / "n.wav")
    assert res.sentences == [] and res.duration > 0.9  # proportional captions keep the skipped text
    with pytest.raises(ProviderError, match="no Khmer text"):
        bopha.synthesize(settings, "🙂", "km", 0, tmp_path / "x.wav")


def test_changed_download_is_refused(settings, monkeypatch):
    from app import net
    from app.providers import ProviderError, bopha

    good = b"voice"
    monkeypatch.setattr(bopha, "FILES", {"a.onnx": (5, hashlib.sha256(good).hexdigest())})
    monkeypatch.setattr(bopha, "MODEL", "a.onnx")
    monkeypatch.setattr(net, "download", lambda url, dest, **k: dest.write_bytes(b"other"))
    with pytest.raises(ProviderError, match="damaged"):
        bopha.download(settings)
    assert not list(bopha.models_dir(settings).iterdir())
    monkeypatch.setattr(net, "download", lambda url, dest, **k: dest.write_bytes(good))
    bopha.download(settings)
    assert (bopha.models_dir(settings) / "a.onnx").read_bytes() == good


def test_api_reports_and_previews(client, fake_bopha):
    caps = client.get("/api/capabilities").json()["tts"]
    assert caps["bopha"]["ready"] and caps["offline_khmer"]["enabled"] is True
    r = client.post("/api/tts/preview", json={"text": KM, "lang": "km", "provider": "bopha"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"


def _render(client, settings, run_jobs, lang):
    scene = {"id": "s1", "narration": KM if lang == "km" else "Hello there.", "visual_prompt": "sea", "duration": 3, "template": "ocean"}
    r = client.post("/api/render/story", json={"title": "b", "storyboard": {"title": "b", "lang": lang, "scenes": [scene]},
                                               "options": {"quality": "preview", "voice": {"provider": "bopha"}}})
    assert r.status_code < 300, r.text
    run_jobs()
    job = client.get(f"/api/jobs/{r.json()['id']}").json()
    assert job["status"] == "done", job
    out = settings.jobs_dir / job["id"] / "out"
    return json.loads((out / "metadata.json").read_text(encoding="utf-8")), out / "CREDITS.txt"


@pytest.mark.slow
def test_render_credits_the_voice(client, settings, run_jobs, fake_bopha):
    from app.providers import bopha

    meta, credits = _render(client, settings, run_jobs, "km")
    assert meta["providers"]["voice"] == "bopha:kh-tts" and "Bopha" in meta["caption_timing"]
    assert meta["voice"]["ai_generated_voice"] is True and meta["voice"]["license"] == "CC BY-SA 4.0"
    assert bopha.ATTRIBUTION in credits.read_text(encoding="utf-8")


@pytest.mark.slow
def test_english_reel_uses_edge_and_says_so(client, settings, run_jobs, fake_bopha, fake_tts):
    meta, credits = _render(client, settings, run_jobs, "en")
    assert meta["providers"]["voice"].startswith("edge:") and "only speaks Khmer" in meta["voice_notes"][0]
    assert "voice" not in meta and not credits.exists() and not fake_bopha
