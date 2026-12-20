"""Nghiệp vụ hóa đơn: xử lý ảnh → OCR → trích xuất → lưu nháp → người dùng xác nhận.

Không tự động tạo giao dịch trước khi người dùng xác nhận.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.finance import Transaction
from app.models.receipt import Receipt, ReceiptItem
from app.models.user import Category, User
from app.ocr.engine import OcrUnavailable, run_ocr
from app.ocr.extractor import extract_receipt, validate_totals
from app.ocr.preprocess import image_to_png_bytes, preprocess_receipt

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/bmp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAX_UPLOAD_BYTES = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


def _loads(raw: str | None) -> list:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def receipt_to_dict(receipt: Receipt) -> dict:
    return {
        "id": receipt.id,
        "user_id": receipt.user_id,
        "store_name": receipt.store_name,
        "purchase_date": receipt.purchase_date,
        "total_amount": float(receipt.total_amount) if receipt.total_amount is not None else None,
        "image_path": receipt.image_path,
        "raw_text": receipt.raw_text,
        "ocr_engine": receipt.ocr_engine,
        "status": receipt.status,
        "warnings": _loads(receipt.warnings),
        "items": [
            {
                "id": i.id,
                "name": i.name,
                "quantity": float(i.quantity),
                "unit": i.unit,
                "unit_price": float(i.unit_price),
                "total_price": float(i.total_price),
            }
            for i in receipt.items
        ],
        "created_at": receipt.created_at,
        "updated_at": receipt.updated_at,
    }


def validate_upload(content_type: str | None, filename: str, content: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if content_type and content_type.lower() not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Định dạng ảnh không hỗ trợ. Chỉ nhận JPG, PNG, WEBP, BMP.",
        )
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Phần mở rộng file không hợp lệ. Chỉ nhận .jpg, .jpeg, .png, .webp, .bmp.",
        )
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File rỗng")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Ảnh vượt quá giới hạn {settings.MAX_UPLOAD_SIZE_MB}MB",
        )
    return ext or ".png"


def find_duplicate(db: Session, user_id: str, file_hash: str) -> Receipt | None:
    if not file_hash:
        return None
    return (
        db.execute(
            select(Receipt)
            .options(selectinload(Receipt.items))
            .where(
                Receipt.user_id == user_id,
                Receipt.file_hash == file_hash,
                Receipt.status.in_(["pending", "confirmed"]),
            )
            .order_by(Receipt.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


async def scan_receipt(db: Session, user: User, filename: str, content_type: str | None, content: bytes) -> dict:
    """Xử lý ảnh hóa đơn: validate → OpenCV → OCR → Qwen → lưu Receipt nháp."""
    ext = validate_upload(content_type, filename, content)
    file_hash = hashlib.sha256(content).hexdigest()
    duplicate = find_duplicate(db, user.id, file_hash)

    # Tiền xử lý ảnh
    try:
        pre = preprocess_receipt(content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    warnings = list(pre.warnings)

    # OCR
    try:
        ocr = run_ocr(pre.image)
    except OcrUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"OCR chưa sẵn sàng: {exc}. Hướng dẫn cài đặt có trong README (mục PaddleOCR).",
        ) from exc

    if ocr.confidence and ocr.confidence < 0.6:
        warnings.append(
            f"Độ tin cậy OCR khá thấp ({ocr.confidence:.0%}) — hãy kiểm tra kỹ từng dòng trước khi xác nhận."
        )

    # AI chuẩn hóa JSON + kiểm tra tổng tiền
    extracted, ai_used, ai_warnings = await extract_receipt(ocr.raw_text)
    warnings.extend(ai_warnings)
    if duplicate is not None:
        warnings.append("Hóa đơn này có vẻ đã được tải lên trước đó (trùng ảnh). Kiểm tra trước khi tạo giao dịch.")

    # Lưu ảnh đã xử lý vào uploads
    upload_dir = settings.UPLOAD_DIR / user.id
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext if ext in {'.jpg', '.jpeg', '.png', '.webp', '.bmp'} else '.png'}"
    stored_path = upload_dir / stored_name
    try:
        if ext == ".png":
            stored_path.write_bytes(image_to_png_bytes(pre.image))
        else:
            import cv2

            ok, buf = cv2.imencode(ext, pre.image)
            if ok:
                stored_path.write_bytes(buf.tobytes())
            else:
                stored_path = stored_path.with_suffix(".png")
                stored_path.write_bytes(image_to_png_bytes(pre.image))
    except OSError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không lưu được ảnh hóa đơn") from exc

    purchase_date = date.fromisoformat(extracted["purchase_date"]) if extracted.get("purchase_date") else None
    receipt = Receipt(
        user_id=user.id,
        store_name=extracted.get("store_name") or "",
        purchase_date=purchase_date,
        total_amount=Decimal(str(extracted["total_amount"])) if extracted.get("total_amount") is not None else None,
        image_path=str(stored_path),
        raw_text=ocr.raw_text[:20000],
        ocr_engine=ocr.engine,
        status="pending",
        file_hash=file_hash,
        warnings=json.dumps(warnings, ensure_ascii=False),
    )
    db.add(receipt)
    db.flush()
    for it in extracted.get("items") or []:
        db.add(
            ReceiptItem(
                receipt_id=receipt.id,
                name=it["name"],
                quantity=Decimal(str(it.get("quantity", 1))),
                unit=it.get("unit", ""),
                unit_price=Decimal(str(it.get("unit_price", 0))),
                total_price=Decimal(str(it.get("total_price", 0))),
            )
        )
    db.commit()
    db.refresh(receipt)
    receipt = db.execute(
        select(Receipt).options(selectinload(Receipt.items)).where(Receipt.id == receipt.id)
    ).scalars().one()
    return {
        "receipt": receipt_to_dict(receipt),
        "extracted": extracted,
        "warnings": warnings,
        "duplicate": duplicate is not None,
        "ai_used": ai_used,
    }


def update_receipt(db: Session, receipt: Receipt, payload) -> Receipt:
    if receipt.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Chỉ có thể chỉnh sửa hóa đơn đang chờ xác nhận",
        )
    data = payload.model_dump(exclude_unset=True)
    if "store_name" in data and data["store_name"] is not None:
        receipt.store_name = data["store_name"]
    if "purchase_date" in data:
        receipt.purchase_date = data["purchase_date"]
    if "total_amount" in data and data["total_amount"] is not None:
        receipt.total_amount = Decimal(str(data["total_amount"]))
    if "items" in data and data["items"] is not None:
        receipt.items.clear()
        db.flush()
        for it in data["items"]:
            qty = Decimal(str(it.get("quantity", 1)))
            unit_price = Decimal(str(it.get("unit_price", 0)))
            total_price = it.get("total_price")
            total_dec = Decimal(str(total_price)) if total_price is not None else qty * unit_price
            receipt.items.append(
                ReceiptItem(
                    name=it["name"],
                    quantity=qty,
                    unit=it.get("unit", ""),
                    unit_price=unit_price,
                    total_price=total_dec,
                )
            )
    db.flush()
    # Kiểm tra lại tổng sau khi sửa
    extracted = {
        "items": [
            {
                "name": i.name,
                "quantity": float(i.quantity),
                "unit_price": float(i.unit_price),
                "total_price": float(i.total_price),
            }
            for i in receipt.items
        ],
        "total_amount": float(receipt.total_amount) if receipt.total_amount is not None else None,
    }
    receipt.warnings = json.dumps(validate_totals(extracted), ensure_ascii=False)
    db.commit()
    db.refresh(receipt)
    return receipt


def confirm_receipt(db: Session, receipt: Receipt, payload) -> tuple[Receipt, Transaction]:
    """Xác nhận hóa đơn → tạo 1 giao dịch chi tiêu gắn receipt_id (chỉ lúc này mới lưu giao dịch)."""
    if receipt.status == "confirmed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hóa đơn này đã được xác nhận trước đó")
    if receipt.status == "discarded":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hóa đơn đã bị hủy")
    category = db.get(Category, payload.category_id)
    if category is None or (category.user_id is not None and category.user_id != receipt.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh mục không tồn tại")
    if category.type != "expense":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Danh mục phải là danh mục chi tiêu")

    # Kiểm tra tổng tiền trước khi lưu
    items_total = sum((Decimal(str(it.total_price)) for it in payload.items), Decimal("0"))
    total = Decimal(str(payload.total_amount))
    warnings = validate_totals(
        {
            "items": [
                {
                    "name": it.name,
                    "quantity": it.quantity,
                    "unit_price": it.unit_price,
                    "total_price": it.total_price if it.total_price is not None else it.quantity * it.unit_price,
                }
                for it in payload.items
            ],
            "total_amount": float(total),
        }
    )
    if abs(total - items_total) > Decimal("1") and not any("không khớp" in w for w in warnings):
        warnings.append("Tổng hóa đơn không khớp tổng các dòng.")

    receipt.store_name = payload.store_name
    receipt.purchase_date = payload.purchase_date
    receipt.total_amount = total
    receipt.items.clear()
    db.flush()
    for it in payload.items:
        unit_price = Decimal(str(it.unit_price))
        line_total = Decimal(str(it.total_price)) if it.total_price is not None else Decimal(str(it.quantity)) * unit_price
        receipt.items.append(
            ReceiptItem(
                name=it.name,
                quantity=Decimal(str(it.quantity)),
                unit=it.unit,
                unit_price=unit_price,
                total_price=line_total,
            )
        )
    receipt.warnings = json.dumps(warnings, ensure_ascii=False)
    receipt.status = "confirmed"
    db.flush()

    txn = Transaction(
        user_id=receipt.user_id,
        category_id=category.id,
        name=payload.store_name or "Hóa đơn",
        amount=total,
        type="expense",
        transaction_date=payload.purchase_date,
        note=payload.note or f"Từ hóa đơn OCR ({len(payload.items)} sản phẩm)",
        source="ocr",
        receipt_id=receipt.id,
    )
    db.add(txn)
    db.commit()
    db.refresh(receipt)
    db.refresh(txn)
    return receipt, txn


def discard_receipt(db: Session, receipt: Receipt) -> Receipt:
    if receipt.status == "confirmed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hóa đơn đã xác nhận, không thể hủy")
    receipt.status = "discarded"
    db.commit()
    db.refresh(receipt)
    return receipt
