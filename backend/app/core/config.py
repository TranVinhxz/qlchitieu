"""Cấu hình ứng dụng SmartSpend AI (đọc từ biến môi trường / file .env)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/ là thư mục gốc của backend
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return int(raw) if raw is not None and raw.strip() != "" else default
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    try:
        return float(raw) if raw is not None and raw.strip() != "" else default
    except ValueError:
        return default


class Settings:
    APP_NAME = "SmartSpend AI"
    VERSION = "1.0.0"
    API_PREFIX = "/api"
    BASE_DIR = BASE_DIR

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me-please-0123456789abcdef")
    ALGORITHM = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES = _int("ACCESS_TOKEN_EXPIRE_MINUTES", 1440)

    _default_db = f"sqlite:///{(BASE_DIR / 'smartspend.db').as_posix()}"
    DATABASE_URL = os.getenv("DATABASE_URL", _default_db)
    # Tự tạo bảng khi chạy với SQLite (tiện cho dev/test). PostgreSQL nên dùng Alembic.
    AUTO_CREATE_TABLES = _bool("AUTO_CREATE_TABLES", DATABASE_URL.startswith("sqlite"))

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]

    # --- AI: Ollama ---
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
    OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3")
    OLLAMA_TIMEOUT = _float("OLLAMA_TIMEOUT", 240.0)
    OLLAMA_EMBED_TIMEOUT = _float("OLLAMA_EMBED_TIMEOUT", 300.0)
    OLLAMA_HEALTH_TIMEOUT = _float("OLLAMA_HEALTH_TIMEOUT", 3.0)

    # --- RAG: Qdrant ---
    QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
    QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
    QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "smartspend_knowledge")
    RAG_ENABLED = _bool("RAG_ENABLED", True)

    # --- OCR / upload ---
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_SIZE_MB = _int("MAX_UPLOAD_SIZE_MB", 8)
    OCR_ENGINE = os.getenv("OCR_ENGINE", "auto")  # auto | paddle | tesseract | none

    # --- Nghiệp vụ cảnh báo ---
    BUDGET_WARNING_THRESHOLDS = (80, 90, 100)
    LARGE_TRANSACTION_FACTOR = _float("LARGE_TRANSACTION_FACTOR", 3.0)
    LARGE_TRANSACTION_MIN = _float("LARGE_TRANSACTION_MIN", 500_000.0)
    CATEGORY_SPIKE_PERCENT = _float("CATEGORY_SPIKE_PERCENT", 40.0)
    SHOPPING_FREQUENCY_INCREASE = _float("SHOPPING_FREQUENCY_INCREASE", 50.0)

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


settings = Settings()
