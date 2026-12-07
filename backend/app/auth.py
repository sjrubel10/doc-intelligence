"""Admin login: scrypt-hashed password in the DB, short-lived signed token, login throttling.

Modes (decided by configuration):
  login - ADMIN_PASSWORD is set: a signed-in admin (Bearer token) is required; APP_API_KEY still works for scripts
  key   - only APP_API_KEY is set: the X-API-Key header is required
  none  - nothing set: the API is open (fine for a local demo)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import User

log = logging.getLogger(__name__)

TOKEN_TTL = 12 * 3600
MAX_FAILURES, WINDOW = 5, 300  # 5 wrong passwords per 5 minutes per (client, username)
MIN_PASSWORD = 8
_failures: dict[str, list[float]] = {}
_lock = threading.Lock()
_secret_cache: bytes | None = None
_DUMMY = None  # hash checked when the user does not exist, so timing does not reveal valid usernames


# ----------------------------------------------------------------- passwords
def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, dk = stored.split("$")
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt)).split("$")[2], dk)
    except (ValueError, IndexError):
        return False


# ----------------------------------------------------------------- tokens
def _secret() -> bytes:
    """SECRET_KEY if given; otherwise a random key kept in the data folder so sessions survive restarts."""
    global _secret_cache
    if settings.secret_key:
        return settings.secret_key.encode()
    if _secret_cache is None:
        path = settings.data_dir / "secret.key"
        if not path.exists():
            path.write_text(secrets.token_hex(32))
        _secret_cache = path.read_text().strip().encode()
    return _secret_cache


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(username: str, ttl: int = TOKEN_TTL) -> str:
    body = _b64(json.dumps({"u": username, "exp": int(time.time()) + ttl}).encode())
    return f"{body}.{_b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())}"


def verify_token(token: str) -> str | None:
    """Username if the token is genuine and not expired, else None."""
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(_unb64(sig), hmac.new(_secret(), body.encode(), hashlib.sha256).digest()):
            return None
        data = json.loads(_unb64(body))
        return data["u"] if data["exp"] > time.time() else None
    except (ValueError, KeyError, TypeError):
        return None


# ----------------------------------------------------------------- mode + dependencies
def auth_mode() -> str:
    return "login" if settings.admin_password else "key" if settings.app_api_key else "none"


def _bearer(authorization: str | None) -> str | None:
    return authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None


def require_auth(authorization: str | None = Header(default=None), x_api_key: str | None = Header(default=None)):
    if auth_mode() == "none":
        return
    token = _bearer(authorization)
    if auth_mode() == "login" and token and verify_token(token):
        return
    if settings.app_api_key and x_api_key and secrets.compare_digest(x_api_key, settings.app_api_key):
        return
    raise HTTPException(401, "Sign in required" if auth_mode() == "login" else "Invalid or missing API key", headers={"WWW-Authenticate": "Bearer"})


def current_user(authorization: str | None = Header(default=None)) -> str:
    user = verify_token(_bearer(authorization) or "")
    if not user:
        raise HTTPException(401, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    return user


def ensure_admin(db: Session | None = None):
    """Create the admin account from ADMIN_USERNAME / ADMIN_PASSWORD on first start (existing accounts are left alone)."""
    if not settings.admin_password:
        return
    with (SessionLocal() if db is None else _Nop(db)) as s:
        if s.scalar(select(User).where(User.username == settings.admin_username)) is None:
            s.add(User(username=settings.admin_username, password_hash=hash_password(settings.admin_password)))
            s.commit()
            log.info("created admin account '%s'", settings.admin_username)
    if settings.admin_password in ("admin123", "change-me"):
        log.warning("ADMIN_PASSWORD is the example value - change it before real use")


class _Nop:  # lets ensure_admin reuse a caller's session without closing it
    def __init__(self, s): self.s = s
    def __enter__(self): return self.s
    def __exit__(self, *a): return False


# ----------------------------------------------------------------- throttling
def _throttle_key(request: Request, username: str) -> str:
    return f"{request.client.host if request.client else '?'}|{username.lower()}"


def _blocked_for(key: str) -> int:
    now = time.time()
    with _lock:
        recent = [t for t in _failures.get(key, []) if now - t < WINDOW]
        _failures[key] = recent
        return int(WINDOW - (now - recent[0])) + 1 if len(recent) >= MAX_FAILURES else 0


# ----------------------------------------------------------------- routes
router = APIRouter(prefix="/api/auth", tags=["auth"])


def get_db():
    with SessionLocal() as db:
        yield db


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@router.post("/login")
def login(body: Login, request: Request, db: Session = Depends(get_db)):
    if auth_mode() != "login":
        raise HTTPException(404, "Login is not enabled")
    key = _throttle_key(request, body.username)
    if wait := _blocked_for(key):
        raise HTTPException(429, f"Too many failed attempts. Try again in {wait} seconds.", headers={"Retry-After": str(wait)})
    user = db.scalar(select(User).where(User.username == body.username))
    global _DUMMY
    _DUMMY = _DUMMY or hash_password("dummy-password")
    if not verify_password(body.password, user.password_hash if user else _DUMMY) or user is None:
        with _lock:
            _failures.setdefault(key, []).append(time.time())
        raise HTTPException(401, "Wrong username or password")
    with _lock:
        _failures.pop(key, None)
    return {"token": make_token(user.username), "username": user.username, "expires_in": TOKEN_TTL}


@router.get("/me")
def me(user: str = Depends(current_user)):
    return {"username": user}


@router.post("/change-password")
def change_password(body: PasswordChange, user: str = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(User).where(User.username == user))
    if row is None or not verify_password(body.current_password, row.password_hash):
        raise HTTPException(403, "Current password is wrong")
    if len(body.new_password) < MIN_PASSWORD:
        raise HTTPException(422, f"New password must have at least {MIN_PASSWORD} characters")
    if body.new_password == body.current_password:
        raise HTTPException(422, "New password must differ from the current one")
    row.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}
