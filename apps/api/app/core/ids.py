from __future__ import annotations

import os
import secrets
import time
import uuid


def uuid7() -> uuid.UUID:
    """Generate an RFC 9562 UUIDv7 (time-ordered, 48-bit ms timestamp + random)."""
    timestamp_ms = time.time_ns() // 1_000_000
    rand_bytes = secrets.token_bytes(10)

    time_high = (timestamp_ms >> 16) & 0xFFFFFFFF
    time_low = timestamp_ms & 0xFFFF
    rand_a = int.from_bytes(rand_bytes[0:2], "big") & 0x0FFF
    ver_rand_a = 0x7000 | rand_a

    rand_b_high = (int.from_bytes(rand_bytes[2:4], "big") & 0x3FFF) | 0x8000
    rand_b_low = int.from_bytes(rand_bytes[4:10], "big")

    value = (
        (time_high << 96)
        | (time_low << 80)
        | (ver_rand_a << 64)
        | (rand_b_high << 48)
        | rand_b_low
    )
    return uuid.UUID(int=value)


def generate_request_id() -> str:
    """Return a string UUIDv7 identifier suitable for request correlation."""
    return str(uuid7())


def get_pid_host_tag() -> str:
    """Return a short process identifier tag for diagnostics."""
    return f"{os.getpid()}"
