from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any, Dict, Optional
import uuid

import bcrypt
import jwt

from app.core.config import get_settings


MAX_BCRYPT_PASSWORD_BYTES = 72


def validate_password_byte_length(password: str) -> str:
    """Enforce bcrypt's 72-byte UTF-8 input ceiling without silently truncating."""
    if len(password.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 bytes in UTF-8 encoding.")
    return password


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    validate_password_byte_length(password)
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    encoded = plain_password.encode("utf-8")
    if len(encoded) > MAX_BCRYPT_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("utf-8"))
    except ValueError:
        return False


def _create_token(payload: Dict[str, Any], expires_delta: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    to_encode = {
        **payload,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(
    user_id: str, role: str, shop_id: Optional[str] = None, token_version: int = 1
) -> str:
    settings = get_settings()
    payload: Dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "ver": token_version,
        "jti": uuid.uuid4().hex,
    }
    if shop_id:
        payload["shop_id"] = shop_id
    return _create_token(payload, timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))


def create_refresh_token(user_id: str, token_version: int = 1) -> str:
    settings = get_settings()
    return _create_token(
        {"sub": user_id, "type": "refresh", "ver": token_version, "jti": uuid.uuid4().hex},
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def create_upload_token(upload_id: str, shop_code: str, customer_id: Optional[str] = None) -> str:
    """Short-lived signed token authorizing a customer/guest to quote & order an uploaded PDF."""
    settings = get_settings()
    payload: Dict[str, Any] = {
        "sub": upload_id,
        "shop_code": shop_code,
        "type": "upload",
    }
    if customer_id:
        payload["customer_id"] = customer_id
    return _create_token(payload, timedelta(minutes=settings.upload_token_expire_minutes))


def create_order_access_token(job_code: str) -> str:
    """Signed token allowing a guest customer who placed an order to view its status and verify payment."""
    return _create_token(
        {"sub": job_code, "type": "order_access"},
        timedelta(hours=24),
    )


def create_download_token(job_id: str, item_id: str, device_code: str) -> str:
    """Short-lived signed token authorizing a specific Print Agent device to download one claimed PDF."""
    return _create_token(
        {
            "sub": item_id,
            "job_id": job_id,
            "device_code": device_code,
            "type": "agent_download",
        },
        timedelta(minutes=15),
    )


def decode_token(token: str, expected_type: Optional[str] = None) -> Dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if expected_type and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Unexpected token type: expected {expected_type}")
    return payload


def generate_device_secret() -> str:
    """Generate a high-entropy device token returned once upon Print Agent registration."""
    return f"spa_{secrets.token_urlsafe(36)}"


def hash_device_token(token: str) -> str:
    """Hash a device secret with SHA-256 for fast constant-time lookup verification."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_device_token(plain_token: str, token_hash: str) -> bool:
    computed = hash_device_token(plain_token)
    return secrets.compare_digest(computed, token_hash)
