"""Password hashing, signed access tokens and random credential helpers."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    try:
        _, salt_hex, hash_hex = stored.split("$")
        derived = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(derived.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def create_token(claims: dict, secret: str, ttl_seconds: int) -> str:
    now = int(time.time())
    body = {**claims, "iat": now, "exp": now + ttl_seconds}
    header = {"alg": "HS256", "typ": "JWT"}
    head_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    body_b64 = _b64e(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{head_b64}.{body_b64}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{head_b64}.{body_b64}.{_b64e(signature)}"


def decode_token(token: str, secret: str, expected_type: str = "access") -> dict:
    try:
        head_b64, body_b64, sig_b64 = token.split(".")
        signing_input = f"{head_b64}.{body_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(expected_sig, _b64d(sig_b64)):
            raise ValueError("bad signature")
        claims = json.loads(_b64d(body_b64))
    except Exception as exc:  # malformed token
        raise ValueError("invalid token") from exc
    if claims.get("typ") != expected_type:
        raise ValueError("wrong token type")
    if int(claims.get("exp", 0)) < int(time.time()):
        raise ValueError("token expired")
    return claims


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_device_token() -> str:
    return "pcly_dev_" + secrets.token_urlsafe(32)


def generate_refresh_token() -> str:
    return "pcly_ref_" + secrets.token_urlsafe(40)


def generate_client_secret(prefix: str = "pcly") -> str:
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def generate_code(length: int = 12, group: int = 4) -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))
    return "-".join(raw[i : i + group] for i in range(0, length, group))
