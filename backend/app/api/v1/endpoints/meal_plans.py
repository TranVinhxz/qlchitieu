from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.ollama_client import OllamaUnavailable, extract_json, ollama
from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.food import Recipe
from app.models.meal import MealPlan, MealPlanItem
from app.models.user import User, UserSettings
from app.schemas.common import Message
from app.schemas.more import MealPlanGenerateIn, MealPlanOut, MealPlanItemOut
from app.services import meal as meal_service
from app.services.food import recipe_to_dict
from app.services.meal import create_shopping_list_for_plan, generate_plan, plan_to_dict

router = APIRouter(prefix="/ai/meal-plans", tags=["Gợi ý bữa ăn"])


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return default


def _plan_or_404(db: Session, user: User, plan_id: str) -> MealPlan:
    plan = db.execute(
        select(MealPlan)
        .options(selectinload(MealPlan.items).selectinload(MealPlanItem.recipe).selectinload(Recipe.ingredients))
        .where(MealPlan.id == plan_id)
    ).scalars().first()
    if plan is None or plan.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thực đơn không tồn tại")
    return plan


@router.get("", response_model=list[MealPlanOut], summary="Danh sách thực đơn đã tạo")
def list_plans(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plans = (
        db.execute(
            select(MealPlan)
            .options(selectinload(MealPlan.items).selectinload(MealPlanItem.recipe).selectinload(Recipe.ingredients))
            .where(MealPlan.user_id == user.id)
            .order_by(MealPlan.created_at.desc())
            .limit(30)
        )
        .scalars()
        .unique()
        .all()
    )
    return [plan_to_dict(db, p) for p in plans]


async def _ai_suggest_order(
    db: Session, plan: MealPlan, available: list[str], preferred: list[str], max_cook_minutes: int
) -> tuple[list[str], bool]:
    """Nhờ Ollama đề xuất thứ tự món trong tập món đã có dữ liệu; trả về recipe_id list."""
    try:
        candidates = (
            db.execute(
                select(Recipe)
                .options(selectinload(Recipe.ingredients))
                .where(Recipe.is_active.is_(True), Recipe.cook_minutes <= max_cook_minutes)
                .limit(60)
            )
            .scalars()
            .unique()
            .all()
        )
        catalog = [
            {"id": r.id, "name": r.name, "meal_type": r.meal_type, "cook_minutes": r.cook_minutes}
            for r in candidates
        ]
        items = [
            {"item_id": i.id, "meal_type": i.meal_type, "day": i.day_date.isoformat()}
            for i in plan.items
        ]
        prompt = (
            "Bạn là trợ lý lập thực đơn. Chỉ được chọn món trong DANH SÁCH MÓN bên dưới (theo id). "
            "Hãy đề xuất món phù hợp cho từng bữa, ưu tiên nguyên liệu người dùng đang có, sở thích, "
            "thời gian nấu tối đa, tránh lặp món liên tiếp. Chỉ trả về JSON dạng "
            '{"suggestions": [{"item_id": "...", "recipe_id": "..."}]}.\n'
            f"Nguyên liệu đang có: {', '.join(available) or 'không có thông tin'}\n"
            f"Sở thích: {', '.join(preferred) or 'không có'}\n"
            f"Thời gian nấu tối đa: {max_cook_minutes} phút\n"
            f"DANH SÁCH MÓN: {json.dumps(catalog, ensure_ascii=False)}\n"
            f"CÁC BỮA CẦN GỢI Ý: {json.dumps(items, ensure_ascii=False)}"
        )
        raw = await ollama.chat(
            [
                {"role": "system", "content": "Chỉ trả về JSON hợp lệ, không giải thích."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            num_predict=1500,
            format_json=True,
        )
        parsed = extract_json(raw)
        valid_ids = {r.id for r in candidates}
        suggestions = [
            s
            for s in (parsed.get("suggestions") if isinstance(parsed, dict) else [])
            if isinstance(s, dict) and s.get("recipe_id") in valid_ids and s.get("item_id")
        ]
        return suggestions, True
    except (OllamaUnavailable, ValueError) as exc:
        from app.core.logging import get_logger

        get_logger(__name__).info("AI meal suggestion fallback: %s", exc)
        return [], False


@router.post("/generate", response_model=MealPlanOut, status_code=status.HTTP_201_CREATED, summary="Tạo thực đơn tự động theo ngân sách")
async def generate(
    payload: MealPlanGenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    settings = db.execute(select(UserSettings).where(UserSettings.user_id == user.id)).scalars().first()
    start = payload.start_date or date.today()
    available = payload.available_ingredients or []
    preferred = payload.preferred_foods or (json.loads(settings.preferred_foods) if settings and settings.preferred_foods else [])
    disliked = payload.disliked_foods or (json.loads(settings.disliked_foods) if settings and settings.disliked_foods else [])
    max_cook = payload.max_cook_minutes or (settings.max_cook_minutes if settings else 60)
    goal = payload.goal or (settings.dietary_goal if settings else "")

    # Ngân sách tích hợp: mặc định lấy hạn mức còn lại của danh mục Ăn uống
    # (không tạo cơ chế ngân sách ăn uống riêng). Nếu người dùng nhập ngân sách
    # cao hơn phần còn lại → backend vẫn tạo theo yêu cầu nhưng trả cảnh báo rõ ràng.
    from app.services.finance import food_budget_state

    fb_state = food_budget_state(db, user, date.today())
    daily_budget = payload.daily_budget
    total_budget = payload.total_budget
    budget_warnings: list[str] = []
    if daily_budget is None and total_budget is None and payload.use_food_budget:
        if fb_state["has_budget"] and fb_state["remaining"] > 0:
            # Chỉ dùng phần còn lại cho số ngày thực đơn (tối đa phần còn lại trong tháng)
            remaining_days = max(min(payload.days, fb_state["days_left"]), 1)
            daily_budget = round(fb_state["remaining_per_day"], 2)
            total_budget = round(fb_state["remaining"] * remaining_days / fb_state["days_left"], 2)
            budget_warnings.append(
                f"Ngân sách thực đơn được lấy từ danh mục Ăn uống: còn {fb_state['remaining']:,.0f} đ cho "
                f"{fb_state['days_left']} ngày → khoảng {fb_state['remaining_per_day']:,.0f} đ/ngày."
                .replace(",", ".")
            )
        elif fb_state["has_budget"] and fb_state["remaining"] <= 0:
            budget_warnings.append(
                "Ngân sách danh mục Ăn uống tháng này đã hết — thực đơn sẽ không giới hạn ngân sách. "
                "Hãy tăng ngân sách hoặc điều chỉnh chi tiêu."
            )
        else:
            budget_warnings.append(
                "Chưa thiết lập ngân sách danh mục 'Ăn uống' cho tháng này — thực đơn không bị giới hạn ngân sách."
            )
    elif payload.use_food_budget and fb_state["has_budget"]:
        requested = total_budget if total_budget is not None else (daily_budget * payload.days if daily_budget is not None else 0)
        if requested > fb_state["remaining"]:
            budget_warnings.append(
                f"Mức ngân sách bạn nhập ({requested:,.0f} đ) vượt số tiền còn lại của danh mục Ăn uống "
                f"({fb_state['remaining']:,.0f} đ). Bạn có muốn điều chỉnh không? "
                "Nếu đồng ý, hãy cập nhật ngân sách danh mục hoặc giảm mức chi."
                .replace(",", ".")
            )

    plan = generate_plan(
        db,
        user,
        start_date=start,
        days=payload.days,
        people_count=payload.people_count,
        daily_budget=daily_budget,
        total_budget=total_budget,
        available=available,
        preferred=preferred,
        disliked=disliked,
        max_cook_minutes=max_cook,
        goal=goal,
        meal_types=list(payload.meal_types),
        title=payload.title,
        ai_recipe_ids=None,
    )

    ai_used = False
    if payload.use_ai:
        plan = _plan_or_404(db, user, plan.id)
        suggestions, ai_ok = await _ai_suggest_order(db, plan, available, preferred, max_cook)
        if ai_ok and suggestions:
            # Áp dụng và tính lại chi phí bằng backend
            recipe_ids = {s["recipe_id"] for s in suggestions}
            recipes = {
                r.id: r
                for r in db.execute(
                    select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.id.in_(recipe_ids))
                )
                .scalars()
                .unique()
                .all()
            }
            from app.services.food import recipe_cost

            cost_cache = {rid: recipe_cost(db, r)["estimated_cost"] for rid, r in recipes.items()}
            total = Decimal("0")
            for s in suggestions:
                item = next((i for i in plan.items if i.id == s["item_id"]), None)
                rid = s.get("recipe_id")
                if item is None or rid not in recipes:
                    continue
                item.recipe_id = rid
                ratio = Decimal(item.servings) / Decimal(max(recipes[rid].servings, 1))
                item.estimated_cost = float(Decimal(str(cost_cache[rid])) * ratio)
                item.notes = "Do AI gợi ý; chi phí backend tính lại"
            for item in plan.items:
                total += Decimal(str(item.estimated_cost))
            plan.estimated_cost = float(total)
            plan.notes = json.dumps(
                {**_loads(plan.notes, {}), "ai_used": True}, ensure_ascii=False
            )
            db.commit()
            ai_used = True
    result = plan_to_dict(db, _plan_or_404(db, user, plan.id), food_budget=fb_state)
    result["budget_warnings"] = budget_warnings + result.get("budget_warnings", [])
    return result


@router.get("/{plan_id}", response_model=MealPlanOut, summary="Chi tiết thực đơn")
def get_plan(plan_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.finance import food_budget_state

    return plan_to_dict(db, _plan_or_404(db, user, plan_id), food_budget=food_budget_state(db, user))


@router.post("/{plan_id}/shopping-list", summary="Tạo danh sách đi chợ từ thực đơn")
def make_shopping_list(plan_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.schemas.more import ShoppingListOut

    plan = _plan_or_404(db, user, plan_id)
    shopping = create_shopping_list_for_plan(db, user, plan)
    db.commit()
    db.refresh(shopping)
    return ShoppingListOut.model_validate(shopping)


@router.put("/{plan_id}/items/{item_id}", summary="Đổi món cho một bữa")
def swap_item(
    plan_id: str,
    item_id: str,
    recipe_id: str | None = Query(default=None),
    custom_name: str | None = Query(default=None, max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = _plan_or_404(db, user, plan_id)
    item = next((i for i in plan.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bữa ăn không tồn tại")
    from app.services.food import recipe_cost

    if recipe_id:
        recipe = db.execute(
            select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.id == recipe_id)
        ).scalars().first()
        if recipe is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Món ăn không tồn tại")
        item.recipe_id = recipe.id
        item.custom_name = ""
        ratio = Decimal(item.servings) / Decimal(max(recipe.servings, 1))
        item.estimated_cost = float(Decimal(str(recipe_cost(db, recipe)["estimated_cost"])) * ratio)
        item.notes = "Giá ước tính từ dữ liệu thực phẩm"
    elif custom_name:
        item.recipe_id = None
        item.custom_name = custom_name
        item.estimated_cost = 0
        item.notes = "Món tùy chỉnh (chưa có giá)"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cần recipe_id hoặc custom_name")
    total = sum((Decimal(str(i.estimated_cost)) for i in plan.items), Decimal("0"))
    plan.estimated_cost = float(total)
    db.commit()
    return plan_to_dict(db, _plan_or_404(db, user, plan_id))


@router.delete("/{plan_id}", response_model=Message, summary="Xóa thực đơn")
def delete_plan(plan_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = _plan_or_404(db, user, plan_id)
    db.delete(plan)
    db.commit()
    return Message(message="Đã xóa thực đơn")
