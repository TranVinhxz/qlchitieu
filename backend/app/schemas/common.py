"""Các schema Pydantic dùng chung."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Money = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]


class Message(BaseModel):
    message: str


class PageMeta(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class DateRangeQuery(BaseModel):
    start_date: date | None = None
    end_date: date | None = None


class Timestamped(ORMModel):
    created_at: datetime
    updated_at: datetime | None = None
