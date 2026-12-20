from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import Message
from app.schemas.more import (
    AlertListOut,
    AlertOut,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
)
from app.models.finance import SavingsGoal
from app.services.finance import generate_alerts, month_bounds, reports_overview, savings_goal_progress

router = APIRouter(tags=["Báo cáo, Mục tiêu tiết kiệm & Cảnh báo"])


# ---------------------------- Dashboard / Báo cáo ----------------------------


@router.get("/dashboard", summary="Tổng quan dashboard")
def get_dashboard(
    month: str | None = Query(default=None, description="YYYY-MM"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.finance import dashboard_summary

    try:
        return dashboard_summary(db, user, month)
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tháng không hợp lệ") from exc


@router.get("/reports/overview", summary="Báo cáo thống kê theo khoảng thời gian")
def report_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    if start_date is None and end_date is None:
        start_date, end_date = month_bounds(today)
    elif start_date is None:
        start_date = month_bounds(end_date)[0]
    elif end_date is None:
        end_date = month_bounds(start_date)[1]
    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_date phải trước end_date")
    if (end_date - start_date).days > 366 * 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Khoảng thời gian tối đa 3 năm"
        )
    return reports_overview(db, user, start_date, end_date)


# ---------------------------- Mục tiêu tiết kiệm ----------------------------


def _own_goal(db: Session, user: User, goal_id: str) -> SavingsGoal:
    goal = db.get(SavingsGoal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mục tiêu không tồn tại")
    return goal


@router.get("/savings-goals", response_model=list[SavingsGoalOut], summary="Danh sách mục tiêu tiết kiệm")
def list_goals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == user.id)
        .order_by(SavingsGoal.created_at.desc())
        .all()
    )
    return [savings_goal_progress(g) for g in goals]


@router.post(
    "/savings-goals", response_model=SavingsGoalOut, status_code=status.HTTP_201_CREATED, summary="Tạo mục tiêu tiết kiệm"
)
def create_goal(payload: SavingsGoalCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.deadline and payload.deadline <= date.today():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thời hạn phải sau ngày hôm nay")
    if payload.current_amount > payload.target_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Số tiền hiện có không thể lớn hơn mục tiêu"
        )
    goal = SavingsGoal(user_id=user.id, **payload.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return savings_goal_progress(goal)


@router.put("/savings-goals/{goal_id}", response_model=SavingsGoalOut, summary="Cập nhật mục tiêu tiết kiệm")
def update_goal(
    goal_id: str, payload: SavingsGoalUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    goal = _own_goal(db, user, goal_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is not None or key == "deadline":
            setattr(goal, key, value)
    if goal.current_amount > goal.target_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Số tiền hiện có không thể lớn hơn mục tiêu"
        )
    db.commit()
    db.refresh(goal)
    return savings_goal_progress(goal)


@router.delete("/savings-goals/{goal_id}", response_model=Message, summary="Xóa mục tiêu tiết kiệm")
def delete_goal(goal_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = _own_goal(db, user, goal_id)
    db.delete(goal)
    db.commit()
    return Message(message="Đã xóa mục tiêu tiết kiệm")


@router.post("/savings-goals/{goal_id}/contribute", response_model=SavingsGoalOut, summary="Góp tiền vào quỹ tiết kiệm")
def contribute(
    goal_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.savings import contribute_to_goal

    goal = _own_goal(db, user, goal_id)
    amount = payload.get("amount")
    if amount is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Thiếu số tiền góp")
    goal = contribute_to_goal(
        db, user, goal, __import__("decimal").Decimal(str(amount)), wallet_id=payload.get("wallet_id"), note=payload.get("note", "")
    )
    return savings_goal_progress(goal)


@router.post("/savings-goals/{goal_id}/withdraw", response_model=SavingsGoalOut, summary="Rút tiền khỏi quỹ tiết kiệm")
def withdraw(
    goal_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.savings import withdraw_from_goal

    goal = _own_goal(db, user, goal_id)
    amount = payload.get("amount")
    if amount is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Thiếu số tiền rút")
    goal = withdraw_from_goal(
        db, user, goal, __import__("decimal").Decimal(str(amount)), wallet_id=payload.get("wallet_id"), note=payload.get("note", "")
    )
    return savings_goal_progress(goal)


@router.post("/savings-goals/{goal_id}/plan", summary="AI đề xuất kế hoạch tiết kiệm cho mục tiêu")
async def goal_savings_plan(goal_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Gọi Ollama (nếu có) để đề xuất kế hoạch; luôn kèm số liệu backend tính (tháng còn lại, cần tiết kiệm/tháng)."""
    from app.ai.finance_context import build_minimal_context
    from app.ai.ollama_client import OllamaUnavailable, extract_json, ollama

    goal = _own_goal(db, user, goal_id)
    p = savings_goal_progress(goal)
    base_plan = (
        f"Mục tiêu '{goal.name}': cần {p['target_amount']:,.0f} đ, đã có {p['current_amount']:,.0f} đ, "
        f"còn thiếu {p['remaining']:,.0f} đ."
    ).replace(",", ".")
    if p["monthly_required"] is not None:
        base_plan += (
            f" Còn {p['months_left']} tháng → cần tiết kiệm khoảng {p['monthly_required']:,.0f} đ/tháng."
        ).replace(",", ".")

    ai_available = True
    ai_text = ""
    try:
        finance_ctx = build_minimal_context(db, user)
        prompt = (
            "Bạn là cố vấn tài chính cá nhân. Hãy đề xuất kế hoạch tiết kiệm NGẮN GỌN, thực tế cho mục tiêu dưới đây, "
            "dựa trên tình hình tài chính thực tế (chỉ dùng số liệu được cung cấp, không bịa số). "
            "Đề xuất 3-5 hành động cụ thể và cách theo dõi tiến độ hằng tháng. "
            'Trả về JSON hợp lệ duy nhất: {"answer": "<kế hoạch bằng tiếng Việt, tối đa 200 từ>"}.\n\n'
            f"[DỮ LIỆU MỤC TIÊU] {base_plan}\n"
            f"[DỮ LIỆU TÀI CHÍNH] {finance_ctx}\n"
            f"[THU NHẬP THIẾT LẬP] {float(user.settings.monthly_income) if user.settings else 0:,.0f} đ/tháng."
        )
        raw = await ollama.chat(
            [
                {"role": "system", "content": "Chỉ trả về JSON hợp lệ dạng {\"answer\": \"...\"} bằng tiếng Việt."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
            num_predict=450,
            format_json=True,
        )
        parsed = extract_json(raw)
        if isinstance(parsed, dict):
            ai_text = str(parsed.get("answer") or "").strip()
        elif isinstance(parsed, str):
            ai_text = parsed.strip()
        if not ai_text:
            raise OllamaUnavailable("Phản hồi rỗng")
    except (OllamaUnavailable, ValueError):
        ai_available = False

    if ai_available and ai_text:
        plan_text = ai_text
    else:
        # Fallback: kế hoạch tính từ số liệu backend
        lines = [
            base_plan,
            "Gợi ý (do hệ thống tính, chưa có AI):",
            "1. Trích ngay khoản tiết kiệm cố định vào đầu tháng (trả cho bản thân trước).",
        ]
        if p["monthly_required"] is not None:
            lines.append(
                f"2. Đặt mục tiêu tiết kiệm tối thiểu {p['monthly_required']:,.0f} đ/tháng và theo dõi tiến độ mỗi tháng."
            )
        lines.append("3. Rà soát các khoản chi linh hoạt (ăn ngoài, giải trí) để tìm thêm khoản cắt giảm.")
        lines.append("4. Cập nhật 'Đã tiết kiệm' trong ứng dụng mỗi khi có thêm tiền để theo dõi tiến độ.")
        plan_text = "\n".join(lines).replace(",", ".")

    return {
        "goal_id": goal.id,
        "goal_name": goal.name,
        "plan": plan_text,
        "ai_available": ai_available,
        "target_amount": p["target_amount"],
        "current_amount": p["current_amount"],
        "remaining": p["remaining"],
        "monthly_required": p["monthly_required"],
        "months_left": p["months_left"],
    }


# ---------------------------- Cảnh báo ----------------------------


@router.get("/alerts", response_model=AlertListOut, summary="Danh sách cảnh báo")
def list_alerts(
    only_unread: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy import func, select

    from app.models.chatbot import Alert

    # Sinh cảnh báo mới theo dữ liệu hiện tại rồi trả về danh sách
    generate_alerts(db, user)
    filters = [Alert.user_id == user.id]
    if only_unread:
        filters.append(Alert.is_read.is_(False))
    rows = (
        db.execute(
            select(Alert).where(*filters).order_by(Alert.created_at.desc()).limit(limit)
        )
        .scalars()
        .all()
    )
    total = int(db.execute(select(func.count(Alert.id)).where(*filters)).scalar_one())
    unread = int(
        db.execute(
            select(func.count(Alert.id)).where(Alert.user_id == user.id, Alert.is_read.is_(False))
        ).scalar_one()
    )
    return AlertListOut(items=rows, total=total, unread=unread)


@router.post("/alerts/{alert_id}/read", response_model=AlertOut, summary="Đánh dấu cảnh báo đã đọc")
def mark_alert_read(alert_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.chatbot import Alert

    alert = db.get(Alert, alert_id)
    if alert is None or alert.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cảnh báo không tồn tại")
    alert.is_read = True
    db.commit()
    db.refresh(alert)
    return alert


@router.post("/alerts/read-all", response_model=Message, summary="Đánh dấu tất cả cảnh báo đã đọc")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import update

    from app.models.chatbot import Alert

    db.execute(update(Alert).where(Alert.user_id == user.id, Alert.is_read.is_(False)).values(is_read=True))
    db.commit()
    return Message(message="Đã đánh dấu tất cả cảnh báo là đã đọc")


@router.delete("/alerts/{alert_id}", response_model=Message, summary="Xóa cảnh báo")
def delete_alert(alert_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.chatbot import Alert

    alert = db.get(Alert, alert_id)
    if alert is None or alert.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cảnh báo không tồn tại")
    db.delete(alert)
    db.commit()
    return Message(message="Đã xóa cảnh báo")
