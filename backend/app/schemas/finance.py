from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TxnType = Literal["income", "expense"]
SOURCE_VALUES = ("manual", "ocr", "recurring")


class TransactionBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0, le=1e13)
    type: TxnType
    category_id: str
    transaction_date: date
    note: str = Field(default="", max_length=1000)
    wallet_id: str | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("amount")
    @classmethod
    def round_amount(cls, v: float) -> float:
        return round(float(v), 2)


class TransactionCreate(TransactionBase):
    source: Literal["manual", "ocr", "recurring", "ai"] = "manual"


class TransactionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    amount: float | None = Field(default=None, gt=0, le=1e13)
    type: TxnType | None = None
    category_id: str | None = None
    transaction_date: date | None = None
    note: str | None = Field(default=None, max_length=1000)
    wallet_id: str | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    amount: float
    type: str
    category_id: str
    category_name: str | None = None
    wallet_id: str | None = None
    wallet_name: str | None = None
    transaction_date: date
    note: str
    source: str
    status: str = "posted"
    receipt_id: str | None = None
    created_at: datetime
    updated_at: datetime


class TransactionListOut(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    total_income: float
    total_expense: float


class BudgetCreate(BaseModel):
    category_id: str | None = None
    month: str = Field(pattern=r"^\d{4}-\d{2}$", description="Định dạng YYYY-MM")
    amount: float = Field(gt=0, le=1e13)
    period_type: Literal["monthly", "custom"] = "monthly"
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def check_custom_period(self):
        if self.period_type == "custom":
            if not self.start_date or not self.end_date:
                raise ValueError("Ngân sách tùy chỉnh cần start_date và end_date")
            if self.end_date < self.start_date:
                raise ValueError("end_date phải sau start_date")
        return self


class BudgetUpdate(BaseModel):
    amount: float | None = Field(default=None, gt=0, le=1e13)
    category_id: str | None = None


class BudgetOut(BaseModel):
    id: str
    user_id: str
    category_id: str | None
    category_name: str | None
    category_color: str | None
    month: str
    period_type: str = "monthly"
    start_date: date | None = None
    end_date: date | None = None
    amount: float
    spent: float
    remaining: float
    percent: float
    status: str  # ok | warning | critical | exceeded
    warnings: list[int]
    created_at: datetime


class BudgetCompareOut(BaseModel):
    month: str
    total_budget: float
    total_spent: float
    by_category: list[dict]
