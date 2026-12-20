"""Nghiệp vụ thực phẩm, giá, món ăn và danh sách đi chợ.

Giá luôn lấy từ database (food_prices). Nếu chưa có giá, trả về giá ước tính
kèm cờ price_is_estimated và cho phép người dùng chỉnh sửa — không để AI bịa giá.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.food import FoodPrice, FoodProduct, Recipe, RecipeIngredient
from app.models.meal import ShoppingList, ShoppingListItem
from app.models.user import User


def D(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value)) if value is not None else Decimal("0")


def latest_price(db: Session, product_id: str) -> FoodPrice | None:
    return db.execute(
        select(FoodPrice)
        .where(FoodPrice.product_id == product_id)
        .order_by(FoodPrice.updated_at.desc(), FoodPrice.created_at.desc())
        .limit(1)
    ).scalars().first()


def price_map(db: Session, product_ids: list[str]) -> dict[str, FoodPrice]:
    if not product_ids:
        return {}
    rows = db.execute(
        select(FoodPrice)
        .where(FoodPrice.product_id.in_(product_ids))
        .order_by(FoodPrice.updated_at.asc())
    ).scalars().all()
    return {row.product_id: row for row in rows}


def product_to_dict(db: Session, product: FoodProduct) -> dict[str, Any]:
    price = latest_price(db, product.id)
    return {
        "id": product.id,
        "name": product.name,
        "unit": product.unit,
        "category": product.category,
        "calories": float(product.calories) if product.calories is not None else None,
        "protein": float(product.protein) if product.protein is not None else None,
        "fat": float(product.fat) if product.fat is not None else None,
        "carbs": float(product.carbs) if product.carbs is not None else None,
        "description": product.description,
        "latest_price": float(price.price) if price else None,
        "price_source": price.source if price else None,
        "price_is_estimated": bool(price.is_estimated) if price else False,
        "price_updated_at": price.updated_at if price else None,
    }


def recipe_cost(db: Session, recipe: Recipe) -> dict[str, Any]:
    """Ước tính chi phí món ăn từ bảng giá thực phẩm trong DB."""
    total = Decimal("0")
    any_estimated = False
    missing = 0
    ingredients: list[dict[str, Any]] = []
    prices = price_map(db, [i.product_id for i in recipe.ingredients if i.product_id])
    for ing in recipe.ingredients:
        price = prices.get(ing.product_id) if ing.product_id else None
        line_cost: Decimal | None = None
        unit_price: float | None = None
        is_estimated = True
        source: str | None = None
        if price is not None:
            unit_price = float(price.price)
            line_cost = D(price.price) * D(ing.quantity)
            is_estimated = bool(price.is_estimated)
            source = price.source
            total += line_cost
            if is_estimated:
                any_estimated = True
        else:
            missing += 1
        ingredients.append(
            {
                "id": ing.id,
                "product_id": ing.product_id,
                "name": ing.name,
                "quantity": float(ing.quantity),
                "unit": ing.unit,
                "note": ing.note,
                "unit_price": unit_price,
                "line_cost": float(line_cost) if line_cost is not None else None,
                "price_is_estimated": is_estimated,
                "price_source": source,
            }
        )
    return {
        "ingredients": ingredients,
        "estimated_cost": float(total),
        "cost_is_estimated": any_estimated or missing > 0,
        "missing_price_count": missing,
    }


def recipe_to_dict(db: Session, recipe: Recipe) -> dict[str, Any]:
    cost = recipe_cost(db, recipe)
    return {
        "id": recipe.id,
        "name": recipe.name,
        "description": recipe.description,
        "image_url": recipe.image_url,
        "meal_type": recipe.meal_type,
        "cook_minutes": recipe.cook_minutes,
        "servings": recipe.servings,
        "instructions": _loads_list(recipe.instructions),
        "calories": float(recipe.calories) if recipe.calories is not None else None,
        "protein": float(recipe.protein) if recipe.protein is not None else None,
        "fat": float(recipe.fat) if recipe.fat is not None else None,
        "carbs": float(recipe.carbs) if recipe.carbs is not None else None,
        "tags": _loads_list(recipe.tags),
        "ingredients": cost["ingredients"],
        "estimated_cost": cost["estimated_cost"],
        "cost_is_estimated": cost["cost_is_estimated"],
        "created_at": recipe.created_at,
        "updated_at": recipe.updated_at,
    }


def _loads_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def recipe_ingredients_serialized(recipe: Recipe) -> list[dict[str, Any]]:
    return [
        {
            "name": i.name,
            "quantity": float(i.quantity),
            "unit": i.unit,
            "note": i.note,
        }
        for i in recipe.ingredients
    ]


def recipe_search(
    db: Session,
    *,
    meal_type: str | None = None,
    max_cook_minutes: int | None = None,
    query: str | None = None,
    limit: int = 50,
) -> list[Recipe]:
    stmt = select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.is_active.is_(True))
    if meal_type:
        stmt = stmt.where(Recipe.meal_type == meal_type)
    if max_cook_minutes:
        stmt = stmt.where(Recipe.cook_minutes <= max_cook_minutes)
    if query:
        like = f"%{query.strip()}%"
        stmt = stmt.where(Recipe.name.ilike(like) | Recipe.description.ilike(like))
    stmt = stmt.order_by(Recipe.name.asc()).limit(limit)
    return list(db.execute(stmt).scalars().unique().all())


def aggregate_ingredients(recipes: list[tuple[Recipe, int]]) -> list[dict[str, Any]]:
    """Gộp nguyên liệu của nhiều món (recipe, số khẩu phần) thành danh sách đi chợ."""
    agg: dict[tuple[str, str], dict[str, Any]] = {}
    for recipe, servings in recipes:
        factor = Decimal(servings) / Decimal(max(recipe.servings, 1))
        for ing in recipe.ingredients:
            key = ((ing.product_id or ""), (ing.unit or "").strip().lower(), ing.name.strip().lower())
            if key not in agg:
                agg[key] = {
                    "product_id": ing.product_id,
                    "name": ing.name,
                    "unit": ing.unit,
                    "quantity": Decimal("0"),
                }
            agg[key]["quantity"] += D(ing.quantity) * factor
    result = []
    for item in agg.values():
        item["quantity"] = float(round(item["quantity"], 2))
        result.append(item)
    result.sort(key=lambda x: x["name"].lower())
    return result


def build_shopping_list(
    db: Session, user: User, ingredients: list[dict[str, Any]], *, meal_plan_id: str | None = None, title: str = ""
) -> ShoppingList:
    """Tạo ShoppingList + items, gắn giá từ food_prices nếu có; nếu không → giá ước tính = 0 và cờ estimated."""
    products = {}
    product_ids = [i["product_id"] for i in ingredients if i.get("product_id")]
    if product_ids:
        products = {
            p.id: p for p in db.execute(select(FoodProduct).where(FoodProduct.id.in_(product_ids))).scalars().all()
        }
    prices = price_map(db, product_ids)
    shopping = ShoppingList(user_id=user.id, meal_plan_id=meal_plan_id, title=title or "Danh sách đi chợ")
    db.add(shopping)
    db.flush()
    total = Decimal("0")
    for item in ingredients:
        price = prices.get(item.get("product_id") or "")
        est = D(price.price) * D(item["quantity"]) if price else Decimal("0")
        total += est
        db.add(
            ShoppingListItem(
                shopping_list_id=shopping.id,
                product_id=item.get("product_id"),
                name=item["name"],
                quantity=item["quantity"],
                unit=item.get("unit") or (products[item["product_id"]].unit if item.get("product_id") in products else ""),
                estimated_price=float(est),
                price_is_estimated=price is None or bool(price.is_estimated),
                note="",
            )
        )
    shopping.estimated_total = float(total)
    db.flush()
    return shopping


def shopping_total(db: Session, shopping_list_id: str) -> float:
    items = db.execute(
        select(ShoppingListItem).where(ShoppingListItem.shopping_list_id == shopping_list_id)
    ).scalars().all()
    return float(sum((D(i.estimated_price) for i in items), Decimal("0")))


def food_price_snapshot(db: Session, names: list[str]) -> list[dict[str, Any]]:
    """Tra giá sản phẩm theo tên gần đúng (dùng cho AI/RAG context)."""
    if not names:
        return []
    out: list[dict[str, Any]] = []
    for name in names[:20]:
        product = db.execute(
            select(FoodProduct).where(FoodProduct.name.ilike(f"%{name.strip()}%")).limit(1)
        ).scalars().first()
        if not product:
            continue
        price = latest_price(db, product.id)
        out.append(
            {
                "name": product.name,
                "unit": product.unit,
                "price": float(price.price) if price else None,
                "source": price.source if price else None,
                "is_estimated": bool(price.is_estimated) if price else None,
                "updated_at": price.updated_at.isoformat() if price else None,
            }
        )
    return out


def touch_updated(obj: Any) -> None:
    obj.updated_at = datetime.now(timezone.utc)
