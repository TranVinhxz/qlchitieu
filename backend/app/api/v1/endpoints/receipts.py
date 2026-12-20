from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.finance import Transaction
from app.models.meal import ShoppingList, ShoppingListItem
from app.models.receipt import Receipt
from app.models.user import User
from app.schemas.common import Message
from app.schemas.more import (
    ReceiptConfirmIn,
    ReceiptOut,
    ReceiptScanOut,
    ReceiptUpdateIn,
    ShoppingItemCreate,
    ShoppingItemUpdate,
    ShoppingListOut,
)
from app.services import receipt as receipt_service

router = APIRouter(tags=["Hóa đơn OCR & Danh sách đi chợ"])


def _receipt_or_404(db: Session, user: User, receipt_id: str) -> Receipt:
    receipt = db.execute(
        select(Receipt).options(selectinload(Receipt.items)).where(Receipt.id == receipt_id)
    ).scalars().first()
    if receipt is None or receipt.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hóa đơn không tồn tại")
    return receipt


@router.post("/receipts/scan", response_model=ReceiptScanOut, summary="Tải ảnh hóa đơn → OCR → trích xuất (chưa lưu giao dịch)")
async def scan_receipt(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    return await receipt_service.scan_receipt(db, user, file.filename or "receipt.png", file.content_type, content)


@router.get("/receipts", response_model=list[ReceiptOut], summary="Danh sách hóa đơn đã tải lên")
def list_receipts(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(pending|confirmed|discarded)$"),
    limit: int = Query(default=30, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Receipt).options(selectinload(Receipt.items)).where(Receipt.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Receipt.status == status_filter)
    receipts = db.execute(stmt.order_by(Receipt.created_at.desc()).limit(limit)).scalars().unique().all()
    return [receipt_service.receipt_to_dict(r) for r in receipts]


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut, summary="Chi tiết hóa đơn")
def get_receipt(receipt_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return receipt_service.receipt_to_dict(_receipt_or_404(db, user, receipt_id))


@router.put("/receipts/{receipt_id}", response_model=ReceiptOut, summary="Người dùng chỉnh sửa dữ liệu hóa đơn trước khi xác nhận")
def update_receipt(
    receipt_id: str, payload: ReceiptUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    receipt = _receipt_or_404(db, user, receipt_id)
    receipt = receipt_service.update_receipt(db, receipt, payload)
    return receipt_service.receipt_to_dict(_receipt_or_404(db, user, receipt.id))


@router.post("/receipts/{receipt_id}/confirm", response_model=ReceiptOut, summary="Xác nhận hóa đơn → tạo giao dịch")
def confirm_receipt(
    receipt_id: str, payload: ReceiptConfirmIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    receipt = _receipt_or_404(db, user, receipt_id)
    receipt, _txn = receipt_service.confirm_receipt(db, receipt, payload)
    return receipt_service.receipt_to_dict(_receipt_or_404(db, user, receipt.id))


@router.post("/receipts/{receipt_id}/discard", response_model=ReceiptOut, summary="Hủy hóa đơn nháp")
def discard_receipt(receipt_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    receipt = _receipt_or_404(db, user, receipt_id)
    receipt = receipt_service.discard_receipt(db, receipt)
    return receipt_service.receipt_to_dict(receipt)


# ---------------------------- Danh sách đi chợ ----------------------------


def _shopping_or_404(db: Session, user: User, list_id: str) -> ShoppingList:
    shopping = db.execute(
        select(ShoppingList).options(selectinload(ShoppingList.items)).where(ShoppingList.id == list_id)
    ).scalars().first()
    if shopping is None or shopping.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh sách đi chợ không tồn tại")
    return shopping


@router.get("/shopping-lists", response_model=list[ShoppingListOut], summary="Danh sách đi chợ")
def list_shopping(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.execute(
            select(ShoppingList)
            .options(selectinload(ShoppingList.items))
            .where(ShoppingList.user_id == user.id)
            .order_by(ShoppingList.created_at.desc())
            .limit(30)
        )
        .scalars()
        .unique()
        .all()
    )
    return rows


@router.post("/shopping-lists", response_model=ShoppingListOut, status_code=status.HTTP_201_CREATED, summary="Tạo danh sách đi chợ thủ công")
def create_shopping(payload: dict | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    title = (payload or {}).get("title") or "Danh sách đi chợ"
    shopping = ShoppingList(user_id=user.id, title=title)
    db.add(shopping)
    db.commit()
    db.refresh(shopping)
    return shopping


@router.get("/shopping-lists/{list_id}", response_model=ShoppingListOut, summary="Chi tiết danh sách đi chợ")
def get_shopping(list_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _shopping_or_404(db, user, list_id)


@router.post("/shopping-lists/{list_id}/items", summary="Thêm nguyên liệu vào danh sách")
def add_shopping_item(
    list_id: str, payload: ShoppingItemCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    shopping = _shopping_or_404(db, user, list_id)
    price = payload.estimated_price
    is_estimated = True
    source = None
    if payload.product_id:
        from app.services.food import latest_price

        product = db.get(__import__("app.models.food", fromlist=["FoodProduct"]).FoodProduct, payload.product_id)
        if product is not None:
            p = latest_price(db, product.id)
            if p is not None:
                price = float(Decimal(str(p.price)) * Decimal(str(payload.quantity)))
                is_estimated = bool(p.is_estimated)
                source = p.source
    item = ShoppingListItem(
        product_id=payload.product_id,
        name=payload.name,
        quantity=payload.quantity,
        unit=payload.unit,
        estimated_price=price,
        price_is_estimated=is_estimated,
        note=payload.note,
    )
    shopping.items.append(item)
    db.flush()
    _recalc_total(db, shopping)
    db.commit()
    return ShoppingListOut.model_validate(_shopping_or_404(db, user, shopping.id))


def _recalc_total(db: Session, shopping: ShoppingList) -> None:
    items = db.execute(
        select(ShoppingListItem).where(ShoppingListItem.shopping_list_id == shopping.id)
    ).scalars().all()
    shopping.estimated_total = float(sum((Decimal(str(i.estimated_price)) for i in items), Decimal("0")))


@router.put("/shopping-lists/{list_id}/items/{item_id}", response_model=ShoppingListOut, summary="Cập nhật nguyên liệu (số lượng, giá, đã mua)")
def update_shopping_item(
    list_id: str,
    item_id: str,
    payload: ShoppingItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    shopping = _shopping_or_404(db, user, list_id)
    item = next((i for i in shopping.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nguyên liệu không tồn tại")
    data = payload.model_dump(exclude_unset=True)
    if "quantity" in data and data["quantity"] is not None:
        item.quantity = data["quantity"]
    if "estimated_price" in data and data["estimated_price"] is not None:
        item.estimated_price = data["estimated_price"]
        item.price_is_estimated = False
    if "is_checked" in data and data["is_checked"] is not None:
        item.is_checked = data["is_checked"]
    if "note" in data and data["note"] is not None:
        item.note = data["note"]
    _recalc_total(db, shopping)
    db.commit()
    return ShoppingListOut.model_validate(_shopping_or_404(db, user, list_id))


@router.delete("/shopping-lists/{list_id}/items/{item_id}", response_model=ShoppingListOut, summary="Xóa nguyên liệu khỏi danh sách")
def delete_shopping_item(
    list_id: str, item_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    shopping = _shopping_or_404(db, user, list_id)
    item = next((i for i in shopping.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nguyên liệu không tồn tại")
    db.delete(item)
    db.flush()
    _recalc_total(db, shopping)
    db.commit()
    return ShoppingListOut.model_validate(_shopping_or_404(db, user, list_id))


@router.delete("/shopping-lists/{list_id}", response_model=Message, summary="Xóa danh sách đi chợ")
def delete_shopping(list_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    shopping = _shopping_or_404(db, user, list_id)
    db.delete(shopping)
    db.commit()
    return Message(message="Đã xóa danh sách đi chợ")
