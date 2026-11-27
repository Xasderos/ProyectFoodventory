import pytest

from app import auth
from app.config import settings


@pytest.fixture
def locked(client, monkeypatch):
    monkeypatch.setattr(settings, "password", "secreta")
    monkeypatch.setattr(auth, "FAIL_DELAY_S", 0)
    return client


def test_open_when_no_password(client):
    assert client.get("/api/auth/status").json() == {"required": False, "authenticated": True}
    assert client.get("/api/items").status_code == 200


def test_requires_login(locked):
    assert locked.get("/api/items").status_code == 401
    assert locked.get("/api/health").status_code == 200  # público (healthcheck Docker)
    assert locked.get("/api/auth/status").json() == {"required": True, "authenticated": False}


def test_wrong_password(locked):
    assert locked.post("/api/auth/login", json={"password": "mala"}).status_code == 401
    assert locked.get("/api/items").status_code == 401


def test_login_logout(locked):
    r = locked.post("/api/auth/login", json={"password": "secreta"})
    assert r.status_code == 204 and "httponly" in r.headers["set-cookie"].lower()
    assert locked.get("/api/items").status_code == 200
    assert locked.get("/api/auth/status").json()["authenticated"] is True
    locked.post("/api/auth/logout")
    assert locked.get("/api/items").status_code == 401


def test_forged_or_expired_token(locked, monkeypatch):
    locked.cookies.set(auth.COOKIE, "123.deadbeef")
    assert locked.get("/api/items").status_code == 401
    locked.cookies.set(auth.COOKIE, auth.make_token())
    assert locked.get("/api/items").status_code == 200
    monkeypatch.setattr(settings, "session_days", 0)
    assert locked.get("/api/items").status_code == 401


def test_password_change_invalidates_sessions(locked, monkeypatch):
    locked.cookies.set(auth.COOKIE, auth.make_token())
    monkeypatch.setattr(settings, "password", "otra")
    assert locked.get("/api/items").status_code == 401
