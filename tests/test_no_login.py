"""STUDIO_NO_LOGIN: the owner's own computer needs no login; nobody else gets in."""
import pytest
from fastapi.testclient import TestClient

from app.db import session
from app.main import create_app
from app.schemas import RenderOptions

LOCAL = "http://localhost:8091"


@pytest.fixture
def local(settings, monkeypatch):
    monkeypatch.setenv("STUDIO_NO_LOGIN", "1")
    with session(settings) as c:
        c.execute("INSERT INTO studio_users(username,email,full_name,lang,role,enabled,password_hash,created) VALUES('boss','b@example.org','Boss','en','super_admin',1,'x',0)")
    app = create_app()

    def make(base=LOCAL, host="127.0.0.1", **headers):
        return TestClient(app, base_url=base, client=(host, 5000), headers={"origin": base} | headers)

    return make


def test_this_computer_needs_no_login(local):
    c = local()
    me = c.get("/api/auth/me").json()
    assert me["user"]["username"] == "boss" and me["no_login"] and not me["setup"]
    assert c.get("/api/jobs").status_code == 200
    assert c.get("/api/telegram").status_code == 200  # owner-only page


def test_licenses_and_accounts_are_closed(local):
    c = local(**{"x-xiaoer-session": "1"})
    for path in ("/api/admin/licenses", "/api/auth/licenses", "/api/auth/users", "/api/auth/subscription"):
        assert c.get(path).status_code == 404, path
    assert c.post("/api/admin/licenses/generate", json={}).status_code == 404
    assert c.post("/api/auth/register", json={}).status_code == 404


def test_everyone_else_still_needs_a_session(local):
    assert local(host="192.168.1.20").get("/api/jobs").status_code == 401
    assert local(base="https://studio.example").get("/api/jobs").status_code == 401
    assert local(**{"x-forwarded-for": "192.168.1.20"}).get("/api/jobs").status_code == 401
    assert local(**{"sec-fetch-site": "cross-site", "sec-fetch-mode": "no-cors"}).get("/api/jobs").status_code == 401
    evil = local()
    assert evil.post("/api/jobs", headers={"origin": "https://evil.example"}).status_code == 403


def test_off_by_default(local, monkeypatch):
    monkeypatch.delenv("STUDIO_NO_LOGIN")
    c = local()
    assert c.get("/api/jobs").status_code == 401
    assert c.get("/api/auth/me").json()["no_login"] is False


def test_default_watermark():
    assert RenderOptions().brand.watermark_text == "Power by NEKOFLY"
    assert RenderOptions.model_validate({"brand": {"watermark_text": ""}}).brand.watermark_text == ""
