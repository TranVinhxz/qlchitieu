from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.finance import Transfer, Wallet
from app.models.user import User
from app.schemas.common import Message
from app.schemas.wallet import TransferCreate, TransferOut, WalletCreate, WalletOut, WalletUpdate
from app.services.wallet import (
    default_wallet,
    ensure_default_wallet,
    total_assets,
    transfer_to_dict,
    wallet_balance,
    wallet_or_404,
    wallet_to_dict,
    wallets_summary,
)

router = APIRouter(prefix="/wallets", tags=["Ví"])


def _wallet_name_taken(db: Session, user: User, name: str, exclude_id: str | None = None) -> bool:
    stmt = select(Wallet.id).where(Wallet.user_id == user.id, Wallet.name == name)
    if exclude_id:
        stmt = stmt.where(Wallet.id != exclude_id)
    return db.execute(stmt.limit(1)).scalars().first() is not None


@router.get("", response_model=list[WalletOut], summary="Danh sách ví của tôi (kèm số dư)")
def list_wallets(
    include_archived: bool = Query(default=True, description="Bao gồm cả ví đã ẩn"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_default_wallet(db, user)
    wallets = wallets_summary(db, user)
    if not include_archived:
        wallets = [w for w in wallets if w["is_active"]]
    return wallets


@router.post("", response_model=WalletOut, status_code=status.HTTP_201_CREATED, summary="Tạo ví mới")
def create_wallet(payload: WalletCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if _wallet_name_taken(db, user, payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Bạn đã có ví cùng tên")
    wallet = Wallet(
        user_id=user.id,
        name=payload.name,
        wallet_type=payload.wallet_type,
        initial_balance=payload.initial_balance,
        is_active=True,
    )
    db.add(wallet)
    db.commit()
    db.refresh(wallet)
    return wallet_to_dict(db, wallet)


@router.get("/summary", summary="Tổng tài sản và số dư theo loại ví")
def wallets_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_default_wallet(db, user)
    wallets = wallets_summary(db, user)
    active = [w for w in wallets if w["is_active"]]
    by_type: dict[str, float] = {}
    for w in active:
        by_type[w["wallet_type"]] = round(by_type.get(w["wallet_type"], 0.0) + w["balance"], 2)
    return {
        "total_assets": round(sum(w["balance"] for w in active), 2),
        "wallet_count": len(active),
        "by_type": by_type,
        "wallets": wallets,
    }


@router.get("/{wallet_id}", response_model=WalletOut, summary="Chi tiết ví")
def get_wallet(wallet_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return wallet_to_dict(db, wallet_or_404(db, user, wallet_id))


@router.patch("/{wallet_id}", response_model=WalletOut, summary="Sửa / ẩn (archive) ví")
def patch_wallet(
    wallet_id: str, payload: WalletUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    wallet = wallet_or_404(db, user, wallet_id)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if _wallet_name_taken(db, user, name, exclude_id=wallet.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Bạn đã có ví cùng tên")
        wallet.name = name
    if "wallet_type" in data and data["wallet_type"] is not None:
        wallet.wallet_type = data["wallet_type"]
    if "initial_balance" in data and data["initial_balance"] is not None:
        wallet.initial_balance = data["initial_balance"]
    if "is_active" in data and data["is_active"] is not None:
        if not data["is_active"]:
            # Không cho ẩn ví cuối cùng đang hoạt động
            active_count = (
                db.execute(
                    select(Wallet.id).where(Wallet.user_id == user.id, Wallet.is_active.is_(True))
                )
                .scalars()
                .all()
            )
            if wallet.is_active and len(active_count) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Không thể ẩn ví cuối cùng — cần ít nhất một ví đang hoạt động",
                )
        wallet.is_active = data["is_active"]
    db.commit()
    db.refresh(wallet)
    return wallet_to_dict(db, wallet)


@router.delete("/{wallet_id}", response_model=Message, summary="Xóa ví (chỉ khi chưa có giao dịch/chuyển tiền)")
def delete_wallet(wallet_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = wallet_or_404(db, user, wallet_id)
    from app.models.finance import Transaction

    used_txn = (
        db.execute(select(Transaction.id).where(Transaction.wallet_id == wallet.id).limit(1)).scalars().first()
    )
    used_transfer = (
        db.execute(
            select(Transfer.id)
            .where((Transfer.source_wallet_id == wallet.id) | (Transfer.destination_wallet_id == wallet.id))
            .limit(1)
        )
        .scalars()
        .first()
    )
    if used_txn or used_transfer:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ví đã có giao dịch/chuyển tiền. Hãy dùng tính năng ẩn ví thay vì xóa để giữ lịch sử.",
        )
    db.delete(wallet)
    db.commit()
    return Message(message="Đã xóa ví")


# ---------------------------------------------------------------------------
# Chuyển tiền giữa các ví (transfer)
# ---------------------------------------------------------------------------

transfer_router = APIRouter(prefix="/transfers", tags=["Chuyển ví"])


@transfer_router.get("", response_model=list[TransferOut], summary="Lịch sử chuyển tiền giữa các ví")
def list_transfers(
    wallet_id: str | None = Query(default=None, description="Lọc theo ví (nguồn hoặc đích)"),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Transfer).where(Transfer.user_id == user.id)
    if wallet_id:
        stmt = stmt.where(
            (Transfer.source_wallet_id == wallet_id) | (Transfer.destination_wallet_id == wallet_id)
        )
    rows = (
        db.execute(stmt.order_by(Transfer.transfer_date.desc(), Transfer.created_at.desc()).limit(limit))
        .scalars()
        .all()
    )
    return [transfer_to_dict(db, t) for t in rows]


@transfer_router.post("", response_model=TransferOut, status_code=status.HTTP_201_CREATED, summary="Chuyển tiền giữa hai ví cá nhân")
def create_transfer(payload: TransferCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.source_wallet_id == payload.destination_wallet_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Ví nguồn và ví nhận phải khác nhau"
        )
    source = wallet_or_404(db, user, payload.source_wallet_id, include_archived=False)
    destination = wallet_or_404(db, user, payload.destination_wallet_id, include_archived=False)
    # Không cho chuyển vượt số dư hiện tại của ví nguồn (backend kiểm tra bằng Decimal)
    balance = wallet_balance(db, source)["balance"]
    if payload.amount > balance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ví '{source.name}' không đủ số dư ({balance:,.0f} đ) để chuyển {payload.amount:,.0f} đ".replace(",", "."),
        )
    transfer = Transfer(
        user_id=user.id,
        source_wallet_id=source.id,
        destination_wallet_id=destination.id,
        amount=payload.amount,
        transfer_date=payload.transfer_date,
        note=payload.note,
        status="completed",
    )
    db.add(transfer)
    db.commit()
    db.refresh(transfer)
    return transfer_to_dict(db, transfer)


@transfer_router.post("/{transfer_id}/reverse", response_model=TransferOut, summary="Hoàn tác chuyển ví")
def reverse_transfer(transfer_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    transfer = db.get(Transfer, transfer_id)
    if transfer is None or transfer.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Giao dịch chuyển ví không tồn tại")
    if transfer.status != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Giao dịch chuyển ví đã được hoàn tác")
    # Tạo bản ghi đảo chiều để giữ vết kiểm toán
    reversal = Transfer(
        user_id=user.id,
        source_wallet_id=transfer.destination_wallet_id,
        destination_wallet_id=transfer.source_wallet_id,
        amount=transfer.amount,
        transfer_date=transfer.transfer_date,
        note=f"Hoàn tác chuyển ví: {transfer.note}" if transfer.note else "Hoàn tác chuyển ví",
        status="completed",
    )
    transfer.status = "reversed"
    db.add(reversal)
    db.commit()
    db.refresh(transfer)
    return transfer_to_dict(db, transfer)
