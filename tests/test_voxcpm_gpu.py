"""The graphics card voice service against a small stand-in for llama-server (no model, no GPU)."""

import importlib.util
import sys
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FAKE = """
import io, json, sys, wave
from http.server import BaseHTTPRequestHandler, HTTPServer
key = open(sys.argv[2]).read()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, data):
        self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self): self.send(200, b"{}")
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers["Authorization"] != "Bearer " + key: return self.send(401, b"no key")
        if body["input"] == "bad": return self.send(400, b"refused text")
        open(sys.argv[3], "w", encoding="utf-8").write(json.dumps(body))
        b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(bytes(96000)); w.close()
        self.send(200, b.getvalue())
print("using device Vulkan0 (Test(R) Graphics) (unknown id)", flush=True)
HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


@pytest.fixture
def svc(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("gpu_server", Path(__file__).parents[1] / "services/voxcpm/gpu_server.py")
    m = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "gpu_server", m)  # pydantic looks its annotations up here
    spec.loader.exec_module(m)
    fake = tmp_path / "fake.py"
    fake.write_text(textwrap.dedent(FAKE), encoding="utf-8")
    for name in ("MODEL", "MMPROJ"):
        f = tmp_path / name
        f.write_bytes(b"x")
        monkeypatch.setattr(m, name, f)
    monkeypatch.setattr(m, "LOG", tmp_path / "gpu.log")
    monkeypatch.setattr(m, "NEED_GB", 0.5)
    monkeypatch.setattr(m, "SPARE_GB", 0)
    monkeypatch.setattr(m, "_command", lambda port, key: [sys.executable, str(fake), str(port), str(key), str(tmp_path / "body.json")])
    m.tmp = tmp_path
    yield m
    m._stop()


def test_speaks_and_unloads(svc):
    import json

    c = TestClient(svc.app)
    assert c.get("/health").json()["loaded"] is False
    r = c.post("/synthesize", json={"text": "(calm)សួស្តី", "seed": 7, "inference_timesteps": 50, "reference_wav_b64": "QUJD"})
    assert r.status_code == 200 and r.content.startswith(b"RIFF") and r.headers["x-audio-seconds"] == "1.00"
    body = json.loads((svc.tmp / "body.json").read_text("utf-8"))
    assert body["input"] == "(calm)សួស្តី" and body["seed"] == 7 and body["flow_steps"] == 32 and body["speaker_ref_b64"] == "QUJD"
    h = c.get("/health").json()
    assert h["loaded"] and h["device"] == "gpu" and h["gpu_name"] == "Test(R) Graphics"
    assert not (svc.tmp / "gpu.key").exists()  # the key does not stay on disk
    proc = svc._state["proc"]
    assert c.post("/unload").json()["loaded"] is False and proc.poll() is not None


def test_errors_are_clear(svc, monkeypatch):
    c = TestClient(svc.app)
    r = c.post("/synthesize", json={"text": "bad"})
    assert r.status_code == 500 and "refused text" in r.text
    c.post("/unload")
    monkeypatch.setattr(svc, "_command", lambda port, key: [sys.executable, "-c", "print('no graphics'); raise SystemExit(3)"])
    r = c.post("/load")
    assert r.status_code == 500 and "no graphics" in r.text and c.get("/health").json()["loaded"] is False
    svc.MODEL.unlink()
    assert c.get("/health").json()["model_present"] is False and c.post("/load").status_code == 503


@pytest.mark.skipif(sys.platform != "win32", reason="Windows memory check")
def test_too_little_memory_starts_nothing(svc, monkeypatch):
    monkeypatch.setattr(svc, "NEED_GB", 100000)
    r = TestClient(svc.app).post("/load")
    assert r.status_code == 500 and "free memory" in r.text and svc._state["proc"] is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows memory limit")
def test_memory_limit_is_enforced(svc, monkeypatch):
    monkeypatch.setattr(svc, "_command", lambda port, key: [sys.executable, "-c", "import time; time.sleep(1); x = bytearray(900_000_000); print('too much')"])
    r = TestClient(svc.app).post("/load")
    assert r.status_code == 500 and "MemoryError" in r.text and "too much" not in r.text.split("MemoryError")[-1]
