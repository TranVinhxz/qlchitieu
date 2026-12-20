from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.models.user import new_uuid


class FoodProduct(Base):
    __tablename__ = "food_products"
    __table_args__ = (Index("ix_food_products_name", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default="kg", nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Khác", nullable=False)
    calories: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)  # kcal / 100g
    protein: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    fat: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    carbs: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    prices: Mapped[list["FoodPrice"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class FoodPrice(Base):
    __tablename__ = "food_prices"
    __table_args__ = (Index("ix_food_prices_product_updated", "product_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("food_products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    price: Mapped[float] = mapped_column(Numeric(15, 2), nullable=False)  # giá / đơn vị của sản phẩm
    source: Mapped[str] = mapped_column(String(120), default="Người dùng nhập", nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    is_estimated: Mapped[bool] = mapped_column(default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    product: Mapped[FoodProduct] = relationship(back_populates="prices")


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (Index("ix_recipes_meal_type", "meal_type"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    image_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), default="lunch", nullable=False)  # breakfast|lunch|dinner|snack
    cook_minutes: Mapped[int] = mapped_column(default=20, nullable=False)
    servings: Mapped[int] = mapped_column(default=1, nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="[]", nullable=False)  # JSON list các bước
    calories: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    protein: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    fat: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    carbs: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    tags: Mapped[str] = mapped_column(Text, default="[]", nullable=False)  # JSON list
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan"
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("food_products.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=1, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    note: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    product: Mapped[FoodProduct | None] = relationship()
