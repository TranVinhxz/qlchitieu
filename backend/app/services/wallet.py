"""Nghiệp vụ ví cá nhân: số dư, chuyển ví, kiểm tra quyền sở hữu.

Số dư ví = initial_balance + tổng thu nhập + tổng chuyển vào − tổng chi tiêu − tổng chuyển ra.
Chuyển ví KHÔNG tính là thu nhập/chi tiêu và không làm thay đổi tổng tài sản.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import Transaction, Transfer, Wallet
from app.models.user import User
from app.services.finance import D, money

WALLET_TYPES = ("cash", "bank", "ewallet", "savings", "custom")


def wallet_or_404(db: Session, user: User, wallet_id: str, *, include_archived: bool = True) -> Wallet:
    wallet = db.get(Wallet, wallet_id)
    if wallet is None or wallet.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ví không tồn tại")
    if not include_archived and not wallet.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ví đã được ẩn/ngừng sử dụng")
    return wallet


def _txn_sums(db: Session, user_id: str, wallet_id: str, *, until: date | None = None) -> tuple[Decimal, Decimal]:
    """Trả về (tổng thu, tổng chi) của ví, chỉ tính giao dịch status=posted."""
    stmt = (
        select(Transaction.type, func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.user_id == user_id,
            Transaction.wallet_id == wallet_id,
            Transaction.status == "posted",
        )
        .group_by(Transaction.type)
    )
    if until is not None:
        stmt = stmt.where(Transaction.transaction_date <= until)
    rows = db.execute(stmt).all()
    sums = {t: D(v) for t, v in rows}
    return sums.get("income", Decimal("0")), sums.get("expense", Decimal("0"))


def _transfer_sums(db: Session, user_id: str, wallet_id: str, *, until: date | None = None) -> tuple[Decimal, Decimal]:
    """Trả về (tổng chuyển vào, tổng chuyển ra) của ví, chỉ tính giao dịch completed.

    Chuyển ví đã bị đánh dấu reversed (do hoàn tác) sẽ không được tính nữa; bản ghi đảo
    chiều (transfer mới) sẽ được tính bình thường.
    """
    base_filters = [Transfer.user_id == user_id, Transfer.status.in_(["completed", "reversed"])]
    if until is not None:
        base_filters.append(Transfer.transfer_date <= until)
    incoming = D(
        db.execute(
            select(func.coalesce(func.sum(Transfer.amount), 0)).where(
                *base_filters, Transfer.destination_wallet_id == wallet_id
            )
        ).scalar_one()
    )
    outgoing = D(
        db.execute(
            select(func.coalesce(func.sum(Transfer.amount), 0)).where(
                *base_filters, Transfer.source_wallet_id == wallet_id
            )
        ).scalar_one()
    )
    return incoming, outgoing


def wallet_balance(db: Session, wallet: Wallet, *, until: date | None = None) -> dict[str, Any]:
    income, expense = _txn_sums(db, wallet.user_id, wallet.id, until=until)
    incoming, outgoing = _transfer_sums(db, wallet.user_id, wallet.id, until=until)
    initial = D(wallet.initial_balance)
    balance = initial + income + incoming - expense - outgoing
    return {
        "initial_balance": money(initial),
        "income_total": money(income),
        "expense_total": money(expense),
        "transfer_in_total": money(incoming),
        "transfer_out_total": money(outgoing),
        "balance": money(balance),
    }


def wallet_to_dict(db: Session, wallet: Wallet) -> dict[str, Any]:
    info = wallet_balance(db, wallet)
    return {
        "id": wallet.id,
        "user_id": wallet.user_id,
        "name": wallet.name,
        "wallet_type": wallet.wallet_type,
        "initial_balance": money(wallet.initial_balance),
        "balance": info["balance"],
        "income_total": info["income_total"],
        "expense_total": info["expense_total"],
        "transfer_in_total": info["transfer_in_total"],
        "transfer_out_total": info["transfer_out_total"],
        "is_active": wallet.is_active,
        "created_at": wallet.created_at,
        "updated_at": wallet.updated_at,
    }


def wallets_summary(db: Session, user: User) -> list[dict[str, Any]]:
    wallets = (
        db.execute(
            select(Wallet).where(Wallet.user_id == user.id).order_by(Wallet.is_active.desc(), Wallet.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [wallet_to_dict(db, w) for w in wallets]


def total_assets(db: Session, user: User) -> Decimal:
    """Tổng số dư tất cả ví đang hoạt động (chuyển ví không làm thay đổi tổng này)."""
    wallets = (
        db.execute(select(Wallet).where(Wallet.user_id == user.id, Wallet.is_active.is_(True)))
        .scalars()
        .all()
    )
    return sum((D(wallet_balance(db, w)["balance"]) for w in wallets), Decimal("0"))


def default_wallet(db: Session, user: User) -> Wallet | None:
    return (
        db.execute(
            select(Wallet)
            .where(Wallet.user_id == user.id, Wallet.is_active.is_(True))
            .order_by(Wallet.created_at.asc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def seed_default_wallets(db: Session, user_id: str) -> list[Wallet]:
    """Tạo bộ ví mặc định khi người dùng mới đăng ký."""
    defaults = [
        ("Tiền mặt", "cash"),
        ("Tài khoản ngân hàng", "bank"),
        ("Ví điện tử", "ewallet"),
        ("Ví tiết kiệm", "savings"),
    ]
    created: list[Wallet] = []
    for name, wtype in defaults:
        w = Wallet(user_id=user_id, name=name, wallet_type=wtype, initial_balance=Decimal("0"))
        db.add(w)
        created.append(w)
    db.flush()
    return created


def ensure_default_wallet(db: Session, user: User) -> Wallet | None:
    """Nếu user chưa có ví nào (VD: dữ liệu cũ) → tạo ví Tiền mặt mặc định."""
    count = db.execute(select(func.count(Wallet.id)).where(Wallet.user_id == user.id)).scalar_one()
    if count == 0:
        w = Wallet(user_id=user.id, name="Tiền mặt", wallet_type="cash", initial_balance=Decimal("0"))
        db.add(w)
        db.commit()
        db.refresh(w)
        return w
    return None


def transfer_to_dict(db: Session, transfer: Transfer) -> dict[str, Any]:
    src = db.get(Wallet, transfer.source_wallet_id)
    dst = db.get(Wallet, transfer.destination_wallet_id)
    return {
        "id": transfer.id,
        "user_id": transfer.user_id,
        "source_wallet_id": transfer.source_wallet_id,
        "source_wallet_name": src.name if src else None,
        "destination_wallet_id": transfer.destination_wallet_id,
        "destination_wallet_name": dst.name if dst else None,
        "amount": money(transfer.amount),
        "transfer_date": transfer.transfer_date,
        "note": transfer.note,
        "status": transfer.status,
        "created_at": transfer.created_at,
        "updated_at": transfer.updated_at,
    }
