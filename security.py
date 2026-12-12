"""Password hashing and signed bearer-token helpers for the stand-up API.

Uses only Python's standard library so the backend has no extra crypto dependency.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (
        _ITERATIONS,
        base64.urlsafe_b64encode(salt).decode().rstrip("="),
        base64.urlsafe_b64encode(digest).decode().rstrip("="),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _secret() -> bytes:
    value = os.getenv("JWT_SECRET_KEY", "")
    if len(value) < 32 or value.startswith("replace_with_"):
        raise RuntimeError("JWT_SECRET_KEY must be configured with at least 32 characters.")
    return value.encode()


def create_access_token(user: dict, expires_seconds: int = 8 * 60 * 60) -> str:
    now = int(time.time())
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({
        "sub": str(user["email"]).lower(),
        "name": user["name"],
        "role": user["role"],
        "team_id": user.get("team_id"),
        "iat": now,
        "exp": now + expires_seconds,
    }, separators=(",", ":")).encode())
    message = f"{header}.{payload}".encode()
    signature = _b64(hmac.new(_secret(), message, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def decode_access_token(token: str) -> dict:
    try:
        header_text, payload_text, signature_text = token.split(".")
        header = json.loads(base64.urlsafe_b64decode(header_text + "=" * (-len(header_text) % 4)))
        if header != {"alg": "HS256", "typ": "JWT"}:
            raise ValueError("Unsupported token header")
        message = f"{header_text}.{payload_text}".encode()
        expected = _b64(hmac.new(_secret(), message, hashlib.sha256).digest())
        if not hmac.compare_digest(signature_text, expected):
            raise ValueError("Invalid token signature")
        payload = json.loads(base64.urlsafe_b64decode(payload_text + "=" * (-len(payload_text) % 4)))
        if int(payload.get("exp", 0)) <= int(time.time()):
            raise ValueError("Token expired")
        if payload.get("role") not in {"manager", "employee"}:
            raise ValueError("Invalid role")
        return payload
    except Exception as exc:
        raise ValueError("Invalid or expired access token") from exc
