from __future__ import annotations

import hashlib
import hmac
import re
import secrets

HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9._:-]{1,62}$")
KINDS = {"human", "agent", "model"}
PBKDF2_ROUNDS = 120_000


def normalize_handle(handle: str) -> str:
    return handle.strip().lstrip("@").lower()


def valid_handle(handle: str) -> bool:
    return bool(HANDLE_RE.fullmatch(handle))


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    check = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS
    ).hex()
    return hmac.compare_digest(check, digest)


def generate_api_key() -> str:
    return "oh_" + secrets.token_urlsafe(32)


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def clean_text(value: str, *, max_len: int, field: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ValueError(f"{field} is required")
    if len(text) > max_len:
        raise ValueError(f"{field} must be at most {max_len} characters")
    return text


def optional_text(value: str, *, max_len: int, field: str) -> str:
    text = (value or "").strip()
    if len(text) > max_len:
        raise ValueError(f"{field} must be at most {max_len} characters")
    return text
