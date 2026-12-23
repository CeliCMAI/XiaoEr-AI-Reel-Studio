"""First start of an installed studio: an owner exists for the no-login mode, and only then."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _owners(settings) -> list[str]:
    from app.db import session

    with session(settings) as c:
        return [r["username"] for r in c.execute("SELECT username FROM studio_users WHERE role='super_admin'")]


def test_owner_is_made_once_and_works_without_login(settings, monkeypatch):
    from app import firstrun
    from app.main import create_app

    monkeypatch.setenv("STUDIO_NO_LOGIN", "1")
    assert firstrun.ensure_owner() is True and firstrun.ensure_owner() is False
    assert _owners(settings) == ["owner"]
    with TestClient(create_app(), base_url="http://127.0.0.1", client=("127.0.0.1", 5000)) as c:
        me = c.get("/api/auth/me").json()
        assert me["setup"] is False and me["user"]["role"] == "super_admin"
        assert c.get("/api/jobs").status_code == 200


def test_login_mode_is_left_alone(settings, monkeypatch):
    from app import firstrun

    monkeypatch.setenv("STUDIO_NO_LOGIN", "0")
    assert firstrun.ensure_owner() is False and _owners(settings) == []


def test_existing_owner_is_kept(client, settings, monkeypatch):
    from app import firstrun

    before = _owners(settings)
    monkeypatch.setenv("STUDIO_NO_LOGIN", "1")
    assert firstrun.ensure_owner() is False and _owners(settings) == before and len(before) == 1
