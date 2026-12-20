# Kiến trúc hệ thống SmartSpend AI

> **Cập nhật theo `promt.txt`:** Dashboard-first · Multi-wallet · AI Assistant có xác nhận · Meal Planning tích hợp ngân sách chung. Phần dưới đây mô tả kiến trúc hiện tại (v2); các mục đánh dấu **[v2]** là phần bổ sung so với bản đầu.

## 0. Quyết định sản phẩm đã chốt

1. Trang mặc định sau đăng nhập: **Tổng quan (Dashboard)**.
2. Phạm vi: tài chính cá nhân (không có ví gia đình/chia sẻ nhiều người).
3. **Multi-wallet**: một người dùng, nhiều ví cá nhân.
4. Kế hoạch bữa ăn giữ nguyên và **tích hợp vào ngân sách tài chính chung**.
5. **Không có hệ thống ngân sách ăn uống riêng** — chi ăn uống tính vào danh mục chi tiêu "Ăn uống" trong `budgets`.
6. **Trợ lý AI** là tính năng chính, hỗ trợ hội thoại tự nhiên và điều khiển chức năng có xác nhận.

## 1. Tổng quan

SmartSpend AI là ứng dụng web full-stack gồm:

- **Frontend**: React 18 + TypeScript + Vite + Ant Design 5 + Recharts + React Router 6 + React Hook Form/Zod + Axios.
- **Backend**: Python FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 + JWT (PyJWT) + bcrypt.
- **Database**: PostgreSQL (chính, có migration Alembic). SQLite được hỗ trợ cho dev/test.
- **AI**: Ollama local chạy `qwen3:4b` (chat + chuẩn hóa OCR) và `bge-m3` (embedding).
- **Vector DB**: Qdrant cho RAG (fallback vector store cục bộ khi Qdrant không chạy).
- **OCR**: OpenCV (tiền xử lý ảnh) → PaddleOCR qua `rapidocr-onnxruntime` (hoặc Tesseract) → Qwen trích xuất JSON.

Nguyên tắc chính:

1. **Backend là nguồn sự thật cho số liệu**: mọi phép tính tiền tệ dùng `Decimal` ở `app/services/{wallet,finance,food,meal,receipt,savings}.py`. AI chỉ nhận ngữ cảnh đã tính sẵn và diễn giải/đề xuất.
2. **Cô lập dữ liệu theo user**: mọi truy vấn lọc `user_id`; trả 404 khi truy cập bản ghi người khác. Ví được kiểm tra quyền sở hữu trước khi tạo giao dịch/chuyển tiền.
3. **Không có chức năng giả**: mỗi nút trên giao diện gọi API thật; khi dịch vụ ngoài (Ollama/Qdrant/OCR) không sẵn sàng, hệ thống có fallback rõ ràng và thông báo trạng thái.
4. **[v2] Ghi dữ liệu qua AI phải có xác nhận**: `AIAction` lưu bản xem trước; chỉ thực thi khi gọi confirm; có nhật ký trạng thái/kết quả để kiểm toán.
5. **[v2] Chuyển ví không phải thu/chi**: `transfers` tách khỏi `transactions`; tổng thu/chi và tổng tài sản không đổi.

## 2. Sơ đồ thành phần

```mermaid
flowchart LR
  subgraph Browser["Trình duyệt"]
    UI["React SPA<br/>Ant Design + Recharts<br/>Menu: Tổng quan · Trợ lý AI · Giao dịch · Ví & Ngân sách · Quỹ tiết kiệm · Kế hoạch bữa ăn · Báo cáo"]
  end
  subgraph BE["FastAPI backend"]
    API["app/api/v1/endpoints"]
    SVC["app/services<br/>wallet · finance · savings · food · meal · receipt"]
    AI["app/ai<br/>ollama_client · prompts · finance_context · assistant"]
    RAG["app/rag<br/>qdrant_rest · service"]
    OCR["app/ocr<br/>preprocess · engine · extractor"]
    ORM["SQLAlchemy models"]
  end
  DB[("PostgreSQL<br/>wallets · transactions · transfers · budgets · ai_actions")]
  OL["Ollama<br/>qwen3:4b · bge-m3"]
  QD[("Qdrant")]
  UI -- "REST /api (JWT)" --> API
  API --> SVC
  API --> AI
  API --> RAG
  API --> OCR
  SVC --> ORM --> DB
  AI -- "HTTP /api/chat /api/embed" --> OL
  RAG -- "REST /collections/..." --> QD
  RAG -- "embedding" --> OL
  OCR -- "chat JSON" --> OL
  OCR --> SVC
```

## 3. Sơ đồ thư mục

```
qlchitieu/
├─ backend/
│  ├─ app/
│  │  ├─ __init__.py
│  │  ├─ main.py                     # FastAPI app, CORS, exception handlers, /uploads, /api/health
│  │  ├─ api/
│  │  │  ├─ __init__.py
│  │  │  └─ v1/
│  │  │     ├─ router.py             # gom các router
│  │  │     └─ endpoints/
│  │  │        ├─ auth.py            # /api/auth/*
│  │  │        ├─ users.py           # /api/users/me*, /api/categories*
│  │  │        ├─ wallets.py         # /api/wallets*, /api/transfers*  [v2]
│  │  │        ├─ transactions.py    # /api/transactions* (lọc theo ví) [v2]
│  │  │        ├─ budgets.py         # /api/budgets* (+ /food-budget) [v2]
│  │  │        ├─ reports.py         # /api/dashboard, /api/reports, /api/savings-goals (+contribute/withdraw), /api/alerts
│  │  │        ├─ ai.py              # /api/ai/chat, /actions/{id}/confirm|cancel, /conversations, /personas, /status, /rag/* [v2]
│  │  │        ├─ food_products.py   # /api/food-products* (+ /import-csv, /prices)
│  │  │        ├─ recipes.py         # /api/recipes*
│  │  │        ├─ meal_plans.py      # /api/ai/meal-plans* (dùng ngân sách Ăn uống) [v2]
│  │  │        └─ receipts.py        # /api/receipts*, /api/shopping-lists*
│  │  ├─ core/
│  │  │  ├─ config.py                # Settings đọc .env
│  │  │  ├─ security.py              # bcrypt, JWT
│  │  │  ├─ deps.py                  # get_current_user, get_owned_or_404
│  │  │  └─ logging.py
│  │  ├─ db/
│  │  │  ├─ base.py                  # DeclarativeBase
│  │  │  └─ session.py               # engine, SessionLocal, get_db
│  │  ├─ models/
│  │  │  ├─ user.py                  # User, UserSettings, Category
│  │  │  ├─ finance.py               # Wallet, Transaction, Transfer, Budget, SavingsGoal  [v2]
│  │  │  ├─ receipt.py               # Receipt, ReceiptItem
│  │  │  ├─ food.py                  # FoodProduct, FoodPrice, Recipe, RecipeIngredient
│  │  │  ├─ meal.py                  # MealPlan, MealPlanItem, ShoppingList, ShoppingListItem
│  │  │  └─ chatbot.py               # ChatbotConversation, ChatbotMessage, AIAction, Alert  [v2]
│  │  ├─ schemas/                    # common.py, user.py, finance.py, wallet.py [v2], more.py
│  │  ├─ repositories/               # (dự phòng cho truy vấn phức tạp)
│  │  ├─ services/
│  │  │  ├─ wallet.py                # số dư ví, chuyển ví, ví mặc định  [v2]
│  │  │  ├─ finance.py               # ngân sách (kể cả food_budget_state), dashboard, báo cáo, cảnh báo
│  │  │  ├─ savings.py               # góp/rút quỹ gắn ví  [v2]
│  │  │  ├─ food.py                  # giá, chi phí món, gộp nguyên liệu, shopping list
│  │  │  ├─ meal.py                  # thuật toán xếp thực đơn, cảnh báo ngân sách
│  │  │  └─ receipt.py               # upload → OCR → lưu nháp → xác nhận
│  │  ├─ ai/
│  │  │  ├─ ollama_client.py         # chat / embed / health / stream (httpx)
│  │  │  ├─ prompts.py               # 3 phong cách + quy tắc bắt buộc
│  │  │  ├─ finance_context.py       # ngữ cảnh tài chính thật (có ví, ngân sách ăn uống)
│  │  │  └─ assistant.py             # nhận diện ý định, trích xuất, kiểm tra, xem trước, thực thi  [v2]
│  │  ├─ rag/
│  │  │  ├─ qdrant_rest.py           # client REST tối giản + LocalVectorStore fallback
│  │  │  └─ service.py               # build_documents, reindex, retrieve
│  │  ├─ ocr/
│  │  │  ├─ preprocess.py            # OpenCV: crop, xoay, CLAHE, làm phẳng nền, đo độ mờ
│  │  │  ├─ engine.py                # PaddleOCR (RapidOCR) / Tesseract
│  │  │  └─ extractor.py             # Qwen JSON + parser dự phòng + kiểm tra tổng tiền
│  │  └─ utils/
│  ├─ alembic/
│  │  ├─ env.py
│  │  ├─ script.py.mako
│  │  └─ versions/
│  │     ├─ 262db08d0b87_initial_schema.py
│  │     └─ 2fef9670f8fb_multi_wallet_transfers_integrated_.py  [v2]
│  ├─ seed/
│  │  ├─ seed_demo.py
│  │  └─ foods_sample.csv
│  ├─ tests/
│  │  ├─ conftest.py
│  │  ├─ test_finance_unit.py
│  │  ├─ test_api_integration.py
│  │  ├─ test_ai_meal.py
│  │  └─ test_wallets_ai_assistant.py  [v2]
│  ├─ uploads/                       # ảnh hóa đơn & avatar (runtime)
│  ├─ alembic.ini
│  ├─ requirements.txt
│  └─ .env.example
├─ frontend/
│  ├─ src/
│  │  ├─ main.tsx
│  │  ├─ App.tsx                     # router + ProtectedLayout (mặc định "/" = Dashboard)
│  │  ├─ styles.css
│  │  ├─ components/
│  │  ├─ layouts/MainLayout.tsx      # menu mới (chính + tiện ích), Sider + Header + PageHeader
│  │  ├─ pages/
│  │  │  ├─ LoginPage.tsx / RegisterPage.tsx
│  │  │  ├─ DashboardPage.tsx        # ví, quỹ tiết kiệm, ngân sách ăn uống, lối tắt Trợ lý AI  [v2]
│  │  │  ├─ TransactionsPage.tsx     # chọn/lọc ví, nguồn "Trợ lý AI"  [v2]
│  │  │  ├─ BudgetsPage.tsx          # "Ví & Ngân sách": tab Ví + Chuyển ví + tab Ngân sách  [v2]
│  │  │  ├─ ReportsPage.tsx
│  │  │  ├─ SavingsGoalsPage.tsx     # góp/rút quỹ  [v2]
│  │  │  ├─ AlertsPage.tsx
│  │  │  ├─ ChatbotPage.tsx          # xem trước + nút Xác nhận/Hủy, hỏi lại khi thiếu  [v2]
│  │  │  ├─ MealPlansPage.tsx        # ngân sách Ăn uống còn lại + cảnh báo vượt  [v2]
│  │  │  ├─ FoodsPage.tsx
│  │  │  ├─ ShoppingListsPage.tsx
│  │  │  ├─ ReceiptsPage.tsx
│  │  │  └─ SettingsPage.tsx
│  │  ├─ services/
│  │  │  ├─ http.ts                  # axios + interceptor JWT + thông báo lỗi
│  │  │  └─ api.ts                   # toàn bộ hàm gọi API (walletApi, transferApi, aiApi.confirmAction...)
│  │  ├─ hooks/useApi.ts
│  │  ├─ context/AuthContext.tsx     # user, settings, theme, login/logout
│  │  ├─ context/AlertsContext.tsx   # số cảnh báo chưa đọc
│  │  ├─ types/index.ts
│  │  └─ utils/format.ts
│  ├─ package.json, vite.config.ts, tsconfig.json, tsconfig.node.json, index.html
│  └─ .env.example
├─ scripts/
│  ├─ smoke_test.py                  # test end-to-end qua HTTP (đã cập nhật ví/chuyển ví/AI/ngân sách ăn uống)
│  └─ serve_frontend.py              # phục vụ dist/ + proxy /api
├─ docs/
├─ docker/nginx.conf
├─ Dockerfile
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

## 4. Luồng dữ liệu chính

### 4.1. Đăng ký / đăng nhập

1. `POST /api/auth/register` → hash mật khẩu bcrypt → tạo `User`, `UserSettings`, 10 danh mục mặc định, **4 ví mặc định** → trả JWT.
2. Frontend lưu token (`localStorage`), interceptor gắn `Authorization: Bearer`.
3. Token hết hạn/sai → 401 → frontend xóa token, chuyển `/login`.
4. Đăng nhập xong → điều hướng về `/` (Dashboard-first).

### 4.2. Ghi giao dịch và cập nhật số dư ví / ngân sách

```mermaid
sequenceDiagram
  participant U as Người dùng
  participant FE as React
  participant API as FastAPI
  participant DB as PostgreSQL
  U->>FE: Thêm khoản chi (tên, số tiền, danh mục, ví, ngày)
  FE->>API: POST /api/transactions {..., wallet_id}
  API->>DB: Kiểm tra danh mục thuộc user + đúng loại; ví thuộc user + đang hoạt động
  API->>DB: INSERT transaction (Numeric 15,2, wallet_id, status=posted)
  API->>API: generate_alerts(user) – tính lại ngân sách bằng Decimal
  API->>DB: INSERT alerts (nếu có ngưỡng mới)
  API-->>FE: 201 TransactionOut (kèm wallet_name)
  FE->>API: GET /api/dashboard
  API-->>FE: Số liệu tổng hợp + ví (số dư tính lại) + biểu đồ + ngân sách ăn uống
```

### 4.3. Chuyển tiền giữa các ví

```mermaid
sequenceDiagram
  participant U as Người dùng
  participant FE as React
  participant API as FastAPI
  participant DB as PostgreSQL
  U->>FE: Chuyển 500.000đ từ Tiền mặt sang MoMo
  FE->>API: POST /api/transfers {source, destination, amount, date}
  API->>DB: Kiểm tra 2 ví thuộc user, khác nhau, đang hoạt động
  API->>API: wallet_balance(source) bằng Decimal – đủ số dư?
  alt không đủ
    API-->>FE: 400 "Ví ... không đủ số dư"
  else hợp lệ
    API->>DB: INSERT transfer (status=completed) – MỘT bản ghi, không tạo transaction
    API-->>FE: 201 TransferOut
    FE->>API: GET /api/wallets (số dư nguồn giảm, đích tăng)
    FE->>API: GET /api/wallets/summary (tổng tài sản không đổi)
  end
```

- Số dư ví **không lưu cột tĩnh**: `wallet_balance()` tính từ `initial_balance`, `transactions` (posted), `transfers` (completed/reversed; bản ghi `reversed` vẫn tính, bản ghi đảo chiều mới được tạo khi hoàn tác).
- Hoàn tác: `POST /api/transfers/{id}/reverse` → bản ghi gốc `status=reversed` + tạo bản ghi đảo chiều `completed` → số dư về như cũ, vẫn giữ vết kiểm toán.

### 4.4. Trợ lý AI: truy vấn và điều khiển chức năng

```mermaid
flowchart TD
  A["Người dùng gửi tin nhắn"] --> B["detect_intent: thao tác ghi / truy vấn / chat"]
  B -->|thao tác ghi| C["extract_* : số tiền, ngày, danh mục, ví, tên..."]
  C --> D{"Thiếu thông tin bắt buộc?"}
  D -- Có --> E["status=awaiting_info + câu hỏi; lưu AIAction"]
  E --> F["Người dùng trả lời → gộp văn bản, trích xuất lại"]
  F --> C
  D -- Không --> G["validate_action: danh mục/ví thuộc user, số dư, đúng loại"]
  G -->|lỗi| E
  G -->|hợp lệ| H["status=pending + preview; CHƯA ghi dữ liệu tài chính"]
  H --> I{"Người dùng bấm?"}
  I -- Hủy --> J["status=cancelled"]
  I -- Xác nhận --> K["execute_action: tạo giao dịch/chuyển ví/ngân sách/mục tiêu/thực đơn thật"]
  K --> L["Ghi kết quả thật vào hội thoại; status=confirmed"]
  B -->|truy vấn / chat| M["build_finance_context (ví, ngân sách ăn uống, giao dịch...) + RAG"]
  M --> N["Ollama qwen3:4b (think:false, JSON answer)"]
  N -->|lỗi| O["Fallback: bảng số liệu do backend tính"]
```

- Nhận diện ý định bằng bộ từ khóa/ mẫu tiếng Việt (không phụ thuộc LLM để quyết định có ghi dữ liệu hay không) → đảm bảo thao tác ghi luôn qua kiểm tra & xác nhận.
- Hỗ trợ ghi: `create_transaction`, `create_transfer`, `create_budget`, `create_goal`, `create_meal_plan`.
- Hỗ trợ truy vấn: `query_wallet`, `query_budget`, `query_spending`, `query_goal`, `chat`.
- Ngữ cảnh tài chính đưa cho AI gồm: số dư từng ví + tổng tài sản, ngân sách Ăn uống (hạn mức/đã chi/còn lại/ngày còn lại/mức mỗi ngày), thu chi tháng này & tháng trước, chi theo danh mục, ngân sách, mục tiêu, 12 giao dịch gần nhất (kèm tên ví).
- Nếu Ollama không hoạt động: chatbot trả lời bằng bảng số liệu backend; thao tác ghi (intent/create) vẫn hoạt động vì không phụ thuộc LLM.

### 4.5. Gợi ý bữa ăn tích hợp ngân sách Ăn uống

1. `GET /api/budgets/food-budget` (hoặc `food_budget_state` trong service) → hạn mức, đã chi, còn lại, số ngày còn lại trong tháng, mức trung bình/ngày của **danh mục Ăn uống** trong `budgets`.
2. `POST /api/ai/meal-plans/generate` nhận ngân sách ngày/tổng, số người, nguyên liệu có sẵn, sở thích/không thích, thời gian nấu, loại bữa.
3. Nếu không truyền ngân sách và `use_food_budget=true` → lấy `remaining_per_day` làm ngân sách/ngày; tổng ngân sách phân bổ theo số ngày thực đơn trong phần còn lại của tháng.
4. Nếu người dùng nhập mức chi **vượt phần còn lại** → vẫn tạo theo yêu cầu (vì người dùng chủ động) nhưng trả `budget_warnings` rõ ràng + gợi ý điều chỉnh (không tự thay đổi ngân sách danh mục).
5. `services/meal.py::generate_plan` dựng pool món theo loại bữa, loại món không thích và thời gian nấu; tính chi phí từng món từ `food_prices`.
6. Mỗi bữa chọn món theo thứ tự ưu tiên: (AI gợi ý nếu bật) → vừa ngân sách ngày → tỷ lệ nguyên liệu sẵn có → ít dùng (tránh lặp) → sở thích → rẻ.
7. Backend lưu `meal_plans` + `meal_plan_items`, tổng chi phí, kiểm tra `≤ budget`, trả `food_budget` + `budget_warnings`.
8. `POST /api/ai/meal-plans/{id}/shopping-list` gộp nguyên liệu, gắn giá từ `food_prices`, đánh dấu `price_is_estimated` nếu thiếu giá.

### 4.6. Quét hóa đơn

```mermaid
flowchart TD
  A["Người dùng tải ảnh"] --> B["Validate: loại file, dung lượng ≤ 8MB, đọc được ảnh"]
  B --> C["OpenCV: EXIF, resize, phát hiện tờ hóa đơn, đo độ mờ, phát hiện & sửa nghiêng, CLAHE, khử nhiễu, làm phẳng nền"]
  C --> D["PaddleOCR (RapidOCR ONNX) / Tesseract → text + confidence"]
  D --> E["Qwen3 (Ollama) trích xuất JSON: cửa hàng, ngày, items, tổng"]
  E --> F{"Ollama lỗi?"}
  F -- Có --> G["Parser quy tắc dự phòng"]
  F -- Không --> H["Lưu Receipt (pending) + ReceiptItems"]
  G --> H
  H --> I["Backend kiểm tra: SL×đơn giá=thành tiền, tổng=tổng dòng, trùng ảnh (sha256), ảnh mờ"]
  I --> J["Trả JSON + warnings cho người dùng sửa"]
  J --> K["Người dùng xác nhận (POST /confirm)"]
  K --> L["Tạo Transaction source=ocr, receipt_id, wallet_id mặc định; status=confirmed"]
```

## 5. Thiết kế AI & RAG

- **Phong cách**: `ai_persona` trong `user_settings` (`gentle`/`direct`/`strict`) → `prompts.py` chọn instruction tương ứng.
- **Quy tắc bắt buộc trong system prompt**: chỉ dùng số liệu trong `[DỮ LIỆU THỰC TẾ]`, không bịa số, không tự thực hiện giao dịch, phân biệt thực tế/ước tính, trả lời tiếng Việt ngắn gọn, **trả JSON `{"answer": "..."}`** (ổn định định dạng cho Qwen3:4B chạy CPU), mọi thao tác ghi phải qua xem trước + xác nhận.
- **Ngữ cảnh tài chính** (`finance_context.py`): tháng hiện tại + tháng trước, chi theo danh mục, ngân sách đã tính, **số dư ví + tổng tài sản**, **ngân sách Ăn uống còn lại & mức/ngày**, mục tiêu tiết kiệm, 12 giao dịch gần nhất (kèm tên ví). Mọi số đã format VND.
- **RAG**:
  - Tài liệu = món ăn (mô tả, nguyên liệu, cách làm, dinh dưỡng) + thực phẩm/giá + 4 ghi chú kiến thức dinh dưỡng/tiết kiệm.
  - Embedding bằng `bge-m3` qua Ollama (`/api/embed`), vector 1024 chiều.
  - Lưu Qdrant (REST, collection `smartspend_knowledge`, cosine). Không có Qdrant → `LocalVectorStore` (cosine trong bộ nhớ, lưu `backend/rag_local_vectors.json`).
  - `POST /api/ai/rag/reindex` dựng lại chỉ mục; nếu Ollama embedding không phản hồi trả 503 kèm hướng dẫn.
- **Không có fine-tuning** – chỉ prompt engineering + RAG.

## 6. Xử lý lỗi & fallback

| Tình huống | Hành vi |
|---|---|
| Ollama không chạy / model thiếu / timeout | Chat: trả lời bằng bảng số liệu backend (`fallback=true`); OCR: parser quy tắc; UI hiển thị cảnh báo trạng thái; `GET /api/ai/status` báo chi tiết; **thao tác ghi qua Trợ lý AI vẫn hoạt động** (nhận diện/trích xuất/kiểm tra chạy ở backend, không phụ thuộc LLM) |
| Qdrant không chạy | RAG dùng local vector store; `/api/ai/status` hiển thị `qdrant_available=false`, `local_vectors` |
| OCR engine chưa cài | 503 với hướng dẫn cài đặt; không tạo receipt |
| Ảnh mờ / nghiêng / không đọc được tổng tiền / tổng không khớp / trùng ảnh | `warnings` trả về + hiển thị trong modal xác nhận; người dùng sửa trước khi xác nhận |
| Truy cập dữ liệu người khác (gồm ví, hành động AI) | 404 (không lộ tồn tại) |
| Chuyển ví vượt số dư / cùng ví / ví đã ẩn | 400 với thông báo rõ |
| Xóa ví đã có giao dịch/chuyển tiền | 409, hướng dẫn dùng ẩn ví |
| Ngân sách ăn uống chưa thiết lập | Thực đơn vẫn tạo được, `budget_warnings` nhắc thiết lập; `food_budget.has_budget=false` |
| Mức chi thực đơn vượt ngân sách Ăn uống còn lại | Tạo theo yêu cầu + `budget_warnings` nêu rõ mức vượt, đề nghị điều chỉnh; **không tự sửa ngân sách** |
| Token sai/hết hạn | 401 + frontend chuyển trang đăng nhập |
| Lỗi validate | 422 với danh sách `{field, message}` |
| Lỗi DB/hệ thống | 500 với thông báo chung, chi tiết chỉ ghi log |

## 7. Bảo mật

- Bcrypt hash mật khẩu; JWT HS256 với `SECRET_KEY` từ env.
- Ownership check ở mọi endpoint (gồm ví, chuyển ví, hành động AI; xem `tests/test_wallets_ai_assistant.py`).
- Chuyển ví kiểm tra quyền sở hữu cả hai ví + số dư ví nguồn; ghi trong một transaction DB.
- Upload: whitelist MIME + phần mở rộng + kích thước; ảnh hóa đơn lưu trong `uploads/{user_id}/`, avatar trong `uploads/avatars/`.
- Không log secret; không trả stack trace.
- CORS giới hạn theo `CORS_ORIGINS`.
- SQL injection: dùng ORM/SQLAlchemy parameterized.
- Ghi nhật ký kiểm toán: `ai_actions` (đề xuất/xác nhận/hủy/kết quả), `transfers` (hoàn tác tạo bản ghi đảo chiều), `transactions.source` (`manual|ocr|ai`).
- Rate limiting/refresh token: chưa có (xem mục "phần còn thiếu" trong README).

## 8. Kiểm thử

- `backend/tests`: **109 test pytest** (unit + integration, SQLite tạm, mock Ollama) – gồm 31 test mới cho multi-wallet/chuyển ví/ngân sách tích hợp/Trợ lý AI.
- `scripts/smoke_test.py`: kiểm tra thực tế backend + Ollama + OCR đang chạy (đăng nhập demo, dashboard có ví/quỹ/ngân sách ăn uống, CRUD ví, chuyển ví không đổi tổng tài sản, CRUD giao dịch, ngân sách, chatbot thật, AI xem trước → xác nhận → ghi giao dịch, AI hỏi lại khi thiếu, thực đơn dùng ngân sách Ăn uống + cảnh báo vượt, OCR ảnh mẫu, RAG).
- `frontend`: `npm run typecheck` (tsc) + build (esbuild/Vite).
