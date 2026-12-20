"""Lập thực đơn thông minh: ưu tiên nguyên liệu có sẵn, ngân sách, sở thích.

Thuật toán xếp bữa chạy hoàn toàn ở backend để đảm bảo chi phí và ngân sách
được tính chính xác. Ollama (nếu bật) chỉ đề xuất thứ tự / món thay thế trong
tập món đã có dữ liệu giá, sau đó backend kiểm tra lại chi phí.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.food import Recipe
from app.models.meal import MealPlan, MealPlanItem
from app.models.user import User
from app.services.food import D, build_shopping_list, recipe_cost, recipe_to_dict

MEAL_TYPES = ("breakfast", "lunch", "dinner")


def _norm(text: str) -> str:
    return text.strip().lower()


def _recipe_matches_available(recipe: Recipe, available: list[str]) -> int:
    """Số nguyên liệu chính đã có sẵn (theo tên gần đúng)."""
    if not available:
        return 0
    count = 0
    for ing in recipe.ingredients:
        ing_name = _norm(ing.name)
        for have in available:
            h = _norm(have)
            if h and (h in ing_name or ing_name in h):
                count += 1
                break
    return count


def _is_disliked(recipe: Recipe, disliked: list[str]) -> bool:
    if not disliked:
        return False
    haystack = " ".join([_norm(recipe.name), *(_norm(i.name) for i in recipe.ingredients)])
    for d in disliked:
        dn = _norm(d)
        if dn and dn in haystack:
            return True
    return False


def _preference_score(recipe: Recipe, preferred: list[str]) -> int:
    if not preferred:
        return 0
    haystack = " ".join([_norm(recipe.name), *(_norm(i.name) for i in recipe.ingredients)])
    return sum(1 for p in preferred if _norm(p) and _norm(p) in haystack)


def _recipe_available_score(recipe: Recipe, available: list[str]) -> float:
    if not available or not recipe.ingredients:
        return 0.0
    return _recipe_matches_available(recipe, available) / len(recipe.ingredients)


def candidate_pool(
    db: Session,
    *,
    meal_type: str,
    max_cook_minutes: int,
    disliked: list[str],
    goal: str = "",
    limit: int = 200,
) -> list[dict[str, Any]]:
    recipes = (
        db.execute(
            select(Recipe)
            .options(selectinload(Recipe.ingredients))
            .where(Recipe.is_active.is_(True), Recipe.meal_type == meal_type, Recipe.cook_minutes <= max_cook_minutes)
            .order_by(Recipe.name.asc())
            .limit(limit)
        )
        .scalars()
        .unique()
        .all()
    )
    pool = []
    for r in recipes:
        if _is_disliked(r, disliked):
            continue
        cost = recipe_cost(db, r)
        pool.append({"recipe": r, "cost": cost["estimated_cost"], "cost_is_estimated": cost["cost_is_estimated"]})
    return pool


def generate_plan(
    db: Session,
    user: User,
    *,
    start_date: date,
    days: int,
    people_count: int,
    daily_budget: float | None,
    total_budget: float | None,
    available: list[str],
    preferred: list[str],
    disliked: list[str],
    max_cook_minutes: int,
    goal: str,
    meal_types: list[str],
    title: str,
    ai_recipe_ids: list[str] | None = None,
) -> MealPlan:
    """Xếp thực đơn tối ưu chi phí, tránh lặp món, ưu tiên nguyên liệu sẵn có và sở thích."""
    pools: dict[str, list[dict[str, Any]]] = {
        mt: candidate_pool(
            db, meal_type=mt, max_cook_minutes=max_cook_minutes, disliked=disliked, goal=goal
        )
        for mt in meal_types
    }
    ai_ids = set(ai_recipe_ids or [])
    budget = total_budget if total_budget is not None else (daily_budget * days if daily_budget is not None else None)

    plan = MealPlan(
        user_id=user.id,
        title=title or f"Thực đơn {days} ngày từ {start_date:%d/%m/%Y}",
        start_date=start_date,
        days=days,
        people_count=people_count,
        budget=budget,
        estimated_cost=0,
        status="draft",
        notes=json.dumps(
            {
                "goal": goal,
                "available_ingredients": available,
                "preferred_foods": preferred,
                "disliked_foods": disliked,
                "max_cook_minutes": max_cook_minutes,
                "ai_used": bool(ai_ids),
            },
            ensure_ascii=False,
        ),
    )
    db.add(plan)
    db.flush()

    used_counts: dict[str, int] = {}
    total_cost = Decimal("0")
    # Theo dõi ngân sách còn lại mỗi ngày
    per_day_budget = (Decimal(str(budget)) / Decimal(days)) if budget is not None else None

    for day_index in range(days):
        day_date = start_date + timedelta(days=day_index)
        day_spent = Decimal("0")
        for mt in meal_types:
            pool = pools.get(mt) or []
            if not pool:
                # Không có món phù hợp → ghi chú món tùy chỉnh để người dùng bổ sung
                db.add(
                    MealPlanItem(
                        meal_plan_id=plan.id,
                        day_date=day_date,
                        meal_type=mt,
                        recipe_id=None,
                        custom_name="Chưa có món phù hợp",
                        servings=people_count,
                        estimated_cost=0,
                        notes="Không tìm thấy món thỏa điều kiện (thời gian nấu / món không thích).",
                    )
                )
                continue

            remaining_today = None
            if per_day_budget is not None:
                remaining_today = per_day_budget - day_spent

            def score(cand: dict[str, Any]) -> tuple:
                r: Recipe = cand["recipe"]
                servings_ratio = Decimal(people_count) / Decimal(max(r.servings, 1))
                cost = Decimal(str(cand["cost"])) * servings_ratio
                # Ưu tiên: nằm trong gợi ý AI, còn vừa ngân sách ngày, nguyên liệu sẵn có,
                # ít dùng (tránh lặp món), sở thích, rẻ
                fits = 0 if remaining_today is None else (1 if cost <= remaining_today else 0)
                ai_bonus = 1 if r.id in ai_ids else 0
                return (
                    ai_bonus,
                    fits,
                    _recipe_available_score(r, available),
                    -used_counts.get(r.id, 0),
                    _preference_score(r, preferred),
                    -float(cost),
                )

            pool_sorted = sorted(pool, key=score, reverse=True)
            chosen = pool_sorted[0]
            # Nếu vượt ngân sách ngày, thử món rẻ hơn
            if remaining_today is not None and remaining_today > 0:
                affordable = [
                    c
                    for c in pool_sorted
                    if Decimal(str(c["cost"])) * Decimal(people_count) / Decimal(max(c["recipe"].servings, 1))
                    <= remaining_today
                ]
                if affordable:
                    chosen = affordable[0]

            recipe: Recipe = chosen["recipe"]
            servings = people_count
            ratio = Decimal(servings) / Decimal(max(recipe.servings, 1))
            cost = Decimal(str(chosen["cost"])) * ratio
            total_cost += cost
            day_spent += cost
            used_counts[recipe.id] = used_counts.get(recipe.id, 0) + 1
            db.add(
                MealPlanItem(
                    meal_plan_id=plan.id,
                    day_date=day_date,
                    meal_type=mt,
                    recipe_id=recipe.id,
                    custom_name="",
                    servings=servings,
                    estimated_cost=float(cost),
                    notes="Giá ước tính từ dữ liệu thực phẩm" if chosen["cost_is_estimated"] else "",
                )
            )

    plan.estimated_cost = float(total_cost)
    db.commit()
    db.refresh(plan)
    return plan


def plan_estimated_servings(plan: MealPlan) -> list[tuple[Recipe, int]]:
    """Danh sách (recipe, servings) của các món trong kế hoạch (bỏ qua món tùy chỉnh)."""
    out: list[tuple[Recipe, int]] = []
    for item in plan.items:
        if item.recipe is not None:
            out.append((item.recipe, item.servings))
    return out


def plan_to_dict(db: Session, plan: MealPlan, *, food_budget: dict[str, Any] | None = None) -> dict[str, Any]:
    items_out: list[dict[str, Any]] = []
    for item in plan.items:
        cost_info = recipe_cost(db, item.recipe) if item.recipe else None
        recipe_dict = recipe_to_dict(db, item.recipe) if item.recipe else None
        items_out.append(
            {
                "id": item.id,
                "day_date": item.day_date,
                "meal_type": item.meal_type,
                "recipe_id": item.recipe_id,
                "custom_name": item.custom_name,
                "name": recipe_dict["name"] if recipe_dict else item.custom_name,
                "servings": item.servings,
                "estimated_cost": float(item.estimated_cost),
                "cost_is_estimated": bool(cost_info["cost_is_estimated"]) if cost_info else False,
                "cook_minutes": recipe_dict["cook_minutes"] if recipe_dict else None,
                "image_url": recipe_dict["image_url"] if recipe_dict else None,
                "notes": item.notes,
                "ingredients": recipe_dict["ingredients"] if recipe_dict else [],
            }
        )
    budget = float(plan.budget) if plan.budget is not None else None
    warnings: list[str] = []
    if budget is not None and float(plan.estimated_cost) > budget:
        warnings.append(
            f"Chi phí thực đơn ({float(plan.estimated_cost):,.0f} đ) vượt ngân sách ({budget:,.0f} đ) "
            f"{float(plan.estimated_cost) - budget:,.0f} đ."
        )
    if food_budget:
        if not food_budget.get("has_budget"):
            warnings.append(
                "Bạn chưa thiết lập ngân sách danh mục 'Ăn uống' tháng này — chi phí thực đơn chỉ là tham khảo."
            )
        elif budget is not None and budget > float(food_budget.get("remaining") or 0):
            warnings.append(
                f"Ngân sách thực đơn ({budget:,.0f} đ) vượt số tiền còn lại của danh mục Ăn uống "
                f"({float(food_budget['remaining']):,.0f} đ). Hãy điều chỉnh mức chi hoặc giảm thực đơn."
            )
    return {
        "id": plan.id,
        "title": plan.title,
        "start_date": plan.start_date,
        "days": plan.days,
        "people_count": plan.people_count,
        "budget": budget,
        "estimated_cost": float(plan.estimated_cost),
        "budget_remaining": round(budget - float(plan.estimated_cost), 2) if budget is not None else None,
        "within_budget": (float(plan.estimated_cost) <= budget) if budget is not None else True,
        "status": plan.status,
        "notes": plan.notes,
        "items": items_out,
        "food_budget": food_budget,
        "budget_warnings": warnings,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
    }


def create_shopping_list_for_plan(db: Session, user: User, plan: MealPlan) -> Any:
    from app.services.food import aggregate_ingredients

    recipes = plan_estimated_servings(plan)
    ingredients = aggregate_ingredients(recipes)
    return build_shopping_list(
        db,
        user,
        ingredients,
        meal_plan_id=plan.id,
        title=f"Đi chợ cho: {plan.title}",
    )


def apply_ai_suggestions(plan: MealPlan, suggestions: list[dict[str, Any]]) -> int:
    """Áp dụng danh sách gợi ý AI: [{'item_id':..., 'recipe_id':...}] nếu hợp lệ."""
    items = {i.id: i for i in plan.items}
    changed = 0
    for s in suggestions or []:
        item = items.get(s.get("item_id"))
        rid = s.get("recipe_id")
        if item is not None and rid and item.recipe_id != rid:
            item.recipe_id = rid
            changed += 1
    return changed
