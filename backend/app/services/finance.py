"""Nghiệp vụ tài chính: tính ngân sách, dashboard, báo cáo, cảnh báo.

Mọi phép tính tiền tệ quan trọng đều thực hiện ở backend bằng Decimal,
AI không được tự bịa hay tự tính số liệu tài chính.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.chatbot import Alert
from app.models.finance import Budget, SavingsGoal, Transaction
from app.models.user import Category, User


def D(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def money(value: Any) -> float:
    return float(q2(D(value)))


def month_bounds(month: str | date) -> tuple[date, date]:
    """Nhận 'YYYY-MM' hoặc date → (ngày đầu tháng, ngày cuối tháng)."""
    if isinstance(month, str):
        year, mon = int(month[:4]), int(month[5:7])
    else:
        year, mon = month.year, month.month
    start = date(year, mon, 1)
    if mon == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, mon + 1, 1)
    return start, end - timedelta(days=1)


def month_key(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def prev_month(value: date) -> date:
    return (value.replace(day=1) - timedelta(days=1)).replace(day=1)


def _sum_transactions(
    db: Session, user_id: str, start: date, end: date, txn_type: str | None = None
) -> Decimal:
    stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
        Transaction.status == "posted",
    )
    if txn_type:
        stmt = stmt.where(Transaction.type == txn_type)
    return D(db.execute(stmt).scalar_one())


def _sum_by_category(
    db: Session, user_id: str, start: date, end: date, txn_type: str = "expense"
) -> dict[str, Decimal]:
    stmt = (
        select(Transaction.category_id, func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
            Transaction.type == txn_type,
            Transaction.status == "posted",
        )
        .group_by(Transaction.category_id)
    )
    return {cid: D(total) for cid, total in db.execute(stmt).all()}


def budget_status(percent: float) -> str:
    if percent >= 100:
        return "exceeded"
    if percent >= 90:
        return "critical"
    if percent >= 80:
        return "warning"
    return "ok"


def _budget_period(b: Budget) -> tuple[date, date]:
    """Kỳ hiệu lực của ngân sách: ưu tiên start_date/end_date nếu có, nếu không dùng tháng."""
    if b.start_date and b.end_date:
        return b.start_date, b.end_date
    return month_bounds(b.month)


def budget_progress(db: Session, user: User, month: str | date) -> list[dict[str, Any]]:
    """Tính tiến độ các ngân sách có kỳ bao phủ tháng đang xem (backend tính 100%)."""
    start, end = month_bounds(month)
    month_start = start
    all_budgets = db.execute(
        select(Budget)
        .where(Budget.user_id == user.id)
        .order_by(Budget.created_at.asc())
    ).scalars().all()
    # Chỉ lấy ngân sách tháng này HOẶC ngân sách có kỳ (start_date..end_date) giao với tháng
    budgets = []
    for b in all_budgets:
        b_start, b_end = _budget_period(b)
        if b.month == month_start or (b.start_date and b.start_date <= end and b.end_date and b.end_date >= start):
            budgets.append((b, b_start, b_end))
    spent_by_cat = _sum_by_category(db, user.id, start, end, "expense")
    total_spent = sum(spent_by_cat.values(), Decimal("0"))

    result: list[dict[str, Any]] = []
    for b, b_start, b_end in budgets:
        amount = D(b.amount)
        # Chi tiêu trong kỳ ngân sách (giao với tháng đang xem)
        eff_start, eff_end = max(b_start, start), min(b_end, end)
        period_spent = _sum_by_category(db, user.id, eff_start, eff_end, "expense") if (b.start_date and b.end_date) else spent_by_cat
        period_total = sum(period_spent.values(), Decimal("0"))
        spent = period_spent.get(b.category_id, Decimal("0")) if b.category_id else (period_total if (b.start_date and b.end_date) else total_spent)
        remaining = amount - spent
        percent = float((spent / amount * 100) if amount > 0 else Decimal("0"))
        percent_rounded = round(percent, 2)
        warnings = [t for t in settings.BUDGET_WARNING_THRESHOLDS if percent >= t]
        category = db.get(Category, b.category_id) if b.category_id else None
        result.append(
            {
                "id": b.id,
                "user_id": b.user_id,
                "category_id": b.category_id,
                "category_name": category.name if category else "Tất cả danh mục",
                "category_color": category.color if category else "#6366f1",
                "month": month_key(b.month),
                "period_type": b.period_type,
                "start_date": b.start_date,
                "end_date": b.end_date,
                "amount": money(amount),
                "spent": money(spent),
                "remaining": money(remaining),
                "percent": percent_rounded,
                "status": budget_status(percent_rounded),
                "warnings": warnings,
                "created_at": b.created_at,
            }
        )
    return result


def food_budget_state(db: Session, user: User, today: date | None = None) -> dict[str, Any]:
    """Trạng thái ngân sách danh mục Ăn uống trong tháng — nguồn duy nhất cho lập thực đơn.

    Trả về: có ngân sách hay chưa, hạn mức, đã chi, còn lại, số ngày còn lại trong tháng,
    mức chi trung bình/ngày còn được phép.
    """
    today = today or date.today()
    start, end = month_bounds(today)
    mk = month_key(today)
    progress = budget_progress(db, user, start)
    food_budget = None
    for p in progress:
        if p["category_name"] == "Ăn uống":
            food_budget = p
            break
    # Nếu chưa có ngân sách danh mục Ăn uống, vẫn tính chi tiêu Ăn uống thực tế
    cat = db.execute(
        select(Category).where(Category.name == "Ăn uống", (Category.user_id == user.id) | (Category.user_id.is_(None)))
    ).scalars().first()
    spent = Decimal("0")
    if cat:
        spent = _sum_transactions_by_category(db, user.id, cat.id, start, min(end, today))
    days_left = (end - today).days + 1  # tính cả hôm nay
    if food_budget:
        amount = D(food_budget["amount"])
        spent_total = D(food_budget["spent"])
        remaining = D(food_budget["remaining"])
        has_budget = True
        budget_id = food_budget["id"]
    else:
        amount = Decimal("0")
        spent_total = spent
        remaining = Decimal("0")
        has_budget = False
        budget_id = None
    per_day = (remaining / Decimal(days_left)) if has_budget and days_left > 0 and remaining > 0 else Decimal("0")
    return {
        "month": mk,
        "category_id": cat.id if cat else None,
        "has_budget": has_budget,
        "budget_id": budget_id,
        "amount": money(amount),
        "spent": money(spent_total),
        "remaining": money(remaining),
        "days_left": days_left,
        "remaining_per_day": money(per_day),
    }


def _sum_transactions_by_category(
    db: Session, user_id: str, category_id: str, start: date, end: date, txn_type: str = "expense"
) -> Decimal:
    stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.user_id == user_id,
        Transaction.category_id == category_id,
        Transaction.transaction_date >= start,
        Transaction.transaction_date <= end,
        Transaction.type == txn_type,
        Transaction.status == "posted",
    )
    return D(db.execute(stmt).scalar_one())


def dashboard_summary(db: Session, user: User, month: str | None = None) -> dict[str, Any]:
    today = date.today()
    if month:
        start, end = month_bounds(month)
    else:
        start, end = month_bounds(today)
    p_start, p_end = month_bounds(prev_month(start))

    income = _sum_transactions(db, user.id, start, end, "income")
    expense = _sum_transactions(db, user.id, start, end, "expense")
    balance = income - expense
    savings_rate = float((balance / income * 100) if income > 0 else Decimal("0"))
    prev_income = _sum_transactions(db, user.id, p_start, p_end, "income")
    prev_expense = _sum_transactions(db, user.id, p_start, p_end, "expense")

    spent_by_cat = _sum_by_category(db, user.id, start, end, "expense")
    cat_rows = db.execute(
        select(Category).where(
            (Category.user_id == user.id) | (Category.user_id.is_(None))
        )
    ).scalars().all()
    cat_map = {c.id: c for c in cat_rows}
    by_category = []
    for cid, total in sorted(spent_by_cat.items(), key=lambda kv: kv[1], reverse=True):
        cat = cat_map.get(cid)
        by_category.append(
            {
                "category_id": cid,
                "name": cat.name if cat else "Khác",
                "color": cat.color if cat else "#94a3b8",
                "amount": money(total),
                "percent": round(float(total / expense * 100), 2) if expense > 0 else 0.0,
            }
        )

    # Biểu đồ thu chi 6 tháng gần nhất (kết thúc ở tháng đang xem)
    monthly: list[dict[str, Any]] = []
    cursor = start
    for _ in range(6):
        m_start, m_end = month_bounds(cursor)
        monthly.append(
            {
                "month": month_key(m_start),
                "income": money(_sum_transactions(db, user.id, m_start, m_end, "income")),
                "expense": money(_sum_transactions(db, user.id, m_start, m_end, "expense")),
            }
        )
        cursor = prev_month(cursor)
    monthly.reverse()

    recent = db.execute(
        select(Transaction)
        .where(Transaction.user_id == user.id)
        .order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
        .limit(8)
    ).scalars().all()

    budgets = budget_progress(db, user, start)
    unread_alerts = db.execute(
        select(func.count(Alert.id)).where(Alert.user_id == user.id, Alert.is_read.is_(False))
    ).scalar_one()

    # Tóm tắt ví (multi-wallet)
    from app.services.wallet import wallets_summary

    wallets = wallets_summary(db, user)
    active_wallets = [w for w in wallets if w["is_active"]]
    wallet_totals: dict[str, float] = {}
    for w in active_wallets:
        wallet_totals[w["wallet_type"]] = round(wallet_totals.get(w["wallet_type"], 0.0) + w["balance"], 2)
    wallet_names = {w["id"]: w["name"] for w in wallets}

    # Mục tiêu tiết kiệm (tối đa 4) cho Dashboard
    from app.models.finance import SavingsGoal

    goal_rows = (
        db.execute(
            select(SavingsGoal).where(SavingsGoal.user_id == user.id).order_by(SavingsGoal.created_at.desc()).limit(4)
        )
        .scalars()
        .all()
    )
    savings_goals = [savings_goal_progress(g) for g in goal_rows]

    return {
        "month": month_key(start),
        "total_income": money(income),
        "total_expense": money(expense),
        "balance": money(balance),
        "total_assets": round(sum(w["balance"] for w in active_wallets), 2),
        "savings_rate": round(savings_rate, 2),
        "current_month_expense": money(expense),
        "previous_month": {
            "month": month_key(p_start),
            "income": money(prev_income),
            "expense": money(prev_expense),
            "income_change_percent": _change_percent(income, prev_income),
            "expense_change_percent": _change_percent(expense, prev_expense),
        },
        "monthly_series": monthly,
        "by_category": by_category,
        "top_categories": by_category[:5],
        "wallets": wallets,
        "wallet_count": len(active_wallets),
        "wallet_totals_by_type": wallet_totals,
        "savings_goals": savings_goals,
        "food_budget": food_budget_state(db, user),
        "recent_transactions": [
            {
                "id": t.id,
                "name": t.name,
                "amount": money(t.amount),
                "type": t.type,
                "category_id": t.category_id,
                "category_name": cat_map[t.category_id].name if t.category_id in cat_map else "Khác",
                "wallet_id": t.wallet_id,
                "wallet_name": wallet_names.get(t.wallet_id or ""),
                "transaction_date": t.transaction_date,
                "source": t.source,
            }
            for t in recent
        ],
        "budgets": budgets,
        "budget_alerts": [b for b in budgets if b["warnings"]],
        "unread_alerts": int(unread_alerts or 0),
    }


def _change_percent(current: Decimal, previous: Decimal) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(float((current - previous) / previous * 100), 2)


def reports_overview(db: Session, user: User, start: date, end: date) -> dict[str, Any]:
    income = _sum_transactions(db, user.id, start, end, "income")
    expense = _sum_transactions(db, user.id, start, end, "expense")
    spent_by_cat = _sum_by_category(db, user.id, start, end, "expense")
    cat_rows = db.execute(
        select(Category).where((Category.user_id == user.id) | (Category.user_id.is_(None)))
    ).scalars().all()
    cat_map = {c.id: c for c in cat_rows}
    by_category = [
        {
            "category_id": cid,
            "name": cat_map[cid].name if cid in cat_map else "Khác",
            "color": cat_map[cid].color if cid in cat_map else "#94a3b8",
            "amount": money(total),
            "percent": round(float(total / expense * 100), 2) if expense > 0 else 0.0,
        }
        for cid, total in sorted(spent_by_cat.items(), key=lambda kv: kv[1], reverse=True)
    ]

    # Theo ngày (cho biểu đồ đường)
    rows = db.execute(
        select(
            Transaction.transaction_date,
            Transaction.type,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .where(
            Transaction.user_id == user.id,
            Transaction.status == "posted",
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
        .group_by(Transaction.transaction_date, Transaction.type)
        .order_by(Transaction.transaction_date.asc())
    ).all()
    daily_map: dict[date, dict[str, Decimal]] = {}
    for d, ttype, total in rows:
        daily_map.setdefault(d, {"income": Decimal("0"), "expense": Decimal("0")})[ttype] = D(total)
    daily = [
        {
            "date": d.isoformat(),
            "income": money(v["income"]),
            "expense": money(v["expense"]),
        }
        for d, v in sorted(daily_map.items())
    ]

    # Theo tháng trong khoảng (tối đa 12 tháng)
    monthly: list[dict[str, Any]] = []
    cursor = date(start.year, start.month, 1)
    guard = 0
    while cursor <= end and guard < 24:
        m_start, m_end = month_bounds(cursor)
        eff_start = max(m_start, start)
        eff_end = min(m_end, end)
        monthly.append(
            {
                "month": month_key(cursor),
                "income": money(_sum_transactions(db, user.id, eff_start, eff_end, "income")),
                "expense": money(_sum_transactions(db, user.id, eff_start, eff_end, "expense")),
            }
        )
        cursor = date(cursor.year + (cursor.month // 12), (cursor.month % 12) + 1, 1)
        guard += 1

    # Top giao dịch chi lớn nhất
    top_txns = db.execute(
        select(Transaction)
        .where(
            Transaction.user_id == user.id,
            Transaction.type == "expense",
            Transaction.status == "posted",
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
        .order_by(Transaction.amount.desc())
        .limit(10)
    ).scalars().all()

    return {
        "start_date": start,
        "end_date": end,
        "total_income": money(income),
        "total_expense": money(expense),
        "balance": money(income - expense),
        "savings_rate": round(float((income - expense) / income * 100), 2) if income > 0 else 0.0,
        "by_category": by_category,
        "daily": daily,
        "monthly": monthly,
        "top_expenses": [
            {
                "id": t.id,
                "name": t.name,
                "amount": money(t.amount),
                "transaction_date": t.transaction_date,
                "category_name": cat_map[t.category_id].name if t.category_id in cat_map else "Khác",
            }
            for t in top_txns
        ],
    }


# ----------------------------------------------------------------------------
# Cảnh báo: ưu tiên quy tắc & phép tính backend, không cần ML
# ----------------------------------------------------------------------------


def _upsert_alert(
    db: Session,
    user_id: str,
    *,
    type: str,
    severity: str,
    title: str,
    message: str,
    dedup_key: str,
    metadata: dict | None = None,
) -> Alert | None:
    existing = db.execute(
        select(Alert).where(Alert.user_id == user_id, Alert.dedup_key == dedup_key)
    ).scalars().first()
    if existing:
        return None
    alert = Alert(
        user_id=user_id,
        type=type,
        severity=severity,
        title=title,
        message=message,
        dedup_key=dedup_key,
        metadata_json=_json(metadata or {}),
    )
    db.add(alert)
    return alert


def _json(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, default=str)


def generate_alerts(db: Session, user: User, today: date | None = None) -> list[Alert]:
    """Sinh cảnh báo từ dữ liệu thực tế. Trả về các cảnh báo mới được tạo."""
    today = today or date.today()
    created: list[Alert] = []
    month_start, month_end = month_bounds(today)
    mk = month_key(today)

    # 1) Vượt ngân sách & ngưỡng 80/90/100
    for b in budget_progress(db, user, month_start):
        for threshold in b["warnings"]:
            severity = "danger" if threshold >= 100 else "warning"
            if threshold >= 100:
                title = f"Vượt ngân sách {b['category_name']}"
                message = (
                    f"Ngân sách {b['category_name']} tháng {mk} đã dùng {b['percent']:.0f}% "
                    f"({b['spent']:,.0f} / {b['amount']:,.0f} đ), vượt {abs(b['remaining']):,.0f} đ."
                )
            else:
                title = f"Đã dùng {threshold}% ngân sách {b['category_name']}"
                message = (
                    f"Ngân sách {b['category_name']} tháng {mk} đã dùng {b['percent']:.0f}%, "
                    f"còn lại {b['remaining']:,.0f} đ."
                )
            alert = _upsert_alert(
                db,
                user.id,
                type="budget_threshold",
                severity=severity,
                title=title,
                message=message,
                dedup_key=f"budget:{b['id']}:{threshold}:{mk}",
                metadata={"budget_id": b["id"], "threshold": threshold, "percent": b["percent"]},
            )
            if alert:
                created.append(alert)

    # 2) Chi tiêu ăn uống tăng bất thường so với tháng trước
    food_cat = db.execute(
        select(Category).where(
            Category.name.in_(["Ăn uống", "Thực phẩm"]),
            (Category.user_id == user.id) | (Category.user_id.is_(None)),
        )
    ).scalars().first()
    if food_cat:
        cur = _sum_by_category(db, user.id, month_start, month_end).get(food_cat.id, Decimal("0"))
        p_start, p_end = month_bounds(prev_month(month_start))
        prev = _sum_by_category(db, user.id, p_start, p_end).get(food_cat.id, Decimal("0"))
        if prev > 0 and cur > 0:
            increase = float((cur - prev) / prev * 100)
            if increase >= settings.CATEGORY_SPIKE_PERCENT:
                alert = _upsert_alert(
                    db,
                    user.id,
                    type="food_spending_spike",
                    severity="warning",
                    title="Chi tiêu ăn uống tăng bất thường",
                    message=(
                        f"Chi tiêu {food_cat.name} tháng {mk} tăng {increase:.0f}% so với tháng trước "
                        f"({money(prev):,.0f} → {money(cur):,.0f} đ)."
                    ),
                    dedup_key=f"food_spike:{mk}",
                    metadata={"current": money(cur), "previous": money(prev), "increase_percent": round(increase, 1)},
                )
                if alert:
                    created.append(alert)

    # 3) Giao dịch lớn bất thường (so với trung vị các khoản chi 60 ngày gần đây)
    recent_amounts = [
        float(D(v))
        for v in db.execute(
            select(Transaction.amount).where(
                Transaction.user_id == user.id,
                Transaction.type == "expense",
                Transaction.status == "posted",
                Transaction.transaction_date >= month_start - timedelta(days=60),
                Transaction.transaction_date <= month_end,
            )
        ).scalars().all()
    ]
    median_expense = 0.0
    if recent_amounts:
        recent_amounts.sort()
        mid = len(recent_amounts) // 2
        median_expense = (
            recent_amounts[mid]
            if len(recent_amounts) % 2 == 1
            else (recent_amounts[mid - 1] + recent_amounts[mid]) / 2
        )
    threshold = max(settings.LARGE_TRANSACTION_MIN, median_expense * settings.LARGE_TRANSACTION_FACTOR)
    big_txns = db.execute(
        select(Transaction)
        .where(
            Transaction.user_id == user.id,
            Transaction.type == "expense",
            Transaction.status == "posted",
            Transaction.transaction_date >= month_start,
            Transaction.amount >= Decimal(str(threshold)),
        )
        .order_by(Transaction.amount.desc())
        .limit(5)
    ).scalars().all()
    for t in big_txns:
        alert = _upsert_alert(
            db,
            user.id,
            type="large_transaction",
            severity="warning",
            title="Giao dịch chi tiêu lớn",
            message=(
                f"Giao dịch '{t.name}' ngày {t.transaction_date:%d/%m/%Y} có số tiền {money(t.amount):,.0f} đ, "
                f"cao hơn {settings.LARGE_TRANSACTION_FACTOR:.0f} lần mức chi trung vị gần đây."
            ),
            dedup_key=f"large_txn:{t.id}",
            metadata={"transaction_id": t.id, "amount": money(t.amount)},
        )
        if alert:
            created.append(alert)

    # 4) Tần suất mua sắm tăng (số giao dịch chi tiêu trong tháng vs tháng trước)
    def _txn_count(start: date, end: date) -> int:
        return int(
            db.execute(
                select(func.count(Transaction.id)).where(
                    Transaction.user_id == user.id,
                    Transaction.type == "expense",
                    Transaction.status == "posted",
                    Transaction.transaction_date >= start,
                    Transaction.transaction_date <= end,
                )
            ).scalar_one()
        )

    cur_count = _txn_count(month_start, today)
    p_start, p_end = month_bounds(prev_month(month_start))
    prev_count = _txn_count(p_start, p_end)
    if prev_count >= 3 and cur_count >= 3:
        inc = (cur_count - prev_count) / prev_count * 100
        if inc >= settings.SHOPPING_FREQUENCY_INCREASE:
            alert = _upsert_alert(
                db,
                user.id,
                type="shopping_frequency",
                severity="info",
                title="Tần suất mua sắm tăng",
                message=(
                    f"Số giao dịch chi tiêu tháng này ({cur_count}) tăng {inc:.0f}% so với tháng trước ({prev_count})."
                ),
                dedup_key=f"shopping_freq:{mk}",
                metadata={"current": cur_count, "previous": prev_count},
            )
            if alert:
                created.append(alert)

    # 5) Nguy cơ hết ngân sách trước cuối tháng (dựa trên tốc độ chi tiêu)
    days_in_month = (month_end - month_start).days + 1
    elapsed = max((today - month_start).days + 1, 1)
    total_budget = db.execute(
        select(func.coalesce(func.sum(Budget.amount), 0)).where(
            Budget.user_id == user.id, Budget.month == month_start
        )
    ).scalar_one()
    spent_total = _sum_transactions(db, user.id, month_start, today, "expense")
    tb, st = D(total_budget), spent_total
    if tb > 0 and st > 0 and today < month_end:
        projected = st / Decimal(elapsed) * Decimal(days_in_month)
        if projected > tb:
            alert = _upsert_alert(
                db,
                user.id,
                type="budget_runout_risk",
                severity="warning",
                title="Nguy cơ hết ngân sách trước cuối tháng",
                message=(
                    f"Với tốc độ chi tiêu hiện tại ({money(st):,.0f} đ trong {elapsed} ngày), "
                    f"dự kiến chi {money(projected):,.0f} đ cho cả tháng, vượt tổng ngân sách {money(tb):,.0f} đ."
                ),
                dedup_key=f"budget_runout:{mk}",
                metadata={"projected": money(projected), "budget": money(tb)},
            )
            if alert:
                created.append(alert)

    if created:
        db.commit()
    return created


def savings_goal_progress(goal: SavingsGoal, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    target = D(goal.target_amount)
    current = D(goal.current_amount)
    remaining = target - current
    percent = float((current / target * 100) if target > 0 else Decimal("0"))
    months_left: int | None = None
    monthly_required: float | None = None
    if goal.deadline:
        months_left = max((goal.deadline.year - today.year) * 12 + (goal.deadline.month - today.month), 0)
        if remaining > 0:
            months = max(months_left, 1)
            monthly_required = money(remaining / Decimal(months))
        else:
            monthly_required = 0.0
    return {
        "id": goal.id,
        "user_id": goal.user_id,
        "name": goal.name,
        "target_amount": money(target),
        "current_amount": money(current),
        "remaining": money(max(remaining, Decimal("0"))),
        "progress_percent": round(min(percent, 100.0), 2),
        "monthly_required": monthly_required,
        "months_left": months_left,
        "deadline": goal.deadline,
        "note": goal.note,
        "created_at": goal.created_at,
        "updated_at": goal.updated_at,
    }


def seed_default_categories(db: Session, user_id: str) -> list[Category]:
    """Tạo bộ danh mục mặc định cho người dùng mới."""
    defaults = [
        ("Ăn uống", "expense", "CoffeeOutlined", "#f97316"),
        ("Di chuyển", "expense", "CarOutlined", "#0ea5e9"),
        ("Học tập", "expense", "ReadOutlined", "#8b5cf6"),
        ("Mua sắm", "expense", "ShoppingOutlined", "#ec4899"),
        ("Giải trí", "expense", "PlayCircleOutlined", "#f43f5e"),
        ("Nhà ở", "expense", "HomeOutlined", "#14b8a6"),
        ("Hóa đơn", "expense", "FileTextOutlined", "#eab308"),
        ("Sức khỏe", "expense", "MedicineBoxOutlined", "#22c55e"),
        ("Thu nhập", "income", "WalletOutlined", "#10b981"),
        ("Khác", "expense", "EllipsisOutlined", "#64748b"),
    ]
    created: list[Category] = []
    for name, ctype, icon, color in defaults:
        cat = Category(user_id=user_id, name=name, type=ctype, icon=icon, color=color, is_default=True)
        db.add(cat)
        created.append(cat)
    db.flush()
    return created


def ensure_default_categories(db: Session, user: User) -> None:
    """Nếu người dùng chưa có danh mục nào (VD: dữ liệu cũ), tạo bộ mặc định."""
    count = db.execute(
        select(func.count(Category.id)).where(Category.user_id == user.id)
    ).scalar_one()
    if count == 0:
        seed_default_categories(db, user.id)
        db.commit()
