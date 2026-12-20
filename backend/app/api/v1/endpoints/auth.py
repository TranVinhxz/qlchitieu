from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import Category, User, UserSettings
from app.schemas.common import TokenResponse
from app.schemas.user import UserLogin, UserOut, UserRegister
from app.services.finance import seed_default_categories

router = APIRouter(prefix="/auth", tags=["Xác thực"])


def _init_user(db: Session, user: User) -> None:
    db.add(UserSettings(user_id=user.id))
    db.flush()
    seed_default_categories(db, user.id)
    from app.services.wallet import seed_default_wallets

    seed_default_wallets(db, user.id)
    db.commit()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, summary="Đăng ký tài khoản")
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email = payload.email.lower()
    existing = db.execute(select(User).where(User.email == email)).scalars().first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email đã được đăng ký")
    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name)
    db.add(user)
    db.flush()
    _init_user(db, user)
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)


@router.post("/login", response_model=TokenResponse, summary="Đăng nhập")
def login(payload: UserLogin, db: Session = Depends(get_db)):
    email = payload.email.lower()
    user = db.execute(select(User).where(User.email == email)).scalars().first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tài khoản đã bị khóa")
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)


@router.post("/logout", summary="Đăng xuất (client xóa token)")
def logout(_: User = Depends(get_current_user)):
    return {"message": "Đã đăng xuất. Hãy xóa token trên client."}


@router.get("/me", response_model=UserOut, summary="Thông tin người dùng hiện tại")
def me(user: User = Depends(get_current_user)):
    return user
