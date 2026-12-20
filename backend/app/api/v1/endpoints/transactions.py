from __future__ import annotations

import math
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.finance import Transaction, Wallet
from app.models.user import Category, User
from app.schemas.common import Message
from app.schemas.finance import TransactionCreate, TransactionListOut, TransactionOut, TransactionUpdate
from app.services.finance import D, generate_alerts, money
from app.services.wallet import default_wallet, ensure_default_wallet, wallet_or_404

router = APIRouter(prefix="/transactions", tags=["Giao dịch"])


def _get_owned(db: Session, user: User, txn_id: str) -> Transaction:
    txn = db.get(Transaction, txn_id)
    if txn is None or txn.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Giao dịch không tồn tại")
    return txn


def _validate_category(db: Session, user: User, category_id: str, txn_type: str) -> Category:
    cat = db.get(Category, category_id)
    if cat is None or (cat.user_id is not None and cat.user_id != user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh mục không tồn tại")
    if cat.type != txn_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Danh mục '{cat.name}' là loại {cat.type}, không khớp loại giao dịch {txn_type}",
        )
    return cat


def _to_out(txn: Transaction, cat_name: str | None = None, wallet_name: str | None = None) -> TransactionOut:
    return TransactionOut(
        id=txn.id,
        user_id=txn.user_id,
        name=txn.name,
        amount=float(txn.amount),
        type=txn.type,
        category_id=txn.category_id,
        category_name=cat_name if cat_name is not None else (txn.category.name if txn.category else None),
        wallet_id=txn.wallet_id,
        wallet_name=wallet_name if wallet_name is not None else (txn.wallet.name if txn.wallet else None),
        transaction_date=txn.transaction_date,
        note=txn.note,
        source=txn.source,
        status=txn.status,
        receipt_id=txn.receipt_id,
        created_at=txn.created_at,
        updated_at=txn.updated_at,
    )


@router.get("", response_model=TransactionListOut, summary="Danh sách giao dịch (tìm kiếm + lọc + phân trang)")
def list_transactions(
    search: str | None = Query(default=None, max_length=200, description="Tìm theo tên hoặc ghi chú"),
    type: str | None = Query(default=None, pattern="^(income|expense)$"),
    category_id: str | None = None,
    wallet_id: str | None = Query(default=None, description="Lọc theo ví"),
    start_date: date | None = None,
    end_date: date | None = None,
    min_amount: float | None = Query(default=None, ge=0),
    max_amount: float | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sort: str = Query(default="date_desc", pattern="^(date_desc|date_asc|amount_desc|amount_asc)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Transaction.user_id == user.id]
    if search:
        like = f"%{search.strip()}%"
        filters.append(Transaction.name.ilike(like) | Transaction.note.ilike(like))
    if type:
        filters.append(Transaction.type == type)
    if category_id:
        filters.append(Transaction.category_id == category_id)
    if wallet_id:
        filters.append(Transaction.wallet_id == wallet_id)
    if start_date:
        filters.append(Transaction.transaction_date >= start_date)
    if end_date:
        filters.append(Transaction.transaction_date <= end_date)
    if min_amount is not None:
        filters.append(Transaction.amount >= Decimal(str(min_amount)))
    if max_amount is not None:
        filters.append(Transaction.amount <= Decimal(str(max_amount)))
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="start_date phải trước end_date")

    total = int(db.execute(select(func.count(Transaction.id)).where(*filters)).scalar_one())
    sum_rows = db.execute(
        select(Transaction.type, func.coalesce(func.sum(Transaction.amount), 0))
        .where(*filters)
        .group_by(Transaction.type)
    ).all()
    sums = {t: D(v) for t, v in sum_rows}

    order = {
        "date_desc": (Transaction.transaction_date.desc(), Transaction.created_at.desc()),
        "date_asc": (Transaction.transaction_date.asc(), Transaction.created_at.asc()),
        "amount_desc": (Transaction.amount.desc(),),
        "amount_asc": (Transaction.amount.asc(),),
    }[sort]
    rows = (
        db.execute(
            select(Transaction)
            .where(*filters)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    cats = {
        c.id: c.name
        for c in db.execute(select(Category).where((Category.user_id == user.id) | (Category.user_id.is_(None)))).scalars().all()
    }
    wallets = {
        w.id: w.name for w in db.execute(select(Wallet).where(Wallet.user_id == user.id)).scalars().all()
    }
    return TransactionListOut(
        items=[_to_out(t, cats.get(t.category_id), wallets.get(t.wallet_id or "")) for t in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total else 0,
        total_income=money(sums.get("income", Decimal("0"))),
        total_expense=money(sums.get("expense", Decimal("0"))),
    )


def resolve_wallet(db: Session, user: User, wallet_id: str | None) -> Wallet | None:
    """Nếu có wallet_id → kiểm tra thuộc user và đang hoạt động; nếu không → dùng ví mặc định."""
    if wallet_id:
        return wallet_or_404(db, user, wallet_id, include_archived=False)
    ensure_default_wallet(db, user)
    return default_wallet(db, user)


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED, summary="Thêm giao dịch")
def create_transaction(payload: TransactionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cat = _validate_category(db, user, payload.category_id, payload.type)
    wallet = resolve_wallet(db, user, payload.wallet_id)
    txn = Transaction(
        user_id=user.id,
        wallet_id=wallet.id if wallet else None,
        category_id=cat.id,
        name=payload.name,
        amount=Decimal(str(payload.amount)),
        type=payload.type,
        transaction_date=payload.transaction_date,
        note=payload.note,
        source=payload.source,
    )
    db.add(txn)
    db.commit()
    db.refresh(txn)
    generate_alerts(db, user)
    return _to_out(txn, cat.name, wallet.name if wallet else None)


@router.get("/{txn_id}", response_model=TransactionOut, summary="Chi tiết giao dịch")
def get_transaction(txn_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _to_out(_get_owned(db, user, txn_id))


@router.put("/{txn_id}", response_model=TransactionOut, summary="Sửa giao dịch")
def update_transaction(
    txn_id: str, payload: TransactionUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    txn = _get_owned(db, user, txn_id)
    data = payload.model_dump(exclude_unset=True)
    new_type = data.get("type") or txn.type
    new_cat = data.get("category_id") or txn.category_id
    cat = _validate_category(db, user, new_cat, new_type)
    wallet = txn.wallet
    if "wallet_id" in data and data["wallet_id"]:
        wallet = wallet_or_404(db, user, data["wallet_id"], include_archived=False)
    if "name" in data and data["name"]:
        txn.name = data["name"].strip()
    if "amount" in data and data["amount"] is not None:
        txn.amount = Decimal(str(data["amount"]))
    if "type" in data and data["type"]:
        txn.type = data["type"]
    txn.category_id = cat.id
    txn.wallet_id = wallet.id if wallet else None
    if "transaction_date" in data and data["transaction_date"]:
        txn.transaction_date = data["transaction_date"]
    if "note" in data and data["note"] is not None:
        txn.note = data["note"]
    db.commit()
    db.refresh(txn)
    generate_alerts(db, user)
    return _to_out(txn, cat.name, wallet.name if wallet else None)


@router.delete("/{txn_id}", response_model=Message, summary="Xóa giao dịch")
def delete_transaction(txn_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    txn = _get_owned(db, user, txn_id)
    if txn.source == "ocr" and txn.receipt_id:
        from app.models.receipt import Receipt

        receipt = db.get(Receipt, txn.receipt_id)
        if receipt is not None:
            # Gỡ liên kết để không vi phạm khóa ngoại; giữ hóa đơn cho lịch sử
            receipt.status = "pending"
    db.delete(txn)
    db.commit()
    return Message(message="Đã xóa giao dịch")
