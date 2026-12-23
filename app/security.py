from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request

from app.config import settings

RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
LIMITS = {
    "login": (10, 60),
    "register": (6, 60),
    "post": (30, 60),
    "api": (80, 60),
    "dm": (20, 60),
    "upload": (10, 60),
}


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check_rate_limit(request: Request, bucket: str) -> None:
    if not settings.rate_limit:
        return
    limit, window = LIMITS.get(bucket, (60, 60))
    key = f"{bucket}:{client_ip(request)}"
    now = time.time()
    hits = RATE_BUCKETS[key]
    while hits and now - hits[0] > window:
        hits.popleft()
    if len(hits) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests")
    hits.append(now)


def ensure_csrf(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


def require_csrf(request: Request, token: str | None) -> None:
    if not settings.csrf:
        return
    expected = request.session.get("csrf")
    if not expected or not token or not hmac.compare_digest(str(token), str(expected)):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def _fernet() -> Fernet:
    if settings.fernet_key:
        return Fernet(settings.fernet_key.encode("utf-8") if not settings.fernet_key.endswith("=") else settings.fernet_key)
    digest = hashlib.sha256(settings.secret.encode("utf-8")).digest()
    import base64

    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str | None) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""
