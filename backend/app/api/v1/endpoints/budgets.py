from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.finance import Budget
from app.models.user import Category, User
from app.schemas.common import Message
from app.schemas.finance import BudgetCompareOut, BudgetCreate, BudgetOut, BudgetUpdate
from app.services.finance import (
    budget_progress,
    generate_alerts,
    month_bounds,
    month_key,
    prev_month,
)

router = APIRouter(prefix="/budgets", tags=["Ngân sách"])


def _month_date(month: str) -> date:
    try:
        return month_bounds(month)[0]
    except (ValueError, IndexError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Tháng không hợp lệ, định dạng YYYY-MM"
        ) from exc


@router.get("", response_model=list[BudgetOut], summary="Ngân sách theo tháng (kèm tiến độ đã tính)")
def list_budgets(
    month: str | None = Query(default=None, description="YYYY-MM; mặc định tháng hiện tại"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return budget_progress(db, user, month or date.today())


@router.get("/food-budget", summary="Trạng thái ngân sách danh mục Ăn uống (dùng cho lập thực đơn)")
def food_budget(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.finance import food_budget_state

    return food_budget_state(db, user)


@router.post("", response_model=BudgetOut, status_code=status.HTTP_201_CREATED, summary="Thiết lập ngân sách")
def create_budget(payload: BudgetCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    month_date = _month_date(payload.month)
    if payload.category_id is not None:
        cat = db.get(Category, payload.category_id)
        if cat is None or (cat.user_id is not None and cat.user_id != user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh mục không tồn tại")
        if cat.type != "expense":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Chỉ đặt ngân sách cho danh mục chi tiêu"
            )
    dup = db.execute(
        select(Budget).where(
            Budget.user_id == user.id,
            Budget.month == month_date,
            Budget.category_id == payload.category_id if payload.category_id else Budget.category_id.is_(None),
        )
    ).scalars().first()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ngân sách cho danh mục này trong tháng đã tồn tại. Hãy sửa thay vì tạo mới.",
        )
    budget = Budget(
        user_id=user.id,
        category_id=payload.category_id,
        month=month_date,
        amount=payload.amount,
        period_type=payload.period_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    generate_alerts(db, user)
    for item in budget_progress(db, user, month_date):
        if item["id"] == budget.id:
            return item
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không tạo được ngân sách")


@router.put("/{budget_id}", response_model=BudgetOut, summary="Sửa ngân sách")
def update_budget(
    budget_id: str, payload: BudgetUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    budget = db.get(Budget, budget_id)
    if budget is None or budget.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ngân sách không tồn tại")
    data = payload.model_dump(exclude_unset=True)
    if "amount" in data and data["amount"] is not None:
        budget.amount = data["amount"]
    if "category_id" in data:
        if data["category_id"] is not None:
            cat = db.get(Category, data["category_id"])
            if cat is None or (cat.user_id is not None and cat.user_id != user.id):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh mục không tồn tại")
        budget.category_id = data["category_id"]
    db.commit()
    db.refresh(budget)
    generate_alerts(db, user)
    for item in budget_progress(db, user, budget.month):
        if item["id"] == budget.id:
            return item
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không cập nhật được ngân sách")


@router.delete("/{budget_id}", response_model=Message, summary="Xóa ngân sách")
def delete_budget(budget_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    budget = db.get(Budget, budget_id)
    if budget is None or budget.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ngân sách không tồn tại")
    db.delete(budget)
    db.commit()
    return Message(message="Đã xóa ngân sách")


@router.get("/compare/months", response_model=list[BudgetCompareOut], summary="So sánh ngân sách giữa các tháng")
def compare_months(
    month: str | None = Query(default=None, description="Tháng kết thúc, YYYY-MM"),
    months: int = Query(default=3, ge=1, le=12),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    end_month = _month_date(month) if month else date.today().replace(day=1)
    cursor = end_month
    result: list[BudgetCompareOut] = []
    for _ in range(months):
        progress = budget_progress(db, user, cursor)
        result.append(
            BudgetCompareOut(
                month=month_key(cursor),
                total_budget=round(sum(p["amount"] for p in progress), 2),
                total_spent=round(sum(p["spent"] for p in progress), 2),
                by_category=[
                    {
                        "category_id": p["category_id"],
                        "name": p["category_name"],
                        "budget": p["amount"],
                        "spent": p["spent"],
                        "remaining": p["remaining"],
                        "percent": p["percent"],
                    }
                    for p in progress
                ],
            )
        )
        cursor = prev_month(cursor)
    result.reverse()
    return result
