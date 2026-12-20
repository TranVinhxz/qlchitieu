# Hướng dẫn cài đặt & chạy SmartSpend AI (chi tiết từng bước)

Tài liệu này hướng dẫn cài đặt trên **Windows 10/11**, **macOS** và **Linux**. Phần lớn lệnh dùng được cho cả ba hệ điều hành; chỗ khác nhau được ghi chú rõ.

## 0. Chuẩn bị

| Phần mềm | Kiểm tra | Cài đặt |
|---|---|---|
| Python 3.11/3.12 | `python --version` | https://www.python.org/downloads/ (Windows nhớ tick "Add python.exe to PATH") |
| Node.js 20+ | `node --version` | https://nodejs.org/ |
| Git (tùy chọn) | `git --version` | https://git-scm.com/ |
| Ollama | `ollama --version` | https://ollama.com/download |
| Docker Desktop (tùy chọn) | `docker --version` | https://www.docker.com/products/docker-desktop/ |
| PostgreSQL 14+ (nếu không dùng Docker) | `psql --version` | https://www.postgresql.org/download/ |

Khuyến nghị: dùng Docker cho PostgreSQL + Qdrant + Ollama (mục 5), backend và frontend chạy trực tiếp bằng Python/Node để phát triển.

## 1. Lấy mã nguồn

Giải nén / clone thư mục dự án, mở terminal tại thư mục gốc (nơi có `README.md`, `backend/`, `frontend/`).

## 2. Cấu hình backend

```bash
cd backend
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Windows (cmd):        .venv\Scripts\activate.bat
source .venv/bin/activate      # macOS/Linux
pip install --upgrade pip
pip install -r requirements.txt
```

Tạo file cấu hình:

```bash
cp .env.example .env           # Windows: copy .env.example .env
```

Mở `backend/.env` và sửa tối thiểu:

```env
SECRET_KEY=<chuỗi ngẫu nhiên dài ≥ 32 ký tự>   # tạo: python -c "import secrets; print(secrets.token_urlsafe(48))"
DATABASE_URL=postgresql+psycopg://smartspend:smartspend@localhost:5432/smartspend
# Hoặc dùng SQLite cho nhanh (không cần PostgreSQL):
# DATABASE_URL=sqlite:///./smartspend.db
# AUTO_CREATE_TABLES=true
```

### 2.1. Chuẩn bị PostgreSQL

Cách A – Docker (nhanh nhất):

```bash
docker run -d --name smartspend-postgres \
  -e POSTGRES_USER=smartspend -e POSTGRES_PASSWORD=smartspend -e POSTGRES_DB=smartspend \
  -p 5432:5432 -v smartspend_pgdata:/var/lib/postgresql/data postgres:16-alpine
```

Cách B – PostgreSQL cài sẵn: tạo user + database:

```sql
CREATE USER smartspend WITH PASSWORD 'smartspend';
CREATE DATABASE smartspend OWNER smartspend;
```

### 2.2. Chạy migration

```bash
alembic upgrade head
```

Kỳ vọng: log `Running upgrade -> 262db08d0b87, initial schema` rồi `Running upgrade 262db08d0b87 -> 2fef9670f8fb, multi wallet transfers integrated budget ai actions`.

> **Nếu bạn đã có DB từ phiên bản trước (1 ví):** chỉ cần `alembic upgrade head` — migration `2fef9670f8fb` tự tạo bảng `wallets`, `transfers`, `ai_actions`, thêm cột `wallet_id/status` cho `transactions`, `period_type/start_date/end_date` cho `budgets`, **tạo ví "Tiền mặt" cho mỗi user hiện có và gán toàn bộ giao dịch cũ vào ví này** (không mất dữ liệu). Nếu DB SQLite cũ chưa có bảng `alembic_version` (được tạo bằng `AUTO_CREATE_TABLES`), chạy:
> ```bash
> alembic stamp 262db08d0b87
> alembic upgrade head
> ```

Kỳ vọng: log `Running upgrade 262db08d0b87 -> 2fef9670f8fb, multi wallet transfers integrated budget ai actions`. Kiểm tra bảng:

```bash
python -c "from app.db.session import engine; from sqlalchemy import inspect; print(sorted(inspect(engine).get_table_names()))"
```

### 2.3. Seed dữ liệu demo

```bash
python -m seed.seed_demo
```

Kỳ vọng: `Đã seed 24 thực phẩm và 14 món ăn`, `Đã tạo tài khoản demo`, `Seed hoàn tất`. Tài khoản: `demo@smartspend.vn / Demo@12345`.

### 2.4. Chạy backend

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Kiểm tra:

```bash
curl http://127.0.0.1:8000/api/health
# {"status":"ok","app":"SmartSpend AI","version":"1.0.0"}
```

Mở http://127.0.0.1:8000/docs → bấm **Authorize** → nhập `Bearer <token>` (lấy từ `/api/auth/login`).

## 3. Cài Ollama và model

1. Cài Ollama theo hướng dẫn trang chủ; sau khi cài, Ollama thường tự chạy nền (`ollama serve`).
2. Tải model:

```bash
ollama pull qwen3:4b      # ~2.5 GB – model chat/trích xuất hóa đơn
ollama pull bge-m3        # ~1.2 GB – embedding đa ngôn ngữ cho RAG
```

3. Kiểm tra:

```bash
ollama list
curl http://127.0.0.1:11434/api/tags
```

4. Nếu backend báo không kết nối được Ollama: kiểm tra `OLLAMA_BASE_URL` trong `backend/.env`, cổng 11434 có bị firewall chặn không, hoặc chạy `ollama serve` trong terminal khác.

> Máy 8GB RAM: nên chỉ chạy một model cùng lúc. Lần đầu gọi `qwen3:4b` mất 1–3 phút để nạp model; các lần sau nhanh hơn (30–90 giây/câu trả lời trên CPU).

## 4. Qdrant (RAG)

Docker:

```bash
docker run -d --name smartspend-qdrant -p 6333:6333 -p 6334:6334 \
  -v smartspend_qdrant:/qdrant/storage qdrant/qdrant
```

Kiểm tra: http://127.0.0.1:6333/dashboard

Sau khi backend + Ollama chạy:

```bash
# Lấy token
curl -s -X POST http://127.0.0.1:8000/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"demo@smartspend.vn","password":"Demo@12345"}'
# Gọi reindex với token vừa nhận
curl -X POST http://127.0.0.1:8000/api/ai/rag/reindex -H "Authorization: Bearer <token>"
```

Kỳ vọng: `{"indexed": 42, "backend": "qdrant"}` (số tài liệu tùy dữ liệu). Nếu Qdrant không chạy: `"backend": "local"`.

## 5. PaddleOCR

```bash
pip install rapidocr-onnxruntime onnxruntime opencv-python-headless pillow
```

- `rapidocr-onnxruntime` dùng model PaddleOCR dạng ONNX, không cần cài PaddlePaddle.
- Kiểm tra: `curl http://127.0.0.1:8000/api/health/services` → `"ocr": {"paddle": true, ...}`.
- Muốn dùng PaddleOCR gốc: `pip install paddlepaddle paddleocr` (backend tự phát hiện).
- Muốn Tesseract: cài Tesseract + `tesseract --list-langs` thấy `vie`, đặt `OCR_ENGINE=tesseract`.

Thử OCR: trang **Quét hóa đơn** → tải ảnh hóa đơn → kiểm tra kết quả → sửa nếu cần → **Xác nhận & tạo giao dịch**.

## 6. Frontend

```bash
cd frontend
npm install
npm run dev
```

Mở http://localhost:5173. Vite proxy `/api` → `http://127.0.0.1:8000` (cấu hình trong `vite.config.ts`). Nếu backend chạy nơi khác, tạo `frontend/.env`:

```env
VITE_API_URL=http://127.0.0.1:8000
```

Build production:

```bash
npm run build            # tạo frontend/dist
```

Phục vụ nhanh bản build (không cần nginx):

```bash
python ../scripts/serve_frontend.py --port 5173 --backend http://127.0.0.1:8000
```

## 7. Chạy test

```bash
cd backend
python -m pytest tests -q          # 109 test, ~70 giây
```

Smoke test end-to-end (cần backend + Ollama đang chạy):

```bash
python ../scripts/smoke_test.py
```

## 8. Docker Compose (tùy chọn)

```bash
cd <thư mục gốc>
copy .env.example .env         # đổi SECRET_KEY, POSTGRES_PASSWORD
cd frontend && npm install && npm run build && cd ..
docker compose up -d --build
docker exec -it smartspend-ollama ollama pull qwen3:4b
docker exec -it smartspend-ollama ollama pull bge-m3
docker exec -it smartspend-backend python -m seed.seed_demo
```

- Frontend: http://localhost:5173 (nginx)
- Backend: http://localhost:8000/docs
- PostgreSQL: localhost:5432, Qdrant: localhost:6333, Ollama: localhost:11434

## 9. Xử lý sự cố thường gặp

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| `psycopg.OperationalError: connection refused` | PostgreSQL chưa chạy hoặc sai `DATABASE_URL`. Kiểm tra Docker/Service; dùng SQLite tạm nếu cần. |
| `alembic` lỗi encoding trên Windows | `alembic.ini` phải lưu UTF-8 (đã có sẵn trong repo). Chạy trong PowerShell với `$env:PYTHONIOENCODING="utf-8"`. |
| Chatbot trả lời `fallback=true` | Ollama không chạy / model chưa pull. Chạy `ollama list`; xem `GET /api/ai/status`. |
| Chatbot chậm 1–3 phút | Qwen3:4B chạy CPU. Bình thường ở lần gọi đầu; các lần sau nhanh hơn. |
| `Không có engine OCR khả dụng` | Cài `rapidocr-onnxruntime onnxruntime opencv-python-headless` hoặc Tesseract; xem `/api/health/services`. |
| Ảnh hóa đơn bị từ chối 415 | Chỉ nhận JPG/PNG/WEBP/BMP. Đổi định dạng hoặc chụp lại. |
| `Qdrant` không kết nối | Không bắt buộc — RAG tự fallback local. Muốn dùng Qdrant: chạy container, bấm "Lập chỉ mục RAG". |
| Frontend báo "Không kết nối được backend" | Backend chưa chạy hoặc sai `VITE_API_URL`. Kiểm tra `http://127.0.0.1:8000/api/health`. |
| CORS error | Thêm origin của frontend vào `CORS_ORIGINS` trong `backend/.env`. |
| `401` liên tục | Token hết hạn → đăng nhập lại. Kiểm tra đồng hồ hệ thống và `SECRET_KEY` không đổi giữa các lần chạy. |

## 10. Ghi chú phiên bản

- Backend đã được kiểm thử trên Python 3.12, Windows 11: 109 pytest pass, smoke test end-to-end pass (xem `docs/REPORT.md`).
- Frontend đã kiểm tra `tsc` (typecheck) và build bằng Vite/esbuild.
- Docker Compose và nhánh Qdrant thật chưa chạy thử trong môi trường phát triển này (Docker daemon không khả dụng); cấu hình theo tài liệu chính thức.
- Trợ lý AI: thao tác ghi (giao dịch/chuyển ví/ngân sách/mục tiêu/thực đơn) hoạt động ngay cả khi Ollama không chạy; câu trả lời tư vấn tự do cần Ollama.
