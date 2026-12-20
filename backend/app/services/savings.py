"""Nghiệp vụ Quỹ tiết kiệm: đóng góp/rút tiền gắn với ví.

Quỹ tiết kiệm theo dõi mục tiêu tích lũy. Khi người dùng góp tiền vào quỹ:
- nếu chọn ví nguồn → ghi một bản ghi chuyển ví (ví nguồn → ví tiết kiệm) nếu quỹ gắn ví,
  hoặc chỉ tăng current_amount (khoản trích tiết kiệm, không phải chi tiêu).
- Không ghi nhận góp/rút quỹ là thu nhập hay chi tiêu.
"""
from __future__ import annotations

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.finance import SavingsGoal, Transfer, Wallet
from app.models.user import User
from app.services.finance import D, money, savings_goal_progress
from app.services.wallet import wallet_balance, wallet_or_404


def contribute_to_goal(
    db: Session, user: User, goal: SavingsGoal, amount: Decimal, *, wallet_id: str | None = None, note: str = ""
) -> SavingsGoal:
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Số tiền góp phải lớn hơn 0")
    if wallet_id:
        wallet = wallet_or_404(db, user, wallet_id, include_archived=False)
        balance = wallet_balance(db, wallet)["balance"]
        if amount > balance:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ví '{wallet.name}' không đủ số dư ({balance:,.0f} đ)".replace(",", "."),
            )
        # Góp quỹ gắn ví: chuyển từ ví nguồn sang ví tiết kiệm của quỹ nếu có ví đích
        savings_wallet = (
            db.query(Wallet)
            .filter(Wallet.user_id == user.id, Wallet.wallet_type == "savings", Wallet.is_active.is_(True))
            .order_by(Wallet.created_at.asc())
            .first()
        )
        if savings_wallet and savings_wallet.id != wallet.id:
            transfer = Transfer(
                user_id=user.id,
                source_wallet_id=wallet.id,
                destination_wallet_id=savings_wallet.id,
                amount=amount,
                transfer_date=__import__("datetime").date.today(),
                note=note or f"Góp quỹ tiết kiệm: {goal.name}",
                status="completed",
            )
            db.add(transfer)
        elif savings_wallet and savings_wallet.id == wallet.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Không thể góp quỹ từ chính ví tiết kiệm — hãy chọn ví khác hoặc không chọn ví.",
            )
    goal.current_amount = D(goal.current_amount) + amount
    db.commit()
    db.refresh(goal)
    return goal


def withdraw_from_goal(
    db: Session, user: User, goal: SavingsGoal, amount: Decimal, *, wallet_id: str | None = None, note: str = ""
) -> SavingsGoal:
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Số tiền rút phải lớn hơn 0")
    current = D(goal.current_amount)
    if amount > current:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Quỹ chỉ có {money(current):,.0f} đ, không thể rút {money(amount):,.0f} đ".replace(",", "."),
        )
    if wallet_id:
        wallet = wallet_or_404(db, user, wallet_id, include_archived=False)
        savings_wallet = (
            db.query(Wallet)
            .filter(Wallet.user_id == user.id, Wallet.wallet_type == "savings", Wallet.is_active.is_(True))
            .order_by(Wallet.created_at.asc())
            .first()
        )
        if savings_wallet and savings_wallet.id != wallet.id:
            transfer = Transfer(
                user_id=user.id,
                source_wallet_id=savings_wallet.id,
                destination_wallet_id=wallet.id,
                amount=amount,
                transfer_date=__import__("datetime").date.today(),
                note=note or f"Rút quỹ tiết kiệm: {goal.name}",
                status="completed",
            )
            db.add(transfer)
    goal.current_amount = current - amount
    db.commit()
    db.refresh(goal)
    return goal


def goal_to_dict(goal: SavingsGoal) -> dict:
    return savings_goal_progress(goal)
