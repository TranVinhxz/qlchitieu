from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

WalletType = Literal["cash", "bank", "ewallet", "savings", "custom"]


class WalletCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    wallet_type: WalletType = "cash"
    initial_balance: float = Field(default=0, ge=0, le=1e13)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()


class WalletUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    wallet_type: WalletType | None = None
    initial_balance: float | None = Field(default=None, ge=0, le=1e13)
    is_active: bool | None = None


class WalletOut(BaseModel):
    id: str
    user_id: str
    name: str
    wallet_type: str
    initial_balance: float
    balance: float
    income_total: float
    expense_total: float
    transfer_in_total: float
    transfer_out_total: float
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TransferCreate(BaseModel):
    source_wallet_id: str
    destination_wallet_id: str
    amount: float = Field(gt=0, le=1e13)
    transfer_date: date
    note: str = Field(default="", max_length=1000)


class TransferOut(BaseModel):
    id: str
    user_id: str
    source_wallet_id: str
    source_wallet_name: str | None = None
    destination_wallet_id: str
    destination_wallet_name: str | None = None
    amount: float
    transfer_date: date
    note: str
    status: str
    created_at: datetime
    updated_at: datetime
