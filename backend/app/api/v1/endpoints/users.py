from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import hash_password, verify_password
from app.db.session import get_db
from app.models.user import Category, User, UserSettings
from app.schemas.common import Message
from app.schemas.user import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    PasswordChange,
    SettingsOut,
    SettingsUpdate,
    UserOut,
    UserUpdate,
)
from app.services.finance import ensure_default_categories, seed_default_categories

router = APIRouter(tags=["Người dùng & Cài đặt"])

AVATAR_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_AVATAR_BYTES = 2 * 1024 * 1024


def _settings_for(db: Session, user: User) -> UserSettings:
    s = db.execute(select(UserSettings).where(UserSettings.user_id == user.id)).scalars().first()
    if s is None:
        s = UserSettings(user_id=user.id)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


def _settings_dict(s: UserSettings) -> dict:
    return {
        "monthly_income": float(s.monthly_income),
        "savings_target": float(s.savings_target),
        "savings_rate": float(s.savings_rate),
        "ai_persona": s.ai_persona,
        "daily_food_budget": float(s.daily_food_budget),
        "weekly_food_budget": float(s.weekly_food_budget),
        "people_count": s.people_count,
        "dietary_goal": s.dietary_goal,
        "max_cook_minutes": s.max_cook_minutes,
        "preferred_foods": json.loads(s.preferred_foods or "[]"),
        "disliked_foods": json.loads(s.disliked_foods or "[]"),
        "theme": s.theme,
    }


# ---------------------------- Hồ sơ người dùng ----------------------------


@router.get("/users/me", response_model=UserOut, summary="Lấy hồ sơ cá nhân")
def get_profile(user: User = Depends(get_current_user)):
    return user


@router.put("/users/me", response_model=UserOut, summary="Cập nhật hồ sơ cá nhân")
def update_profile(payload: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"]:
        user.full_name = data["full_name"].strip()
    if "avatar_url" in data:
        user.avatar_url = data["avatar_url"]
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/me/avatar", response_model=UserOut, summary="Cập nhật ảnh đại diện")
async def upload_avatar(
    file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    content_type = (file.content_type or "").lower()
    if content_type not in AVATAR_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Ảnh đại diện chỉ hỗ trợ JPG, PNG, WEBP",
        )
    content = await file.read()
    if len(content) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Ảnh vượt quá 2MB")
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File rỗng")
    avatar_dir = settings.UPLOAD_DIR / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{user.id}_{uuid.uuid4().hex[:8]}{AVATAR_TYPES[content_type]}"
    path = avatar_dir / filename
    try:
        path.write_bytes(content)
    except OSError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Không lưu được ảnh") from exc
    user.avatar_url = f"/uploads/avatars/{filename}"
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/me/password", response_model=Message, summary="Đổi mật khẩu")
def change_password(payload: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mật khẩu hiện tại không đúng")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return Message(message="Đổi mật khẩu thành công")


@router.get("/users/me/settings", response_model=SettingsOut, summary="Lấy cài đặt cá nhân")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _settings_for(db, user)
    return _settings_dict(s)


@router.put("/users/me/settings", response_model=SettingsOut, summary="Cập nhật cài đặt cá nhân")
def update_settings(
    payload: SettingsUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    s = _settings_for(db, user)
    data = payload.model_dump(exclude_unset=True)
    for key in (
        "monthly_income",
        "savings_target",
        "savings_rate",
        "ai_persona",
        "daily_food_budget",
        "weekly_food_budget",
        "people_count",
        "dietary_goal",
        "max_cook_minutes",
        "theme",
    ):
        if key in data and data[key] is not None:
            setattr(s, key, data[key])
    if "preferred_foods" in data and data["preferred_foods"] is not None:
        s.preferred_foods = json.dumps(data["preferred_foods"], ensure_ascii=False)
    if "disliked_foods" in data and data["disliked_foods"] is not None:
        s.disliked_foods = json.dumps(data["disliked_foods"], ensure_ascii=False)
    db.commit()
    db.refresh(s)
    return _settings_dict(s)


# ---------------------------- Danh mục ----------------------------


@router.get("/categories", response_model=list[CategoryOut], summary="Danh sách danh mục")
def list_categories(type: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_default_categories(db, user)
    stmt = (
        select(Category)
        .where((Category.user_id == user.id) | (Category.user_id.is_(None)))
        .order_by(Category.is_default.desc(), Category.name.asc())
    )
    if type in ("income", "expense"):
        stmt = stmt.where(Category.type == type)
    return list(db.execute(stmt).scalars().all())


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED, summary="Tạo danh mục")
def create_category(payload: CategoryCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dup = db.execute(
        select(Category).where(
            Category.user_id == user.id, Category.name == payload.name, Category.type == payload.type
        )
    ).scalars().first()
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Danh mục đã tồn tại")
    cat = Category(user_id=user.id, **payload.model_dump(), is_default=False)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def _own_category(db: Session, user: User, category_id: str) -> Category:
    cat = db.get(Category, category_id)
    if cat is None or (cat.user_id is not None and cat.user_id != user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Danh mục không tồn tại")
    return cat


@router.put("/categories/{category_id}", response_model=CategoryOut, summary="Sửa danh mục")
def update_category(
    category_id: str, payload: CategoryUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    cat = _own_category(db, user, category_id)
    if cat.user_id is None or cat.is_default:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Không thể sửa danh mục mặc định của hệ thống"
        )
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        cat.name = data["name"].strip()
    if "icon" in data and data["icon"] is not None:
        cat.icon = data["icon"]
    if "color" in data and data["color"] is not None:
        cat.color = data["color"]
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/categories/{category_id}", response_model=Message, summary="Xóa danh mục")
def delete_category(category_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cat = _own_category(db, user, category_id)
    if cat.user_id is None or cat.is_default:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Không thể xóa danh mục mặc định của hệ thống"
        )
    from app.models.finance import Budget, Transaction

    used = db.execute(select(Transaction.id).where(Transaction.category_id == cat.id).limit(1)).scalars().first()
    if used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Danh mục đang được dùng bởi giao dịch. Hãy chuyển giao dịch sang danh mục khác trước.",
        )
    used_budget = db.execute(select(Budget.id).where(Budget.category_id == cat.id).limit(1)).scalars().first()
    if used_budget:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Danh mục đang được dùng bởi ngân sách."
        )
    db.delete(cat)
    db.commit()
    return Message(message="Đã xóa danh mục")
