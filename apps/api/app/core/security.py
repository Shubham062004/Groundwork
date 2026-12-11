from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.errors import BadRequestError

SESSION_COOKIE_NAME = "gw_session"
CSRF_COOKIE_NAME = "gw_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Precomputed dummy Argon2id hash for constant-time missing-user login checks.
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("groundwork-dummy-timing-guard-password")

_COMMON_WEAK_PASSWORDS = frozenset(
    {
        "password123",
        "password1234",
        "1234567890",
        "123456789012",
        "qwerty1234",
        "qwertyuiop",
        "letmein123",
        "welcome123",
        "admin12345",
        "groundwork",
        "groundwork1",
        "iloveyou12",
        "0000000000",
        "1111111111",
        "abc1234567",
        "passw0rd12",
        "changeme12",
    }
)


def validate_password_strength(password: str) -> None:
    """Enforce minimum length and reject common weak passwords."""
    if len(password) < 10:
        raise BadRequestError(
            code="WEAK_PASSWORD",
            message="Password must be at least 10 characters long",
            details={"field": "password"},
        )
    if len(password) > 128:
        raise BadRequestError(
            code="PASSWORD_TOO_LONG",
            message="Password must be at most 128 characters long",
            details={"field": "password"},
        )
    normalized = password.strip().lower()
    if normalized in _COMMON_WEAK_PASSWORDS or len(set(normalized)) < 4:
        raise BadRequestError(
            code="COMMON_PASSWORD",
            message="Please choose a less predictable password",
            details={"field": "password"},
        )


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return str(_PASSWORD_HASHER.hash(password))


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(password: str) -> None:
    """Run Argon2id verification against a dummy hash to prevent timing enumeration."""
    verify_password(_DUMMY_PASSWORD_HASH, password)


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if the stored Argon2id hash parameters should be upgraded."""
    return bool(_PASSWORD_HASHER.check_needs_rehash(password_hash))


def generate_opaque_token() -> str:
    """Generate a cryptographically random 32-byte URL-safe token."""
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    """Generate a cryptographically random CSRF double-submit token."""
    return secrets.token_urlsafe(24)


def hash_token(raw_token: str) -> str:
    """Return lowercase hex SHA-256 digest of a raw token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_ip_address(ip_address: str | None, secret: str) -> str | None:
    """Hash an IP address with HMAC-SHA256 using the application session secret."""
    if not ip_address:
        return None
    return hmac.new(
        secret.encode("utf-8"),
        ip_address.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def constant_time_compare(left: str, right: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
