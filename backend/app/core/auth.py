"""认证核心：PBKDF2 口令哈希 + JWT（可选开关，默认本机单用户免登录）。"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import DEFAULT_USER_ID, get_settings

_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    """PBKDF2-SHA256，返回 salt_hex$hash_hex。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode(), _PBKDF2_ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, expected = stored.split("$", 1)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode(), _PBKDF2_ITERATIONS)
    return secrets.compare_digest(digest.hex(), expected)


def create_token(user_id: str, username: str, expires_hours: int = 24 * 14) -> str:
    settings = get_settings()
    payload = {
        "sub": user_id,
        "username": username,
        "exp": datetime.now(timezone.utc) + timedelta(hours=expires_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return payload if payload.get("sub") else None
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


__all__ = ["DEFAULT_USER_ID", "create_token", "decode_token", "hash_password", "verify_password"]
