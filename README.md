# SmartSpend AI – Trợ lý tài chính cá nhân thông minh kết hợp lập kế hoạch bữa ăn tiết kiệm

SmartSpend AI giúp người dùng (sinh viên, người trẻ) quản lý **nhiều ví cá nhân**, thu nhập – chi tiêu, hạn mức ngân sách theo tháng/danh mục, quỹ tiết kiệm, phân tích tài chính bằng AI local (Ollama + Qwen3:4B), lập thực đơn theo ngân sách ăn uống kèm danh sách đi chợ, quét hóa đơn bằng OCR và cảnh báo chi tiêu bất thường.

**Định hướng sản phẩm (đã chốt):** Dashboard-first · Multi-wallet · AI Assistant (chat + điều khiển chức năng có xác nhận) · Meal Planning tích hợp ngân sách chung.

> Toàn bộ dữ liệu tài chính (số dư ví, ngân sách, chi phí thực đơn, tổng hóa đơn) được **backend tính bằng Decimal** – AI chỉ diễn giải và đề xuất, không tự bịa số liệu và **không ghi dữ liệu nếu chưa được người dùng xác nhận**.

## 0. Menu chính thức

| Nhóm | Mục |
|---|---|
| Chính | **Tổng quan** (trang mặc định sau đăng nhập) · **Trợ lý AI** · **Giao dịch** (thu/chi + chuyển ví) · **Ví & Ngân sách** · **Quỹ tiết kiệm** · **Kế hoạch bữa ăn** · **Báo cáo** |
| Tiện ích | **Quét hóa đơn** (truy cập nhanh từ Dashboard, Giao dịch, Trợ lý AI) · **Cài đặt** |
| Truy cập phụ (trong menu tài khoản) | Cảnh báo · Dữ liệu thực phẩm & món ăn · Danh sách đi chợ |

## 1. Kiến trúc tổng thể

```
┌──────────────────────────── Frontend (React 18 + Vite + TypeScript + Ant Design + Recharts) ────────────────────────────┐
│  Trang: Đăng nhập/Đăng ký · Tổng quan · Trợ lý AI · Giao dịch · Ví & Ngân sách · Quỹ tiết kiệm · Kế hoạch bữa ăn       │
│         Báo cáo · Quét hóa đơn · Cài đặt · (phụ) Cảnh báo · Thực phẩm & món ăn · Danh sách đi chợ                       │
└───────────────────────────────────────────────┬─────────────────────────────────────────────────────────────────────────┘
                                                │ REST /api/*  (JWT Bearer)
┌───────────────────────────────────────────────▼─────────────────────────────────────────────────────────────────────────┐
│ Backend: FastAPI (app/api → app/services → SQLAlchemy models)                                                           │
│  · app/core      cấu hình, JWT, bcrypt, dependencies, logging                                                           │
│  · app/models    User, UserSettings, Wallet, Category, Transaction, Transfer, Budget, SavingsGoal, Receipt(+Items),     │
│                  FoodProduct, FoodPrice, Recipe(+Ingredients), MealPlan(+Items), ShoppingList(+Items),                  │
│                  ChatbotConversation/Message, AIAction, Alert                                                           │
│  · app/schemas   Pydantic request/response                                                                              │
│  · app/services  wallet (số dư ví/chuyển ví), finance (ngân sách/dashboard/cảnh báo), savings (góp/rút quỹ),           │
│                  meal (xếp thực đơn), food (giá/món), receipt (OCR→xác nhận)                                            │
│  · app/ai        ollama_client (Qwen3:4B), prompts (3 phong cách), finance_context, assistant (ý định → xem trước → xác nhận) │
│  · app/rag       Qdrant REST + fallback LocalVectorStore (bge-m3 embedding)                                             │
│  · app/ocr       OpenCV tiền xử lý → PaddleOCR (RapidOCR ONNX) → Qwen trích xuất JSON → backend kiểm tra tổng tiền     │
└───────────────┬───────────────────────────────────────┬─────────────────────────────────┬───────────────────────────────┘
                │                                       │                                 │
        ┌───────▼────────┐                    ┌─────────▼──────────┐             ┌────────▼─────────┐
        │  PostgreSQL     │                    │  Ollama (local)    │             │  Qdrant (vector) │
        │  (Alembic)      │                    │  qwen3:4b, bge-m3  │             │  RAG kiến thức   │
        └────────────────┘                    └────────────────────┘             └──────────────────┘
```

- **Multi-wallet**: mỗi người dùng có nhiều ví cá nhân (`cash`, `bank`, `ewallet`, `savings`, `custom`). Số dư ví = số dư ban đầu + thu nhập + chuyển vào − chi tiêu − chuyển ra (tất cả tính bằng Decimal ở backend).
- **Chuyển ví**: ghi bảng `transfers` (ví nguồn, ví đích, số tiền, ngày, trạng thái); **không** tính là thu nhập/chi tiêu và **không** làm thay đổi tổng tài sản. Có hoàn tác bằng bản ghi đảo chiều để giữ vết kiểm toán.
- **Ngân sách tích hợp**: ngân sách chung theo tháng và danh mục. **Không có ngân sách ăn uống riêng** — danh mục "Ăn uống" là một danh mục trong ngân sách chung. Kế hoạch bữa ăn tự động lấy hạn mức còn lại của danh mục này (và cảnh báo nếu mức chi vượt phần còn lại).
- **Trợ lý AI**: nhận diện ý định → trích xuất trường → hỏi lại khi thiếu/mơ hồ → xác thực bằng backend → hiển thị bản xem trước → **chỉ thực thi khi người dùng bấm Xác nhận** (bảng `ai_actions`). Hỗ trợ thêm giao dịch, chuyển ví, tạo ngân sách, tạo mục tiêu tiết kiệm, lập thực đơn; truy vấn số dư ví, ngân sách, thống kê chi tiêu.
- **Database**: PostgreSQL (production, Alembic migrations) – SQLite được hỗ trợ tự động cho dev/test (`AUTO_CREATE_TABLES=true`).
- **AI**: Ollama local chạy `qwen3:4b` (chat, chuẩn hóa OCR) + `bge-m3` (embedding đa ngôn ngữ). Prompt Engineering theo 3 phong cách: Nhẹ nhàng / Thẳng thắn / Nghiêm khắc.
- **RAG**: Qdrant lưu vector món ăn, thực phẩm/giá, kiến thức dinh dưỡng – tiết kiệm. Nếu Qdrant không chạy, hệ thống tự fallback vector store cục bộ (cosine similarity) để chatbot vẫn hoạt động.
- **OCR**: OpenCV tiền xử lý (phát hiện ảnh mờ/nghiêng, làm phẳng nền) → PaddleOCR (triển khai qua `rapidocr-onnxruntime`) → Qwen trích xuất JSON có cấu trúc → backend kiểm tra `số lượng × đơn giá = thành tiền`, `tổng hóa đơn = tổng các dòng` → người dùng sửa & xác nhận → mới tạo giao dịch.

Sơ đồ thư mục chi tiết: xem [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Thiết kế database: [docs/DATABASE.md](docs/DATABASE.md). API: [docs/API.md](docs/API.md) và Swagger tại `/docs`.

## 2. Yêu cầu môi trường

| Thành phần | Phiên bản gợi ý | Ghi chú |
|---|---|---|
| Python | 3.11 – 3.12 | Backend FastAPI |
| Node.js | 20+ | Frontend Vite |
| PostgreSQL | 14+ | Bắt buộc cho production (Docker Compose có sẵn) |
| Ollama | mới nhất | Chạy local; model `qwen3:4b`, `bge-m3` |
| Qdrant | 1.10+ | Docker hoặc binary; không có vẫn chạy được với fallback |
| Docker Desktop | tùy chọn | Cho PostgreSQL/Qdrant/Ollama qua `docker-compose.yml` |

Phần cứng tham khảo: 8 GB RAM trở lên (16 GB khuyến nghị nếu chạy Qwen3:4B + PostgreSQL cùng lúc). Không cần GPU (chạy CPU chậm hơn ~1–3 phút cho câu trả lời đầu tiên).

## 3. Cài đặt nhanh (không dùng Docker)

### 3.1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# Sửa DATABASE_URL, SECRET_KEY trong .env
```

Nếu chưa có PostgreSQL, có thể dùng SQLite cho dev nhanh:

```env
DATABASE_URL=sqlite:///./smartspend.db
AUTO_CREATE_TABLES=true
```

Khởi tạo database (PostgreSQL):

```bash
alembic upgrade head
```

Seed dữ liệu mẫu (tài khoản demo, giao dịch, ngân sách, thực phẩm, món ăn):

```bash
python -m seed.seed_demo
```

Chạy backend:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health: http://127.0.0.1:8000/api/health

### 3.2. Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (proxy /api → 127.0.0.1:8000)
```

Hoặc build production:

```bash
npm run build
# Có thể phục vụ dist/ bằng nginx hoặc:
python ../scripts/serve_frontend.py --port 5173 --backend http://127.0.0.1:8000
```

> Nếu backend chạy ở địa chỉ khác, đặt `VITE_API_URL=http://host:8000` trong `frontend/.env`.

### 3.3. Tài khoản demo

Sau khi chạy seed:

| Email | Mật khẩu |
|---|---|
| `demo@smartspend.vn` | `Demo@12345` |

Dữ liệu demo gồm: ~24 giao dịch 2 tháng, 13 ngân sách, 2 mục tiêu tiết kiệm, 24 thực phẩm + 14 món ăn kèm giá tham khảo, cảnh báo được sinh tự động.

## 4. Cài đặt Ollama & model

```bash
# Cài Ollama: https://ollama.com/download  (hoặc winget install Ollama.Ollama / brew install ollama)
ollama serve            # thường tự chạy nền sau khi cài

ollama pull qwen3:4b    # model chat chính
ollama pull bge-m3      # model embedding đa ngôn ngữ cho RAG

ollama list             # kiểm tra
```

Kiểm tra nhanh:

```bash
curl http://127.0.0.1:11434/api/tags
```

- `OLLAMA_BASE_URL` trong `backend/.env` mặc định `http://127.0.0.1:11434`.
- **Xử lý khi Ollama không hoạt động**: chatbot trả lời bằng bảng số liệu do backend tính (cờ `fallback=true`), OCR dùng bộ parser quy tắc dự phòng; giao diện hiển thị cảnh báo trạng thái dịch vụ. Không có chức năng nào bị "treo".
- Qwen3 mặc định bật chế độ "thinking" rất chậm trên máy yếu – backend đặt `think: false` và yêu cầu trả về JSON `{"answer": "..."}` để phản hồi ngắn, đúng tiếng Việt.

## 5. Khởi động Qdrant

Cách 1 – Docker:

```bash
docker run -d --name smartspend-qdrant -p 6333:6333 -p 6334:6334 \
  -v qdrant_storage:/qdrant/storage qdrant/qdrant
```

Cách 2 – dùng `docker-compose.yml` (mục `qdrant`).

Cách 3 – binary: tải từ https://github.com/qdrant/qdrant/releases và chạy `./qdrant`.

Sau khi backend và Ollama chạy:

```bash
# Xây dựng chỉ mục RAG (embedding món ăn, thực phẩm, kiến thức bằng bge-m3)
curl -X POST http://127.0.0.1:8000/api/ai/rag/reindex -H "Authorization: Bearer <token>"
```

Hoặc bấm nút **Lập chỉ mục RAG** trong trang AI Chatbot. Nếu Qdrant không chạy, kết quả trả về `backend: "local"` (fallback vector cục bộ, lưu ở `backend/rag_local_vectors.json`).

## 6. Cài đặt PaddleOCR

Backend dùng PaddleOCR thông qua gói `rapidocr-onnxruntime` (ONNX, không cần cài PaddlePaddle nặng, chạy tốt trên CPU Windows/Linux/macOS):

```bash
pip install rapidocr-onnxruntime onnxruntime opencv-python-headless pillow
```

- Đã có sẵn trong `backend/requirements.txt`.
- Engine OCR tự chọn: `OCR_ENGINE=auto` → thử PaddleOCR/RapidOCR trước, sau đó Tesseract (nếu cài), cuối cùng báo lỗi 503 rõ ràng kèm hướng dẫn.
- Muốn dùng PaddleOCR chính thức: `pip install paddlepaddle paddleocr`, backend tự nhận (`from paddleocr import PaddleOCR`).
- Muốn dùng Tesseract: cài Tesseract OCR + gói ngôn ngữ `vie` (`tesseract --list-langs`), đặt `OCR_ENGINE=tesseract`.
- Kiểm tra engine: `GET /api/health/services`.

## 7. Import dữ liệu món ăn & thực phẩm

### 7.1. CSV (khuyến nghị)

Trang **Thực phẩm & món ăn → Nhập CSV**, hoặc:

```bash
curl -X POST http://127.0.0.1:8000/api/food-products/import-csv \
  -H "Authorization: Bearer <token>" \
  -F "file=@backend/seed/foods_sample.csv"
```

Cột CSV:

```
name,unit,category,calories,protein,fat,carbs,description,price,source,is_estimated
```

- Sản phẩm trùng tên → cập nhật thông tin, không tạo trùng.
- Có `price` → thêm bản ghi lịch sử giá mới vào `food_prices`.
- `is_estimated=true` khi giá chỉ là ước tính; `source` ghi rõ nguồn (VD "Đi chợ 19/12", "Bách Hóa Xanh").

### 7.2. Qua giao diện

- **Thực phẩm**: thêm/sửa/xóa, cập nhật giá (lưu lịch sử), xem lịch sử giá.
- **Món ăn**: tên, loại bữa, thời gian nấu, khẩu phần, nguyên liệu (gắn với thực phẩm để tính chi phí), các bước chế biến, tags, dinh dưỡng, ảnh.
- **Món ăn** có chi phí ước tính tự động = Σ(giá thực phẩm × số lượng); nguyên liệu chưa có giá được đánh dấu là ước tính.

### 7.3. Crawler (mở rộng, không bắt buộc)

Không có crawler tự động trong bản này để tránh vượt cơ chế bảo vệ website. Có thể bổ sung `scripts/crawl_prices.py` gọi API công khai được phép hoặc dùng CSV. **Không bypass CAPTCHA/đăng nhập.**

## 8. Cách kiểm tra các chức năng

### 8.1. Test tự động

```bash
cd backend
python -m pytest tests -q          # 109 test: unit + integration (SQLite tạm)
```

Bộ test bao gồm: đăng ký/đăng nhập/JWT, phân quyền dữ liệu giữa các user, **multi-wallet (tạo/sửa/ẩn/xóa ví, số dư theo ví, lọc giao dịch theo ví)**, **chuyển ví (số dư hai ví, tổng tài sản không đổi, không tạo thu/chi, không đủ số dư, hoàn tác)**, CRUD giao dịch + tìm kiếm/lọc, tính ngân sách & ngưỡng 80/90/100%, dashboard, báo cáo, cảnh báo, mục tiêu tiết kiệm + góp/rút quỹ, **Trợ lý AI (ý định, xem trước, xác nhận/hủy, hỏi lại khi thiếu, chuyển ví qua AI, ngân sách/mục tiêu/thực đơn qua AI)**, chatbot (mock Ollama: kiểm tra dữ liệu thật đưa vào prompt, phong cách, fallback khi Ollama lỗi), **thực đơn lấy ngân sách Ăn uống còn lại + cảnh báo vượt**, thực phẩm/món ăn/CSV, danh sách đi chợ, hóa đơn (xác nhận mới tạo giao dịch, kiểm tra tổng tiền, validate upload).

Smoke test end-to-end (backend + Ollama + OCR thật đang chạy):

```bash
python scripts/smoke_test.py        # BASE_URL=http://127.0.0.1:8000
```

### 8.2. Kịch bản thủ công trên giao diện

1. Đăng nhập `demo@smartspend.vn / Demo@12345` → vào thẳng **Tổng quan** (Dashboard-first).
2. **Tổng quan**: thu/chi/số dư, **tổng tài sản & danh sách ví**, biểu đồ 6 tháng, chi theo danh mục, **tiến độ quỹ tiết kiệm**, **ngân sách ăn uống còn lại → nút lập thực đơn**, cảnh báo ngân sách, **lối tắt hỏi Trợ lý AI**.
3. **Ví & Ngân sách**: tab "Ví của tôi" — thêm ví (VD: Vietcombank, MoMo), sửa, ẩn, xóa; bấm **Chuyển ví** → chọn ví nguồn/ví nhận/số tiền → kiểm tra số dư hai ví đổi đúng, tổng tài sản không đổi, không xuất hiện trong Giao dịch thu/chi; lịch sử chuyển ví có nút Hoàn tác. Tab "Ngân sách" — thêm ngân sách danh mục, tiến độ, ngưỡng 80/90/100%.
4. **Giao dịch**: thêm khoản chi → chọn danh mục + **ví**; lọc theo **ví**/danh mục/thời gian; xóa (modal xác nhận); nguồn "Trợ lý AI" nếu tạo qua AI.
5. **Trợ lý AI**: hỏi "Số dư các ví của tôi?" → trả lời bằng số liệu thật; nhập "Thêm giao dịch ăn sáng 30k tiền mặt hôm nay" → hiện bản xem trước + nút **Xác nhận thực hiện / Hủy**; nhập thiếu (VD "Thêm giao dịch ăn trưa") → AI hỏi lại số tiền/danh mục; "Chuyển tiền từ Tiền mặt sang Ví điện tử 100k" → xem trước rồi xác nhận; đổi phong cách ở Cài đặt → giọng điệu thay đổi; tắt Ollama → chatbot trả lời fallback bằng bảng số liệu, không treo.
6. **Kế hoạch bữa ăn**: đầu trang hiển thị ngân sách Ăn uống còn lại & mức/ngày; tạo thực đơn 7 ngày (để trống ngân sách → tự lấy ngân sách Ăn uống còn lại); nếu nhập mức cao hơn phần còn lại → cảnh báo rõ ràng; bấm "Tạo danh sách đi chợ".
7. **Quỹ tiết kiệm**: góp/rút tiền (có thể chọn ví nguồn → chuyển sang ví tiết kiệm), tiến độ, "AI đề xuất kế hoạch tiết kiệm".
8. **Quét hóa đơn** (tiện ích): tải ảnh hóa đơn → kiểm tra dữ liệu trích xuất → sửa nếu cần → **Xác nhận** → giao dịch mới xuất hiện ở trang Giao dịch với nguồn "OCR" (gắn ví mặc định).
9. **Thực phẩm & món ăn** (menu tài khoản): thêm thực phẩm + giá, thêm món ăn gắn nguyên liệu → chi phí món tự tính.
10. **Cảnh báo** (menu tài khoản): xem, đánh dấu đã đọc, xóa.
11. **Cài đặt**: cập nhật hồ sơ, đổi mật khẩu, đổi phong cách AI, dark mode, thêm danh mục tùy chỉnh.

## 9. Chạy bằng Docker Compose

```bash
cp .env.example .env          # đổi SECRET_KEY, POSTGRES_PASSWORD
docker compose up -d --build
# lần đầu: tải model vào container Ollama
docker exec -it smartspend-ollama ollama pull qwen3:4b
docker exec -it smartspend-ollama ollama pull bge-m3
# seed dữ liệu demo
docker exec -it smartspend-backend python -m seed.seed_demo
```

- Backend: http://localhost:8000/docs
- Frontend (nginx phục vụ `frontend/dist`): http://localhost:5173
- PostgreSQL: localhost:5432 · Qdrant: localhost:6333 · Ollama: localhost:11434

> Lưu ý: service `frontend` mount `frontend/dist` đã build sẵn (`cd frontend && npm run build`). Nếu muốn nginx tự build, dùng Dockerfile multi-stage ở trên.

## 10. Biến môi trường chính

Xem đầy đủ trong `backend/.env.example`:

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `DATABASE_URL` | Chuỗi kết nối SQLAlchemy | SQLite `backend/smartspend.db` |
| `SECRET_KEY` | Khóa ký JWT (bắt buộc đổi khi deploy) | dev-only |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Thời hạn token | 1440 |
| `CORS_ORIGINS` | Danh sách origin cho phép | localhost:5173 |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` / `OLLAMA_EMBED_MODEL` | Ollama | 127.0.0.1:11434 / qwen3:4b / bge-m3 |
| `QDRANT_URL` / `QDRANT_COLLECTION` / `RAG_ENABLED` | Qdrant RAG | 127.0.0.1:6333 / smartspend_knowledge / true |
| `OCR_ENGINE` | auto/paddle/tesseract/none | auto |
| `MAX_UPLOAD_SIZE_MB` | Giới hạn ảnh hóa đơn | 8 |
| `AUTO_CREATE_TABLES` | Tự tạo bảng khi khởi động | true với SQLite, false với PostgreSQL |
| `LARGE_TRANSACTION_FACTOR`, `LARGE_TRANSACTION_MIN`, `CATEGORY_SPIKE_PERCENT`, `SHOPPING_FREQUENCY_INCREASE` | Ngưỡng cảnh báo | 3×, 500.000đ, 40%, 50% |

## 11. Bảo mật

- Mật khẩu hash bằng bcrypt (không lưu plaintext).
- JWT HS256, hết hạn theo cấu hình; trả 401 cho token sai/hết hạn.
- **Mọi truy vấn đều lọc theo `user_id`**; truy cập bản ghi người khác trả 404 (không lộ tồn tại). Có test phân quyền cho giao dịch, **ví, chuyển ví**, ngân sách, mục tiêu, cảnh báo, hội thoại, **hành động AI**, thực đơn, danh sách đi chợ, hóa đơn.
- **Kiểm tra quyền sở hữu ví** trước khi tạo giao dịch/chuyển tiền; kiểm tra danh mục thuộc user và đúng loại giao dịch.
- Chuyển ví kiểm tra số dư hiện tại của ví nguồn (Decimal) và được ghi trong một transaction DB; chống chuyển cùng ví, chống chuyển giữa ví người khác.
- Trợ lý AI **không ghi dữ liệu trước khi người dùng xác nhận**; mỗi hành động có bản ghi `ai_actions` (trạng thái, payload, kết quả) để kiểm toán; hành động đã xác nhận không thể xác nhận lại (409).
- Validate upload: chỉ JPG/PNG/WEBP/BMP cho hóa đơn, JPG/PNG/WEBP cho avatar; giới hạn dung lượng; kiểm tra ảnh đọc được bằng OpenCV.
- Không trả stack trace/lỗi nội bộ ra client (exception handler chung trả thông báo thân thiện).
- Không hardcode secret; `.env` nằm trong `.gitignore`.
- Không tự lưu giao dịch từ hóa đơn trước khi người dùng xác nhận; chống xác nhận trùng (409).

## 12. Cấu trúc thư mục

```
qlchitieu/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                # FastAPI app, exception handlers, static /uploads
│  │  ├─ api/v1/endpoints/      # auth, users, wallets (+/transfers), transactions, budgets, reports, ai,
│  │  │                         # food_products, recipes, meal_plans, receipts (kèm shopping-lists)
│  │  ├─ core/                  # config.py, security.py, deps.py, logging.py
│  │  ├─ db/                    # base.py, session.py
│  │  ├─ models/                # user, finance (Wallet, Transaction, Transfer, Budget, SavingsGoal), receipt, food, meal, chatbot (AIAction)
│  │  ├─ schemas/               # Pydantic (wallet.py, finance.py, more.py, ...)
│  │  ├─ services/              # wallet.py, finance.py, savings.py, food.py, meal.py, receipt.py
│  │  ├─ repositories/          # (dành cho truy vấn phức tạp – hiện service truy vấn trực tiếp ORM)
│  │  ├─ ai/                    # ollama_client.py, prompts.py, finance_context.py, assistant.py
│  │  ├─ rag/                   # qdrant_rest.py, service.py
│  │  ├─ ocr/                   # preprocess.py (OpenCV), engine.py (PaddleOCR), extractor.py (Qwen)
│  │  └─ utils/
│  ├─ alembic/                  # env.py, versions/ (initial + multi-wallet/transfers/ai_actions)
│  ├─ seed/                     # seed_demo.py, foods_sample.csv
│  ├─ tests/                    # conftest.py, test_finance_unit.py, test_api_integration.py, test_ai_meal.py, test_wallets_ai_assistant.py
│  ├─ alembic.ini, requirements.txt, .env.example
├─ frontend/
│  ├─ src/
│  │  ├─ components/            # (các component dùng chung)
│  │  ├─ layouts/MainLayout.tsx
│  │  ├─ pages/                 # 12 trang module + trang Ví & Ngân sách (BudgetsPage)
│  │  ├─ services/              # http.ts, api.ts
│  │  ├─ hooks/                 # useApi.ts
│  │  ├─ context/               # AuthContext, AlertsContext
│  │  ├─ types/index.ts
│  │  └─ utils/format.ts
│  ├─ package.json, vite.config.ts, tsconfig*.json, .env.example
├─ scripts/                     # smoke_test.py, serve_frontend.py
├─ docs/                        # ARCHITECTURE.md, DATABASE.md, API.md, REPORT.md, HUONG_DAN_CAI_DAT.md
├─ docker/nginx.conf
├─ Dockerfile, docker-compose.yml, .env.example, .gitignore, .dockerignore
├─ README.md
└─ MASTER PROMPT.docx           # đề bài gốc
```

## 13. Các phần còn thiếu / hạn chế đã biết

- **Crawler giá tự động**: chưa triển khai (dùng CSV/nhập tay để tuân thủ quy định website). Có thể bổ sung script gọi API được phép.
- **Hình ảnh món ăn**: trường `image_url` đã có; dữ liệu seed để trống (không có ảnh thật trong repo). Giao diện hiển thị tên món thay ảnh nếu trống.
- **Dinh dưỡng món ăn**: chỉ nhập tay/seed, không tự tính từ nguyên liệu.
- **Streaming câu trả lời AI**: hiện trả về một lần (không stream token) do Qwen3:4B chạy CPU chậm.
- **Token refresh**: chỉ có access token (JWT), chưa có refresh token/rotation.
- **Phân quyền admin**: chưa có vai trò admin riêng; danh mục mặc định (`user_id NULL`) chỉ đọc.
- **Docker Compose**: chưa chạy thử trong môi trường này vì Docker daemon không khả dụng; cấu hình theo tài liệu chính thức.
- **Qdrant client SDK**: không cài được trong môi trường sandbox hiện tại (thiếu quyền ghi file), nên RAG dùng REST API thuần (`httpx`) – không cần SDK; đã test nhánh fallback local, nhánh Qdrant cần kiểm chứng khi có Qdrant chạy.
- **AI local**: Qwen3:4B chạy CPU mất ~40–90 giây/câu trả lời đầu tiên; đã bật `think:false` + JSON constraint để giảm thời gian.

## 14. Tài liệu thêm

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) – kiến trúc, luồng dữ liệu, sơ đồ thư mục
- [docs/DATABASE.md](docs/DATABASE.md) – ERD (Mermaid), từng bảng, PK/FK, kiểu dữ liệu, quy tắc quan hệ
- [docs/API.md](docs/API.md) – danh sách endpoint, ví dụ request/response
- [docs/REPORT.md](docs/REPORT.md) – báo cáo từng giai đoạn, file đã tạo, phần còn thiếu
- [docs/HUONG_DAN_CAI_DAT.md](docs/HUONG_DAN_CAI_DAT.md) – hướng dẫn cài đặt chi tiết từng bước
