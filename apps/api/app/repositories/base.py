from __future__ import annotations

import base64
import binascii
import uuid
from datetime import datetime
from typing import Generic, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError
from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


def encode_cursor(created_at: datetime, item_id: uuid.UUID) -> str:
    """Encode a deterministic (created_at, id) pagination cursor as URL-safe base64."""
    raw = f"{created_at.isoformat()}|{item_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Decode a cursor string back into (created_at, id) or raise BadRequestError."""
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        ts_raw, id_raw = decoded.split("|", 1)
        return datetime.fromisoformat(ts_raw), uuid.UUID(id_raw)
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise BadRequestError(
            code="INVALID_CURSOR",
            message="Pagination cursor is invalid",
        ) from exc


class BaseRepository(Generic[ModelT]):
    """Base repository storing the request-scoped AsyncSession."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
