from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

PERSONA_VALUES = ("gentle", "direct", "strict")
THEME_VALUES = ("light", "dark")


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Mật khẩu phải có ít nhất 1 chữ cái và 1 chữ số")
        return v

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip()


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    avatar_url: str | None = None
    is_active: bool
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=500)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Mật khẩu mới phải có ít nhất 1 chữ cái và 1 chữ số")
        return v


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    monthly_income: float
    savings_target: float
    savings_rate: float
    ai_persona: str
    daily_food_budget: float
    weekly_food_budget: float
    people_count: int
    dietary_goal: str
    max_cook_minutes: int
    preferred_foods: list[str] = Field(default_factory=list)
    disliked_foods: list[str] = Field(default_factory=list)
    theme: str


class SettingsUpdate(BaseModel):
    monthly_income: float | None = Field(default=None, ge=0, le=1e13)
    savings_target: float | None = Field(default=None, ge=0, le=1e13)
    savings_rate: float | None = Field(default=None, ge=0, le=100)
    ai_persona: Literal["gentle", "direct", "strict"] | None = None
    daily_food_budget: float | None = Field(default=None, ge=0, le=1e13)
    weekly_food_budget: float | None = Field(default=None, ge=0, le=1e13)
    people_count: int | None = Field(default=None, ge=1, le=30)
    dietary_goal: str | None = Field(default=None, max_length=120)
    max_cook_minutes: int | None = Field(default=None, ge=5, le=240)
    preferred_foods: list[str] | None = None
    disliked_foods: list[str] | None = None
    theme: Literal["light", "dark"] | None = None

    @field_validator("preferred_foods", "disliked_foods")
    @classmethod
    def clean_food_lists(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [item.strip()[:80] for item in v if item and item.strip()]
        return cleaned[:100]


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: Literal["income", "expense"] = "expense"
    icon: str = Field(default="", max_length=50)
    color: str = Field(default="#6366f1", max_length=20)

    @field_validator("name")
    @classmethod
    def clean(cls, v: str) -> str:
        return v.strip()


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    icon: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=20)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None
    name: str
    type: str
    icon: str
    color: str
    is_default: bool
    created_at: datetime
