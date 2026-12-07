import pytest
from sqlalchemy import select

from app import auth
from app.config import settings
from app.db import SessionLocal
from app.models import User

PW = "correct-horse-1"


@pytest.fixture
def login_mode(monkeypatch):
    """Switch the shared app into 'admin login required' mode for one test, with a clean throttle."""
    monkeypatch.setattr(settings, "admin_username", "boss")
    monkeypatch.setattr(settings, "admin_password", PW)
    monkeypatch.setattr(settings, "app_api_key", None)
    auth._failures.clear()
    with SessionLocal() as db:
        db.query(User).delete()
        db.commit()
    auth.ensure_admin()
    yield
    auth._failures.clear()


def sign_in(client, password=PW, username="boss"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def bearer(client):
    return {"Authorization": f"Bearer {sign_in(client).json()['token']}"}


def test_open_when_nothing_is_configured(client):
    assert client.get("/health").json()["auth"] == "none"
    assert client.get("/api/stats").status_code == 200
    assert sign_in(client).status_code == 404  # login is not enabled


def test_password_is_hashed_never_stored(login_mode):
    with SessionLocal() as db:
        stored = db.scalar(select(User)).password_hash
    assert PW not in stored and stored.startswith("scrypt$")
    assert auth.verify_password(PW, stored) and not auth.verify_password("nope", stored)
    assert auth.hash_password(PW) != auth.hash_password(PW)  # random salt


def test_api_is_locked_until_signed_in(client, login_mode):
    assert client.get("/health").json()["auth"] == "login"
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/documents").status_code == 401
    ok = client.get("/api/stats", headers=bearer(client))
    assert ok.status_code == 200


def test_wrong_credentials_are_rejected_with_the_same_message(client, login_mode):
    a = sign_in(client, password="wrong-password")
    b = sign_in(client, username="nobody")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()  # does not reveal which usernames exist


def test_garbage_and_tampered_tokens_are_refused(client, login_mode):
    good = bearer(client)["Authorization"][7:]
    body, sig = good.split(".")
    for bad in ("", "abc", "a.b", good + "x", f"{body}.{sig[:-2]}AA", f"{auth._b64(b'{\"u\":\"boss\",\"exp\":9999999999}')}.{sig}"):
        assert client.get("/api/stats", headers={"Authorization": f"Bearer {bad}"}).status_code == 401, bad


def test_expired_token_is_refused(client, login_mode):
    old = auth.make_token("boss", ttl=-1)
    assert client.get("/api/stats", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_login_is_throttled_after_repeated_failures(client, login_mode):
    for _ in range(auth.MAX_FAILURES):
        assert sign_in(client, password="wrong-password").status_code == 401
    blocked = sign_in(client)  # even the right password is refused while blocked
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


def test_successful_login_resets_the_failure_count(client, login_mode):
    for _ in range(auth.MAX_FAILURES - 1):
        sign_in(client, password="wrong-password")
    assert sign_in(client).status_code == 200
    assert sign_in(client, password="wrong-password").status_code == 401  # counting starts again, not 429


def test_api_key_still_works_for_scripts(client, login_mode, monkeypatch):
    monkeypatch.setattr(settings, "app_api_key", "script-key")
    assert client.get("/api/stats", headers={"X-API-Key": "script-key"}).status_code == 200
    assert client.get("/api/stats", headers={"X-API-Key": "wrong"}).status_code == 401


def test_me_and_change_password(client, login_mode):
    h = bearer(client)
    assert client.get("/api/auth/me", headers=h).json() == {"username": "boss"}
    change = lambda cur, new: client.post("/api/auth/change-password", headers=h, json={"current_password": cur, "new_password": new})  # noqa: E731
    assert change("wrong", "brand-new-pass").status_code == 403
    assert change(PW, "short").status_code == 422
    assert change(PW, PW).status_code == 422
    assert change(PW, "brand-new-pass").status_code == 200
    assert sign_in(client).status_code == 401                       # old password no longer works
    assert sign_in(client, password="brand-new-pass").status_code == 200


def test_account_is_created_once_and_never_overwritten(login_mode, monkeypatch):
    monkeypatch.setattr(settings, "admin_password", "some-other-pass")
    auth.ensure_admin()  # restart with a different .env value must not silently reset the password
    with SessionLocal() as db:
        users = db.scalars(select(User)).all()
    assert len(users) == 1 and auth.verify_password(PW, users[0].password_hash)
