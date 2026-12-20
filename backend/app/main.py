from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.db.base import Base
from app.db.session import engine

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()
    if settings.AUTO_CREATE_TABLES:
        # SQLite (dev/test): tự tạo bảng. PostgreSQL nên chạy `alembic upgrade head`.
        import app.models  # noqa: F401 - đăng ký model

        Base.metadata.create_all(bind=engine)
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    from app.rag.qdrant_rest import local_store

    local_store.attach_path(str(settings.BASE_DIR / "rag_local_vectors.json"))
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description=(
        "API quản lý chi tiêu cá nhân tích hợp AI (Ollama Qwen3:4B), RAG (Qdrant), "
        "gợi ý bữa ăn theo ngân sách và OCR hóa đơn. "
        "Xác thực bằng JWT Bearer: gọi /api/auth/login để lấy token, sau đó bấm Authorize trong Swagger."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_PREFIX)


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        errors.append({"field": loc, "message": err.get("msg", "Dữ liệu không hợp lệ")})
    return JSONResponse(
        status_code=422,
        content={"detail": "Dữ liệu gửi lên không hợp lệ", "errors": errors},
    )


@app.exception_handler(SQLAlchemyError)
async def db_error_handler(_request: Request, exc: SQLAlchemyError):
    logger.exception("Lỗi cơ sở dữ liệu: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Có lỗi xảy ra với cơ sở dữ liệu. Vui lòng thử lại sau."},
    )


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    logger.exception("Lỗi không xử lý: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Có lỗi hệ thống. Vui lòng thử lại sau."},
    )


@app.get("/api/health", tags=["Hệ thống"], summary="Kiểm tra tình trạng backend")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.VERSION}


@app.get("/api/health/services", tags=["Hệ thống"], summary="Tình trạng các dịch vụ AI/OCR/RAG")
async def health_services():
    from app.ai.ollama_client import ollama
    from app.ocr.engine import ocr_available
    from app.rag.service import rag_status

    return {
        "ollama": await ollama.health(),
        "ocr": ocr_available(),
        "rag": rag_status(),
    }


settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")
