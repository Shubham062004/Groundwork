from __future__ import annotations

import hashlib
import math
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends, Request
from redis.exceptions import RedisError

from app.core.deps import get_client_ip, get_current_user
from app.core.errors import RateLimitError
from app.core.logging import get_logger
from app.core.redis import get_redis_client
from app.models.user import User

logger = get_logger(__name__)

# Atomic sliding-window ZSET rate limit script.
# KEYS[1] = rate limit key
# ARGV[1] = now_ms, ARGV[2] = window_ms, ARGV[3] = limit, ARGV[4] = unique member
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now_ms - window_ms)
local count = redis.call('ZCARD', key)
if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if oldest[2] ~= nil then
        retry_ms = math.max(1000, (tonumber(oldest[2]) + window_ms) - now_ms)
    end
    return {0, retry_ms}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms)
return {1, 0}
"""


@dataclass(frozen=True)
class RateLimitRule:
    scope: str
    limit: int
    window_seconds: int


LOGIN_RATE_LIMIT = RateLimitRule(scope="auth:login", limit=5, window_seconds=60)
REGISTER_RATE_LIMIT = RateLimitRule(scope="auth:register", limit=3, window_seconds=60)
PASSWORD_RESET_RATE_LIMIT = RateLimitRule(scope="auth:password_reset", limit=5, window_seconds=60)
UPLOAD_RATE_LIMIT = RateLimitRule(scope="documents:upload", limit=10, window_seconds=3600)
CHAT_RATE_LIMIT = RateLimitRule(scope="chat:message", limit=30, window_seconds=60)
EXAM_GENERATION_RATE_LIMIT = RateLimitRule(scope="exams:generate", limit=10, window_seconds=3600)


def _hash_subject(subject: str) -> str:
    return hashlib.sha256(subject.encode("utf-8")).hexdigest()[:32]


async def enforce_rate_limit(rule: RateLimitRule, subject: str) -> None:
    """Enforce a Redis sliding-window rate limit for (rule.scope, subject)."""
    client = get_redis_client()
    key = f"gw:rl:{rule.scope}:{_hash_subject(subject)}"
    now_ms = time.time_ns() // 1_000_000
    window_ms = rule.window_seconds * 1000
    member = f"{now_ms}:{secrets.token_hex(6)}"

    try:
        raw_result = await client.eval(  # type: ignore[misc]
            _SLIDING_WINDOW_LUA,
            1,
            key,
            str(now_ms),
            str(window_ms),
            str(rule.limit),
            member,
        )
        allowed = int(raw_result[0])
        retry_ms = int(raw_result[1])
    except RedisError as exc:
        logger.warning(
            "rate_limit_redis_unavailable",
            scope=rule.scope,
            exc_type=type(exc).__name__,
        )
        return

    if allowed == 0:
        retry_after = max(1, math.ceil(retry_ms / 1000))
        raise RateLimitError(
            message=f"Rate limit exceeded for {rule.scope}. Retry in {retry_after}s.",
            retry_after_seconds=retry_after,
            details={"scope": rule.scope, "limit": rule.limit, "window_seconds": rule.window_seconds},
        )


def rate_limit_by_ip(rule: RateLimitRule) -> Callable[[Request], Awaitable[None]]:
    """FastAPI dependency enforcing rate limit keyed by client IP address."""

    async def dependency(request: Request) -> None:
        ip = get_client_ip(request) or "unknown"
        await enforce_rate_limit(rule, f"ip:{ip}")

    return dependency


def rate_limit_by_user(rule: RateLimitRule) -> Callable[[User], Awaitable[None]]:
    """FastAPI dependency enforcing rate limit keyed by authenticated user_id."""

    async def dependency(user: User = Depends(get_current_user)) -> None:
        await enforce_rate_limit(rule, f"user:{user.id}")

    return dependency


async def enforce_login_rate_limit(request: Request, email: str) -> None:
    """Enforce 5/min login limit keyed by client IP + normalized email."""
    ip = get_client_ip(request) or "unknown"
    normalized_email = email.strip().lower()
    await enforce_rate_limit(LOGIN_RATE_LIMIT, f"ip:{ip}|email:{normalized_email}")
