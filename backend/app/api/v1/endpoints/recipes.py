from __future__ import annotations

import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.food import FoodProduct, Recipe, RecipeIngredient
from app.models.user import User
from app.schemas.common import Message
from app.schemas.more import RecipeCreate, RecipeOut, RecipeUpdate
from app.services.food import recipe_to_dict

router = APIRouter(prefix="/recipes", tags=["Món ăn"])


def _recipe_or_404(db: Session, recipe_id: str) -> Recipe:
    recipe = db.execute(
        select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.id == recipe_id)
    ).scalars().first()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Món ăn không tồn tại")
    return recipe


def _apply_ingredients(db: Session, recipe: Recipe, ingredients: list) -> None:
    # Dùng quan hệ (relationship) để collection recipe.ingredients luôn đồng bộ trong session
    recipe.ingredients.clear()
    db.flush()
    for ing in ingredients:
        data = ing.model_dump() if hasattr(ing, "model_dump") else ing
        product_id = data.get("product_id")
        if product_id:
            if db.get(FoodProduct, product_id) is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=f"Thực phẩm {product_id} không tồn tại"
                )
        recipe.ingredients.append(
            RecipeIngredient(
                product_id=product_id,
                name=data["name"],
                quantity=Decimal(str(data["quantity"])),
                unit=data.get("unit", ""),
                note=data.get("note", ""),
            )
        )
    db.flush()


@router.get("", response_model=list[RecipeOut], summary="Danh sách món ăn (tìm kiếm + lọc)")
def list_recipes(
    search: str | None = Query(default=None, max_length=200),
    meal_type: str | None = Query(default=None, pattern="^(breakfast|lunch|dinner|snack)$"),
    max_cook_minutes: int | None = Query(default=None, ge=1, le=600),
    tag: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.is_active.is_(True))
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(Recipe.name.ilike(like) | Recipe.description.ilike(like))
    if meal_type:
        stmt = stmt.where(Recipe.meal_type == meal_type)
    if max_cook_minutes:
        stmt = stmt.where(Recipe.cook_minutes <= max_cook_minutes)
    recipes = (
        db.execute(stmt.order_by(Recipe.name.asc()).offset(offset).limit(limit)).scalars().unique().all()
    )
    result = []
    for r in recipes:
        d = recipe_to_dict(db, r)
        if tag and tag.lower() not in [str(t).lower() for t in d["tags"]]:
            continue
        result.append(d)
    return result


@router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED, summary="Thêm món ăn")
def create_recipe(payload: RecipeCreate, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recipe = Recipe(
        name=payload.name,
        description=payload.description,
        image_url=payload.image_url,
        meal_type=payload.meal_type,
        cook_minutes=payload.cook_minutes,
        servings=payload.servings,
        instructions=json.dumps(payload.instructions, ensure_ascii=False),
        calories=payload.calories,
        protein=payload.protein,
        fat=payload.fat,
        carbs=payload.carbs,
        tags=json.dumps(payload.tags, ensure_ascii=False),
    )
    db.add(recipe)
    db.flush()
    _apply_ingredients(db, recipe, payload.ingredients)
    db.commit()
    return recipe_to_dict(db, _recipe_or_404(db, recipe.id))


@router.get("/{recipe_id}", response_model=RecipeOut, summary="Chi tiết món ăn")
def get_recipe(recipe_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return recipe_to_dict(db, _recipe_or_404(db, recipe_id))


@router.put("/{recipe_id}", response_model=RecipeOut, summary="Sửa món ăn")
def update_recipe(
    recipe_id: str, payload: RecipeUpdate, _: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    recipe = _recipe_or_404(db, recipe_id)
    data = payload.model_dump(exclude_unset=True, exclude={"ingredients", "instructions", "tags"})
    for key, value in data.items():
        if value is not None:
            setattr(recipe, key, value)
    if payload.instructions is not None:
        recipe.instructions = json.dumps(payload.instructions, ensure_ascii=False)
    if payload.tags is not None:
        recipe.tags = json.dumps(payload.tags, ensure_ascii=False)
    if payload.ingredients is not None:
        _apply_ingredients(db, recipe, payload.ingredients)
    db.commit()
    return recipe_to_dict(db, _recipe_or_404(db, recipe.id))


@router.delete("/{recipe_id}", response_model=Message, summary="Xóa món ăn")
def delete_recipe(recipe_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.meal import MealPlanItem

    used = db.execute(select(MealPlanItem.id).where(MealPlanItem.recipe_id == recipe_id).limit(1)).scalars().first()
    if used:
        # Không xóa cứng nếu đang được dùng trong thực đơn → ẩn món
        recipe = _recipe_or_404(db, recipe_id)
        recipe.is_active = False
        db.commit()
        return Message(message="Món đang được dùng trong thực đơn nên đã được ẩn thay vì xóa")
    recipe = _recipe_or_404(db, recipe_id)
    db.delete(recipe)
    db.commit()
    return Message(message="Đã xóa món ăn")
