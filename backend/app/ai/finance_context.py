"""Xây dựng ngữ cảnh tài chính thực tế từ database để đưa cho AI.

Toàn bộ số liệu được tính bằng backend (Decimal) trước khi đưa vào prompt,
AI chỉ diễn giải — không tự tính.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import Budget, SavingsGoal, Transaction
from app.models.user import Category, User
from app.services.finance import (
    _sum_by_category,
    _sum_transactions,
    budget_progress,
    dashboard_summary,
    month_bounds,
    month_key,
    money,
    prev_month,
    savings_goal_progress,
)


def fmt(amount: Any) -> str:
    return f"{float(amount):,.0f} đ".replace(",", ".")


def build_finance_context(db: Session, user: User, today: date | None = None) -> str:
    today = today or date.today()
    mk = month_key(today)
    summary = dashboard_summary(db, user, mk)
    settings = user.settings
    lines: list[str] = []
    lines.append(f"Hôm nay: {today:%d/%m/%Y}. Tháng đang xem: {mk}.")

    # Ví (multi-wallet)
    from app.services.wallet import wallets_summary

    wallets = wallets_summary(db, user)
    active_wallets = [w for w in wallets if w["is_active"]]
    if active_wallets:
        lines.append("VÍ CỦA NGƯỜI DÙNG (số dư backend tính):")
        for w in active_wallets:
            lines.append(f"- {w['name']} ({w['wallet_type']}): {fmt(w['balance'])}.")
        lines.append(f"Tổng tài sản các ví đang hoạt động: {fmt(sum(w['balance'] for w in active_wallets))}.")
    else:
        lines.append("Người dùng chưa có ví nào.")

    # Ngân sách ăn uống tích hợp
    from app.services.finance import food_budget_state

    fb = food_budget_state(db, user, today)
    if fb["has_budget"]:
        lines.append(
            f"NGÂN SÁCH ĂN UỐNG (danh mục Ăn uống) tháng {mk}: hạn mức {fmt(fb['amount'])}, đã chi {fmt(fb['spent'])}, "
            f"còn {fmt(fb['remaining'])}, còn {fb['days_left']} ngày → trung bình {fmt(fb['remaining_per_day'])}/ngày."
        )
    else:
        lines.append(
            f"Chưa có ngân sách danh mục Ăn uống tháng {mk}; chi tiêu Ăn uống thực tế: {fmt(fb['spent'])}."
        )

    if settings:
        lines.append(f"Thu nhập hàng tháng người dùng thiết lập: {fmt(settings.monthly_income)}.")
        lines.append(
            f"Mục tiêu tiết kiệm: {fmt(settings.savings_target)} (tỷ lệ mục tiêu {float(settings.savings_rate):.0f}%)."
        )
        if settings.daily_food_budget:
            lines.append(f"Ngân sách ăn uống/ngày: {fmt(settings.daily_food_budget)}.")
        if settings.weekly_food_budget:
            lines.append(f"Ngân sách ăn uống/tuần: {fmt(settings.weekly_food_budget)}.")

    lines.append(
        f"THÁNG {mk}: tổng thu {fmt(summary['total_income'])}, tổng chi {fmt(summary['total_expense'])}, "
        f"số dư {fmt(summary['balance'])}, tỷ lệ tiết kiệm {summary['savings_rate']:.1f}%."
    )
    pm = summary["previous_month"]
    lines.append(
        f"THÁNG TRƯỚC ({pm['month']}): thu {fmt(pm['income'])}, chi {fmt(pm['expense'])}"
        + (
            f", chi thay đổi {pm['expense_change_percent']:+.1f}%"
            if pm["expense_change_percent"] is not None
            else ""
        )
        + "."
    )

    if summary["by_category"]:
        lines.append("Chi tiêu theo danh mục tháng này:")
        for c in summary["by_category"]:
            lines.append(f"- {c['name']}: {fmt(c['amount'])} ({c['percent']:.1f}% tổng chi).")
    else:
        lines.append("Tháng này chưa có khoản chi nào.")

    if summary["budgets"]:
        lines.append("Ngân sách tháng này (backend đã tính):")
        for b in summary["budgets"]:
            lines.append(
                f"- {b['category_name']}: ngân sách {fmt(b['amount'])}, đã dùng {fmt(b['spent'])} "
                f"({b['percent']:.0f}%), còn lại {fmt(b['remaining'])}"
                + (" — ĐÃ VƯỢT" if b["remaining"] < 0 else "")
                + "."
            )
    else:
        lines.append("Người dùng chưa thiết lập ngân sách tháng này.")

    goals = db.execute(select(SavingsGoal).where(SavingsGoal.user_id == user.id)).scalars().all()
    if goals:
        lines.append("Mục tiêu tiết kiệm:")
        for g in goals:
            p = savings_goal_progress(g, today)
            extra = (
                f", cần tiết kiệm {fmt(p['monthly_required'])}/tháng trong {p['months_left']} tháng"
                if p["monthly_required"] is not None
                else ""
            )
            lines.append(
                f"- {g.name}: mục tiêu {fmt(g.target_amount)}, hiện có {fmt(g.current_amount)} "
                f"({p['progress_percent']:.0f}%), còn thiếu {fmt(p['remaining'])}{extra}."
            )

    # Giao dịch gần đây
    recent = (
        db.execute(
            select(Transaction)
            .where(Transaction.user_id == user.id)
            .order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
            .limit(12)
        )
        .scalars()
        .all()
    )
    if recent:
        cats = {
            c.id: c.name
            for c in db.execute(
                select(Category).where((Category.user_id == user.id) | (Category.user_id.is_(None)))
            )
            .scalars()
            .all()
        }
        from app.models.finance import Wallet as _Wallet

        wallet_names = {
            w.id: w.name
            for w in db.execute(select(_Wallet).where(_Wallet.user_id == user.id)).scalars().all()
        }
        lines.append("Giao dịch gần đây (mới nhất trước):")
        for t in recent:
            sign = "+" if t.type == "income" else "-"
            lines.append(
                f"- {t.transaction_date:%d/%m}: {t.name} {sign}{fmt(t.amount)} "
                f"[{cats.get(t.category_id, 'Khác')}] ({t.type})"
                + (f" — ví {wallet_names.get(t.wallet_id or '')}" if t.wallet_id in wallet_names else "")
            )
    else:
        lines.append("Chưa có giao dịch nào.")

    # Thống kê tháng trước theo danh mục để so sánh
    p_start, p_end = month_bounds(prev_month(today.replace(day=1)))
    prev_by_cat = _sum_by_category(db, user.id, p_start, p_end, "expense")
    if prev_by_cat:
        cats = {
            c.id: c.name
            for c in db.execute(
                select(Category).where((Category.user_id == user.id) | (Category.user_id.is_(None)))
            )
            .scalars()
            .all()
        }
        lines.append("Chi tiêu theo danh mục tháng trước:")
        for cid, total in sorted(prev_by_cat.items(), key=lambda kv: kv[1], reverse=True):
            lines.append(f"- {cats.get(cid, 'Khác')}: {fmt(total)}.")

    return "\n".join(lines)


def build_minimal_context(db: Session, user: User, today: date | None = None) -> str:
    """Ngữ cảnh ngắn gọn cho các tác vụ khác (gợi ý tiết kiệm cho mục tiêu)."""
    today = today or date.today()
    start, end = month_bounds(today)
    income = _sum_transactions(db, user.id, start, end, "income")
    expense = _sum_transactions(db, user.id, start, end, "expense")
    budgets = budget_progress(db, user, start)
    lines = [
        f"Tháng {month_key(today)}: thu {fmt(income)}, chi {fmt(expense)}, số dư {fmt(income - expense)}.",
    ]
    for b in budgets:
        lines.append(f"- Ngân sách {b['category_name']}: còn {fmt(b['remaining'])}/{fmt(b['amount'])}.")
    return "\n".join(lines)
