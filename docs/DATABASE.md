# Thiết kế cơ sở dữ liệu SmartSpend AI

SmartSpend AI dùng **PostgreSQL** làm database chính (lưu dữ liệu có cấu trúc) và **Qdrant** làm vector database cho RAG (mô tả món ăn, kiến thức dinh dưỡng). Tài liệu này mô tả schema PostgreSQL; migration nằm ở `backend/alembic/versions/`:
- `262db08d0b87_initial_schema.py` – 19 bảng ban đầu.
- `2fef9670f8fb_multi_wallet_transfers_integrated_.py` – bổ sung `wallets`, `transfers`, `ai_actions`, `transactions.wallet_id/status`, `budgets.period_type/start_date/end_date` + di trú dữ liệu (tạo ví "Tiền mặt" cho user hiện có và gán giao dịch cũ vào ví).

## 1. Sơ đồ quan hệ (ERD)

```mermaid
erDiagram
    USERS ||--|| USER_SETTINGS : has
    USERS ||--o{ WALLETS : owns
    USERS ||--o{ CATEGORIES : owns
    USERS ||--o{ TRANSACTIONS : has
    USERS ||--o{ TRANSFERS : makes
    USERS ||--o{ BUDGETS : sets
    USERS ||--o{ SAVINGS_GOALS : creates
    USERS ||--o{ RECEIPTS : uploads
    USERS ||--o{ CHATBOT_CONVERSATIONS : opens
    USERS ||--o{ ALERTS : receives
    USERS ||--o{ MEAL_PLANS : plans
    USERS ||--o{ SHOPPING_LISTS : owns

    WALLETS ||--o{ TRANSACTIONS : contains
    WALLETS ||--o{ TRANSFERS : "source/destination"
    CATEGORIES ||--o{ TRANSACTIONS : classifies
    CATEGORIES ||--o{ BUDGETS : applies_to
    RECEIPTS ||--o{ RECEIPT_ITEMS : contains
    RECEIPTS ||--o{ TRANSACTIONS : creates
    FOOD_PRODUCTS ||--o{ FOOD_PRICES : has_prices
    FOOD_PRODUCTS ||--o{ RECIPE_INGREDIENTS : used_in
    FOOD_PRODUCTS ||--o{ SHOPPING_LIST_ITEMS : referenced_by
    RECIPES ||--o{ RECIPE_INGREDIENTS : has
    RECIPES ||--o{ MEAL_PLAN_ITEMS : selected_for
    MEAL_PLANS ||--o{ MEAL_PLAN_ITEMS : contains
    MEAL_PLANS ||--o{ SHOPPING_LISTS : generates
    SHOPPING_LISTS ||--o{ SHOPPING_LIST_ITEMS : contains
    CHATBOT_CONVERSATIONS ||--o{ CHATBOT_MESSAGES : has
    CHATBOT_CONVERSATIONS ||--o{ AI_ACTIONS : proposes

    USERS {
      string id PK "UUID (36)"
      string email UK "unique, indexed"
      string password_hash "bcrypt"
      string full_name
      string avatar_url
      bool is_active
      datetime created_at
      datetime updated_at
    }
    USER_SETTINGS {
      string id PK
      string user_id FK "unique → users.id"
      numeric monthly_income "15,2"
      numeric savings_target "15,2"
      numeric savings_rate "5,2 (%)"
      string ai_persona "gentle|direct|strict"
      numeric daily_food_budget "15,2"
      numeric weekly_food_budget "15,2"
      int people_count
      string dietary_goal
      int max_cook_minutes
      text preferred_foods "JSON list"
      text disliked_foods "JSON list"
      string theme "light|dark"
    }
    WALLETS {
      string id PK
      string user_id FK "CASCADE"
      string name "unique theo user (logic service)"
      string wallet_type "cash|bank|ewallet|savings|custom"
      numeric initial_balance "15,2"
      bool is_active "ẩn/ngừng sử dụng khi false"
      datetime created_at
      datetime updated_at
    }
    CATEGORIES {
      string id PK
      string user_id FK "nullable: NULL = mặc định hệ thống"
      string name
      string type "income|expense"
      string icon
      string color
      bool is_default
    }
    TRANSACTIONS {
      string id PK
      string user_id FK
      string wallet_id FK "nullable → wallets.id SET NULL"
      string category_id FK "RESTRICT"
      string name
      numeric amount "15,2"
      string type "income|expense"
      date transaction_date
      text note
      string source "manual|ocr|recurring|ai"
      string status "posted|void"
      string receipt_id FK "nullable → receipts.id SET NULL"
    }
    TRANSFERS {
      string id PK
      string user_id FK
      string source_wallet_id FK "RESTRICT"
      string destination_wallet_id FK "RESTRICT"
      numeric amount "15,2"
      date transfer_date
      text note
      string status "completed|reversed"
      datetime created_at
      datetime updated_at
    }
    BUDGETS {
      string id PK
      string user_id FK
      string category_id FK "nullable = tổng ngân sách"
      date month "ngày đầu tháng của kỳ"
      numeric amount "15,2"
      string period_type "monthly|custom"
      date start_date "nullable"
      date end_date "nullable"
    }
    SAVINGS_GOALS {
      string id PK
      string user_id FK
      string name
      numeric target_amount "15,2"
      numeric current_amount "15,2"
      date deadline "nullable"
      text note
    }
    RECEIPTS {
      string id PK
      string user_id FK
      string store_name
      date purchase_date "nullable"
      numeric total_amount "15,2 nullable"
      string image_path
      text raw_text
      string ocr_engine
      string status "pending|confirmed|discarded"
      string file_hash "sha256, chống trùng"
      text warnings "JSON list"
    }
    RECEIPT_ITEMS {
      string id PK
      string receipt_id FK "CASCADE"
      string name
      numeric quantity "10,2"
      string unit
      numeric unit_price "15,2"
      numeric total_price "15,2"
    }
    FOOD_PRODUCTS {
      string id PK
      string name "indexed"
      string unit
      string category
      numeric calories "10,2 /100g"
      numeric protein
      numeric fat
      numeric carbs
      text description
    }
    FOOD_PRICES {
      string id PK
      string product_id FK "CASCADE"
      numeric price "15,2 / đơn vị sản phẩm"
      string source
      string source_url
      bool is_estimated
      datetime updated_at "indexed cùng product_id"
    }
    RECIPES {
      string id PK
      string name
      text description
      string image_url
      string meal_type "breakfast|lunch|dinner|snack"
      int cook_minutes
      int servings
      text instructions "JSON list"
      numeric calories/protein/fat/carbs
      text tags "JSON list"
      bool is_active
    }
    RECIPE_INGREDIENTS {
      string id PK
      string recipe_id FK "CASCADE"
      string product_id FK "nullable → food_products SET NULL"
      string name
      numeric quantity "10,2"
      string unit
      string note
    }
    MEAL_PLANS {
      string id PK
      string user_id FK
      string title
      date start_date
      int days
      int people_count
      numeric budget "15,2 nullable"
      numeric estimated_cost "15,2"
      string status "draft|active|archived"
      text notes "JSON metadata"
    }
    MEAL_PLAN_ITEMS {
      string id PK
      string meal_plan_id FK "CASCADE"
      date day_date
      string meal_type
      string recipe_id FK "nullable SET NULL"
      string custom_name
      int servings
      numeric estimated_cost "15,2"
      text notes
    }
    SHOPPING_LISTS {
      string id PK
      string user_id FK
      string meal_plan_id FK "nullable SET NULL"
      string title
      string status "active|done"
      numeric estimated_total "15,2"
    }
    SHOPPING_LIST_ITEMS {
      string id PK
      string shopping_list_id FK "CASCADE"
      string product_id FK "nullable SET NULL"
      string name
      numeric quantity "10,2"
      string unit
      numeric estimated_price "15,2"
      bool price_is_estimated
      bool is_checked
      string note
    }
    CHATBOT_CONVERSATIONS {
      string id PK
      string user_id FK
      string title
      datetime created_at
      datetime updated_at
    }
    CHATBOT_MESSAGES {
      string id PK
      string conversation_id FK "CASCADE"
      string role "user|assistant|system"
      text content
      text sources "JSON list nguồn RAG"
      datetime created_at
    }
    AI_ACTIONS {
      string id PK
      string user_id FK
      string conversation_id FK "CASCADE"
      string action_type "create_transaction|create_transfer|create_budget|create_goal|create_meal_plan"
      text payload_json
      text preview
      string status "pending|awaiting_info|confirmed|cancelled|failed"
      text question
      text result_json
      datetime created_at
      datetime updated_at
    }
    ALERTS {
      string id PK
      string user_id FK
      string type
      string severity "info|warning|danger"
      string title
      text message
      bool is_read
      string dedup_key "unique theo user+key để tránh trùng"
      text metadata_json
    }
```

## 2. Nhóm bảng nghiệp vụ

| Nhóm | Bảng |
|---|---|
| Người dùng | `users`, `user_settings` |
| Ví & tài chính | `wallets`, `transfers`, `categories`, `transactions`, `budgets`, `savings_goals` |
| Hóa đơn | `receipts`, `receipt_items` |
| Thực phẩm | `food_products`, `food_prices`, `recipes`, `recipe_ingredients` |
| Thực đơn | `meal_plans`, `meal_plan_items`, `shopping_lists`, `shopping_list_items` |
| AI | `chatbot_conversations`, `chatbot_messages`, `ai_actions`, `alerts` |

## 3. Quy tắc thiết kế

- **Multi-wallet**: mỗi user có nhiều ví; `transactions.wallet_id` gắn giao dịch vào ví; khi đăng ký mới hệ thống tạo sẵn 4 ví mặc định (Tiền mặt, Tài khoản ngân hàng, Ví điện tử, Ví tiết kiệm). Ví đã có giao dịch/chuyển tiền chỉ được ẩn (`is_active=false`), không xóa cứng.
- **Số dư ví** không lưu cột tĩnh mà được backend tính: `initial_balance + Σ(income posted) + Σ(transfers completed vào) − Σ(expense posted) − Σ(transfers completed ra)`. Khi hoàn tác chuyển ví, bản ghi gốc chuyển sang `reversed` (vẫn tính, giữ vết kiểm toán) và một bản ghi đảo chiều được tạo để số dư quay về.
- **Chuyển ví** lưu một bản ghi `transfers` có đủ ví nguồn + ví đích (`transfer_group_id` không cần vì bản ghi đã chứa cả hai đầu); **không** tạo giao dịch thu/chi nên tổng thu/chi và tổng tài sản không đổi.
- **Ngân sách tích hợp**: một bảng `budgets` duy nhất cho mọi danh mục, gồm cả "Ăn uống". Không có bảng/ngân sách ăn uống riêng. Kế hoạch bữa ăn đọc hạn mức còn lại của danh mục Ăn uống qua `food_budget_state` (backend tính).
- **Khóa chính**: `String(36)` UUID (sinh bằng `uuid4` trong Python; portable giữa PostgreSQL và SQLite).
- **Khóa ngoại**: `CASCADE` cho dữ liệu con thuộc user; `SET NULL` cho tham chiếu mềm; `RESTRICT` cho ví/category đang dùng.
- **Tiền tệ**: `NUMERIC(15,2)` – **không dùng float**; backend dùng `Decimal` với `quantize(0.01, ROUND_HALF_UP)`.
- **Thời gian**: `DateTime(timezone=True)`, mặc định UTC, `updated_at` tự cập nhật.
- **Index**: `users.email` (unique), `wallets(user_id, is_active)`, `transactions(user_id, transaction_date)`, `transactions(user_id, type)`, `transactions(user_id, category_id)`, `transactions(user_id, wallet_id)`, `transfers(user_id, transfer_date)`, `transfers(source_wallet_id)`, `transfers(destination_wallet_id)`, `budgets(user_id, month)`, `alerts(user_id, is_read)`, `receipts(user_id, file_hash)`, `food_prices(product_id, updated_at)`, `chatbot_messages(conversation_id, created_at)`, `meal_plan_items(meal_plan_id, day_date)`, `ai_actions(user_id, status)`.
- **Unique constraints**: `categories(user_id, name, type)`; `user_settings.user_id`. Chặn trùng ngân sách `(user_id, category_id, month)` được thực hiện ở service để hỗ trợ thêm ngân sách theo kỳ tùy chỉnh.
- **Phân tách theo user**: mọi bảng người dùng có `user_id`; `categories.user_id` cho phép `NULL` cho danh mục mặc định dùng chung (chỉ đọc).
- **JSON trong cột text**: `warnings`, `sources`, `preferred_foods`, `instructions`, `tags`, `notes` (meal_plan), `ai_actions.payload_json/result_json` lưu JSON string để portable. Có thể chuyển sang `JSONB` trên PostgreSQL nếu cần truy vấn sâu.
- **Dữ liệu dẫn xuất** (`spent`, `percent`, `remaining`, `balance` của ví, `monthly_required`, `estimated_cost`, `estimated_total`) được tính trong backend/service; một số giá trị snapshot được lưu lại để tra cứu nhanh.

## 4. Dữ liệu mẫu

`backend/seed/seed_demo.py` tạo:

- Tài khoản `demo@smartspend.vn / Demo@12345` + `user_settings`.
- 10 danh mục mặc định + **4 ví mặc định** cho mỗi user mới (hàm `seed_default_categories` / `seed_default_wallets` gọi khi đăng ký).
- 24 thực phẩm với giá tham khảo (đánh dấu `is_estimated=true`), 14 món ăn kèm nguyên liệu.
- 24 giao dịch 2 tháng **phân bổ cho nhiều ví**, 13 ngân sách, 2 mục tiêu tiết kiệm, **1 chuyển ví demo** (Tài khoản ngân hàng → Ví điện tử 500.000 đ), cảnh báo sinh tự động.
- Số dư ban đầu các ví demo được đặt để minh họa (Tiền mặt 3.000.000 đ, Ngân hàng 5.000.000 đ, Điện tử 500.000 đ, Tiết kiệm 10.000.000 đ).

## 5. Migration Alembic

```bash
cd backend
alembic upgrade head          # tạo/nâng cấp toàn bộ bảng (đã test trên SQLite mới + DB demo cũ)
alembic downgrade 262db08d0b87
alembic revision --autogenerate -m "mô tả thay đổi"
```

- `alembic/env.py` đọc `settings.DATABASE_URL` từ `.env`; `render_as_batch=True` cho SQLite.
- Migration `2fef9670f8fb` có phần di trú dữ liệu: tạo ví "Tiền mặt" cho mỗi user hiện có và gán `transactions.wallet_id` cho giao dịch cũ để **không mất dữ liệu**.
- Với SQLite dev: có thể bỏ qua Alembic (`AUTO_CREATE_TABLES=true`).

## 6. Qdrant (RAG)

- Collection: `smartspend_knowledge` (đổi qua `QDRANT_COLLECTION`).
- Vector: 1024 chiều (bge-m3), distance Cosine.
- Point id: UUID5 ổn định theo `kind:ident` (`recipe:{id}`, `product:{id}`, `knowledge:{key}`).
- Payload: `kind`, `name`, `recipe_id`/`product_id`, `meal_type`, `estimated_cost`, `cost_is_estimated`, `cook_minutes`, `text`.
- Nguồn tài liệu: `app/rag/service.py::build_documents` (món ăn, thực phẩm + giá, 4 ghi chú kiến thức).
- Fallback: `LocalVectorStore` (cosine trong bộ nhớ, lưu `backend/rag_local_vectors.json`) khi Qdrant không khả dụng.

## 7. Lưu ý vận hành

- PostgreSQL: dùng connection pool mặc định của SQLAlchemy (`pool_pre_ping=True`).
- SQLite: bật `PRAGMA foreign_keys=ON` mỗi kết nối (đã cấu hình trong `app/db/session.py`).
- Khi nâng cấp schema production: luôn tạo migration mới thay vì xóa DB; chạy `alembic upgrade head` trước khi khởi động backend (Dockerfile đã làm việc này).
- `ai_actions` là nhật ký đề xuất/ xác nhận của Trợ lý AI — giữ lại để kiểm toán các thao tác ghi do AI đề xuất.
