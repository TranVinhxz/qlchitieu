from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.food import FoodPrice, FoodProduct
from app.models.user import User
from app.schemas.common import Message
from app.schemas.more import FoodPriceCreate, FoodPriceOut, FoodProductCreate, FoodProductOut, FoodProductUpdate
from app.services.food import latest_price, price_map, product_to_dict

router = APIRouter(prefix="/food-products", tags=["Thực phẩm & Giá"])


def _product_or_404(db: Session, product_id: str) -> FoodProduct:
    product = db.get(FoodProduct, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sản phẩm không tồn tại")
    return product


@router.get("", response_model=list[FoodProductOut], summary="Danh sách thực phẩm (tìm kiếm + lọc)")
def list_products(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FoodProduct)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(FoodProduct.name.ilike(like), FoodProduct.description.ilike(like)))
    if category:
        stmt = stmt.where(FoodProduct.category == category)
    products = db.execute(stmt.order_by(FoodProduct.name.asc()).offset(offset).limit(limit)).scalars().all()
    prices = price_map(db, [p.id for p in products])
    out = []
    for p in products:
        price = prices.get(p.id)
        out.append(
            FoodProductOut(
                id=p.id,
                name=p.name,
                unit=p.unit,
                category=p.category,
                calories=float(p.calories) if p.calories is not None else None,
                protein=float(p.protein) if p.protein is not None else None,
                fat=float(p.fat) if p.fat is not None else None,
                carbs=float(p.carbs) if p.carbs is not None else None,
                description=p.description,
                latest_price=float(price.price) if price else None,
                price_source=price.source if price else None,
                price_is_estimated=bool(price.is_estimated) if price else False,
                price_updated_at=price.updated_at if price else None,
            )
        )
    return out


@router.get("/categories", summary="Danh sách nhóm thực phẩm")
def product_categories(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(FoodProduct.category).distinct().order_by(FoodProduct.category)).scalars().all()
    return {"categories": rows}


@router.post("", response_model=FoodProductOut, status_code=status.HTTP_201_CREATED, summary="Thêm thực phẩm")
def create_product(payload: FoodProductCreate, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dup = db.execute(
        select(FoodProduct).where(func.lower(FoodProduct.name) == payload.name.lower())
    ).scalars().first()
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Thực phẩm cùng tên đã tồn tại")
    data = payload.model_dump(exclude={"price", "price_source"})
    product = FoodProduct(**data)
    db.add(product)
    db.flush()
    if payload.price is not None:
        db.add(
            FoodPrice(
                product_id=product.id,
                price=Decimal(str(payload.price)),
                source=payload.price_source or "Người dùng nhập",
            )
        )
    db.commit()
    db.refresh(product)
    return product_to_dict(db, product)


@router.put("/{product_id}", response_model=FoodProductOut, summary="Sửa thực phẩm")
def update_product(
    product_id: str, payload: FoodProductUpdate, _: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    product = _product_or_404(db, product_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product_to_dict(db, product)


@router.delete("/{product_id}", response_model=Message, summary="Xóa thực phẩm")
def delete_product(product_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.food import RecipeIngredient

    used = db.execute(
        select(RecipeIngredient.id).where(RecipeIngredient.product_id == product_id).limit(1)
    ).scalars().first()
    if used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Thực phẩm đang được dùng trong công thức món ăn, không thể xóa.",
        )
    product = _product_or_404(db, product_id)
    db.delete(product)
    db.commit()
    return Message(message="Đã xóa thực phẩm")


@router.get("/{product_id}/prices", response_model=list[FoodPriceOut], summary="Lịch sử giá của thực phẩm")
def list_prices(product_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _product_or_404(db, product_id)
    rows = (
        db.execute(
            select(FoodPrice)
            .where(FoodPrice.product_id == product_id)
            .order_by(FoodPrice.updated_at.desc(), FoodPrice.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return rows


@router.post(
    "/{product_id}/prices", response_model=FoodPriceOut, status_code=status.HTTP_201_CREATED, summary="Cập nhật giá thực phẩm"
)
def add_price(
    product_id: str, payload: FoodPriceCreate, _: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    product = _product_or_404(db, product_id)
    price = FoodPrice(
        product_id=product.id,
        price=Decimal(str(payload.price)),
        source=payload.source,
        source_url=payload.source_url,
        is_estimated=payload.is_estimated,
    )
    db.add(price)
    db.commit()
    db.refresh(price)
    return price


@router.post("/import-csv", summary="Nhập thực phẩm & giá từ CSV")
async def import_csv(
    file: UploadFile = File(...), _: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """CSV cột: name,unit,category,calories,protein,fat,carbs,description,price,source,is_estimated

    - Nếu sản phẩm (theo tên) chưa có → tạo mới.
    - Nếu đã có → cập nhật thông tin (nếu trống thì giữ nguyên).
    - Nếu có price → thêm một bản ghi FoodPrice mới (lịch sử giá).
    """
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File CSV vượt quá 5MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("latin-1")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File CSV không đúng bảng mã UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "name" not in [f.strip().lower() for f in reader.fieldnames]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV phải có cột 'name'")

    created = updated = prices_added = 0
    errors: list[dict] = []

    def _num(v: str | None) -> float | None:
        if v is None or str(v).strip() == "":
            return None
        try:
            return float(str(v).replace(",", "").strip())
        except (ValueError, InvalidOperation):
            return None

    for line_no, row in enumerate(reader, start=2):
        row = { (k or "").strip().lower(): (v or "").strip() for k, v in row.items() }
        name = row.get("name", "")
        if not name:
            errors.append({"line": line_no, "error": "Thiếu tên sản phẩm"})
            continue
        product = db.execute(
            select(FoodProduct).where(func.lower(FoodProduct.name) == name.lower())
        ).scalars().first()
        if product is None:
            product = FoodProduct(
                name=name,
                unit=row.get("unit") or "kg",
                category=row.get("category") or "Khác",
                calories=_num(row.get("calories")),
                protein=_num(row.get("protein")),
                fat=_num(row.get("fat")),
                carbs=_num(row.get("carbs")),
                description=row.get("description", ""),
            )
            db.add(product)
            db.flush()
            created += 1
        else:
            changed = False
            for attr, val in (
                ("unit", row.get("unit")),
                ("category", row.get("category")),
                ("description", row.get("description")),
            ):
                if val and getattr(product, attr) != val:
                    setattr(product, attr, val)
                    changed = True
            for attr in ("calories", "protein", "fat", "carbs"):
                val = _num(row.get(attr))
                if val is not None:
                    setattr(product, attr, val)
                    changed = True
            if changed:
                updated += 1
        price = _num(row.get("price"))
        if price is not None and price > 0:
            db.add(
                FoodPrice(
                    product_id=product.id,
                    price=Decimal(str(price)),
                    source=row.get("source") or "CSV",
                    source_url=row.get("source_url", ""),
                    is_estimated=(row.get("is_estimated", "").lower() in {"1", "true", "yes"}),
                )
            )
            prices_added += 1
    db.commit()
    return {
        "created": created,
        "updated": updated,
        "prices_added": prices_added,
        "errors": errors[:50],
        "error_count": len(errors),
    }


@router.get("/{product_id}", response_model=FoodProductOut, summary="Chi tiết thực phẩm")
def get_product(product_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return product_to_dict(db, _product_or_404(db, product_id))
