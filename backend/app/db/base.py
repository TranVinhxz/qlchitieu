from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base declarative cho toàn bộ model."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
