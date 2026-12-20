"""Cấu hình pytest: dùng SQLite tạm cho test, tắt tự tạo bảng để kiểm soát schema."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Phải set env TRƯỚC khi import app (config đọc env lúc import)
# Dùng thư mục tạm nằm trong workspace (thư mục Temp hệ thống có thể bị sandbox chặn ghi)
_TMP_DIR = Path(__file__).resolve().parent / ".tmp"
_TMP_DIR.mkdir(parents=True, exist_ok=True)
_TEST_DB = _TMP_DIR / "test.db"
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef-0123456789abcdef"
os.environ["RAG_ENABLED"] = "false"
os.environ["UPLOAD_DIR"] = str(_TMP_DIR / "uploads")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def register_user(client: TestClient, email: str, password: str = "Test@12345", name: str = "Người dùng Test"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


import itertools

_counter = itertools.count(1)


@pytest.fixture()
def auth_headers(client):
    return register_user(client, f"user_a{next(_counter)}@test.vn")


@pytest.fixture()
def other_headers(client):
    return register_user(client, f"user_b{next(_counter)}@test.vn")


@pytest.fixture()
def wallets(client, auth_headers):
    r = client.get("/api/wallets", headers=auth_headers)
    assert r.status_code == 200
    return {w["name"]: w for w in r.json()}


@pytest.fixture()
def categories(client, auth_headers):
    r = client.get("/api/categories", headers=auth_headers)
    assert r.status_code == 200
    return {c["name"]: c for c in r.json()}
