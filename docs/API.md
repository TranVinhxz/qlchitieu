# Tài liệu API SmartSpend AI

- Base URL (dev): `http://127.0.0.1:8000`
- OpenAPI/Swagger: `/docs` · ReDoc: `/redoc` · JSON schema: `/openapi.json`
- Xác thực: **JWT Bearer**. Gọi `POST /api/auth/login` (hoặc `/register`) → lấy `access_token` → gửi header `Authorization: Bearer <token>`.
- Định dạng lỗi chuẩn:

```json
{ "detail": "Mô tả lỗi bằng tiếng Việt" }
```

Lỗi validate (422):

```json
{
  "detail": "Dữ liệu gửi lên không hợp lệ",
  "errors": [{ "field": "amount", "message": "Input should be greater than 0" }]
}
```

Mã trạng thái thường dùng: `200` OK · `201` đã tạo · `400` dữ liệu sai logic · `401` chưa đăng nhập/token sai · `403` không có quyền · `404` không tồn tại/không thuộc user · `409` xung đột (trùng) · `413` file quá lớn · `415` loại file không hỗ trợ · `422` validate · `503` dịch vụ ngoài (OCR/RAG) chưa sẵn sàng.

> Quy tắc chung: mọi bản ghi đều gắn `user_id`; truy cập bản ghi của người khác trả **404**.

## 0. Bản cập nhật Multi-wallet + AI Assistant (theo `promt.txt`)

### 0.1. Ví & chuyển ví

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/wallets?include_archived=true` | Danh sách ví của tôi kèm số dư (backend tính) |
| POST | `/api/wallets` | `{name, wallet_type (cash\|bank\|ewallet\|savings\|custom), initial_balance?}` → 409 nếu trùng tên |
| GET | `/api/wallets/{id}` | Chi tiết ví |
| PATCH | `/api/wallets/{id}` | Sửa `name/wallet_type/initial_balance/is_active` (ẩn ví khi `is_active=false`) |
| DELETE | `/api/wallets/{id}` | Xóa ví chỉ khi chưa có giao dịch/chuyển tiền (có → 409, dùng ẩn) |
| GET | `/api/wallets/summary` | `{total_assets, wallet_count, by_type, wallets}` |
| GET | `/api/transfers?wallet_id=&limit=` | Lịch sử chuyển ví (lọc theo ví nguồn hoặc đích) |
| POST | `/api/transfers` | `{source_wallet_id, destination_wallet_id, amount, transfer_date, note?}` |
| POST | `/api/transfers/{id}/reverse` | Hoàn tác chuyển ví (tạo bản ghi đảo chiều, bản ghi gốc → `reversed`) |

`WalletOut`: `id, user_id, name, wallet_type, initial_balance, balance, income_total, expense_total, transfer_in_total, transfer_out_total, is_active, created_at, updated_at`.

- `balance = initial_balance + income_total + transfer_in_total − expense_total − transfer_out_total` (chỉ tính giao dịch `posted`, chuyển ví `completed` hoặc `reversed`).
- **Chuyển ví không phải thu nhập/chi tiêu**: không tạo bản ghi `transactions`, tổng thu/chi trong dashboard/report không đổi, tổng tài sản không đổi.
- Chuyển vượt số dư ví nguồn → 400; cùng ví → 400; ví người khác → 404.
- Khi đăng ký mới, hệ thống tự tạo 4 ví mặc định: Tiền mặt (cash), Tài khoản ngân hàng (bank), Ví điện tử (ewallet), Ví tiết kiệm (savings).

`transactions` bổ sung trường `wallet_id` (nullable, không truyền → ví mặc định đầu tiên), `status` (`posted|void`), `source` nhận thêm giá trị `ai`. `GET /api/transactions` bổ sung query `wallet_id` để lọc theo ví; `TransactionOut` có `wallet_id`, `wallet_name`, `status`.

### 0.2. Ngân sách tích hợp cho bữa ăn

- Không có ngân sách ăn uống riêng. Ngân sách danh mục "Ăn uống" là một phần của `budgets` chung.
- `GET /api/budgets/food-budget` → trạng thái ngân sách Ăn uống tháng hiện tại:

```json
{
  "month": "2026-12", "category_id": "...", "has_budget": true, "budget_id": "...",
  "amount": 2000000.0, "spent": 1005000.0, "remaining": 995000.0,
  "days_left": 12, "remaining_per_day": 82916.67
}
```

- `POST /api/ai/meal-plans/generate` khi không truyền `daily_budget`/`total_budget` và `use_food_budget=true` (mặc định):
  - Lấy `remaining_per_day` làm ngân sách/ngày, tổng ngân sách = phần còn lại phân bổ cho số ngày thực đơn.
  - Nếu người dùng nhập ngân sách **cao hơn phần còn lại** → vẫn tạo theo yêu cầu nhưng trả `budget_warnings` nêu rõ mức vượt và đề nghị điều chỉnh.
  - `MealPlanOut` bổ sung `food_budget` và `budget_warnings`.
- `budgets` bổ sung `period_type` (`monthly|custom`), `start_date`, `end_date` cho ngân sách theo kỳ tùy chỉnh; bỏ unique constraint cũ (chặn trùng ở service).

### 0.3. Trợ lý AI: ý định → xem trước → xác nhận

`POST /api/ai/chat` body `{message, conversation_id?}`. Response `ChatReplyOut` bổ sung:

- `intent`: `create_transaction | create_transfer | create_budget | create_goal | create_meal_plan | query_wallet | query_budget | query_spending | query_goal | chat`
- `action`: `AIActionOut | null` — chỉ có khi ý định là thao tác ghi:

```json
{
  "id": "...", "conversation_id": "...", "action_type": "create_transaction",
  "payload": {"type": "expense", "amount": 30000, "category_id": "...", "category_name": "Ăn uống",
              "wallet_id": "...", "wallet_name": "Tiền mặt", "transaction_date": "2026-12-20",
              "name": "ăn sáng", "note": "", "missing": []},
  "preview": "Loại: Chi tiêu\nTên: ăn sáng\nSố tiền: 30.000 đ\nDanh mục: Ăn uống\nVí: Tiền mặt\nNgày: 2026-12-20",
  "status": "pending",
  "question": "",
  "result": {},
  "created_at": "...", "updated_at": "..."
}
```

Quy trình (theo đặc tả mục E):
1. `detect_intent` phân loại câu (thao tác ghi vs truy vấn vs chat).
2. `extract_*` trích trường (số tiền dạng `50k`/`1,5 triệu`/`50.000`, ngày `hôm nay`/`dd/mm`, danh mục/ví theo tên, loại thu/chi).
3. Thiếu thông tin bắt buộc → `status = "awaiting_info"`, `question` hỏi lại; tin nhắn tiếp theo trong cùng hội thoại được gộp để trích xuất lại.
4. `validate_action` kiểm tra danh mục/ví thuộc user, đúng loại, số dư ví nguồn…; lỗi → hỏi lại.
5. Hợp lệ → `status = "pending"` + `preview` (chưa ghi gì vào DB tài chính).
6. **Chưa ghi dữ liệu** cho đến khi gọi confirm.

| Method | Path | Mô tả |
|---|---|---|
| POST | `/api/ai/actions/{action_id}/confirm` | Xác nhận và **thực thi** hành động (tạo giao dịch/chuyển ví/ngân sách/mục tiêu/thực đơn), trả `{status: "confirmed", result: {...id thật...}}` |
| POST | `/api/ai/actions/{action_id}/cancel` | Hủy hành động đang `pending`/`awaiting_info` |

- Xác nhận lại lần 2 → 409; xác nhận hành động đã hủy → 409; hành động người khác → 404.
- Kết quả thực thi được ghi vào hội thoại dưới dạng tin nhắn assistant.
- Câu hỏi truy vấn (số dư ví, ngân sách, chi tiêu…) không tạo `action`; trả lời qua Ollama với ngữ cảnh tài chính thật (có ví, ngân sách ăn uống); nếu Ollama lỗi → fallback số liệu backend.
- Prompt hệ thống nêu rõ: AI không tự thực hiện giao dịch, mọi thao tác ghi phải qua xem trước + xác nhận.

### 0.4. Quỹ tiết kiệm: góp/rút

| Method | Path | Mô tả |
|---|---|---|
| POST | `/api/savings-goals/{id}/contribute` | `{amount, wallet_id?, note?}` — tăng `current_amount`; nếu có ví nguồn → tạo chuyển ví sang ví tiết kiệm |
| POST | `/api/savings-goals/{id}/withdraw` | `{amount, wallet_id?, note?}` — giảm `current_amount`; nếu có ví nhận → tạo chuyển ví từ ví tiết kiệm |

Góp/rút quỹ không tính là thu nhập/chi tiêu. Rút quá số dư quỹ → 400; góp từ ví không đủ số dư → 400.

### 0.5. Dashboard bổ sung

`GET /api/dashboard` thêm: `total_assets`, `wallets[]`, `wallet_count`, `wallet_totals_by_type`, `savings_goals[]` (tối đa 4), `food_budget`, và `recent_transactions[].wallet_id/wallet_name`.

### 0.6. Menu giao diện

Chính: Tổng quan (mặc định) · Trợ lý AI · Giao dịch · Ví & Ngân sách · Quỹ tiết kiệm · Kế hoạch bữa ăn · Báo cáo. Tiện ích: Quét hóa đơn · Cài đặt. Phụ (menu tài khoản): Cảnh báo · Thực phẩm & món ăn · Danh sách đi chợ.


## 1. Hệ thống

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/health` | `{"status":"ok","app":"SmartSpend AI","version":"1.0.0"}` |
| GET | `/api/health/services` | Trạng thái Ollama (available, model_available, models), OCR (paddle/tesseract), RAG (qdrant_available, local_vectors) |

## 2. Xác thực (`/api/auth`)

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/api/auth/register` | `{email, password (≥8, có chữ+số), full_name}` | `201 {access_token, token_type, expires_in}` |
| POST | `/api/auth/login` | `{email, password}` | `200 {access_token, ...}` |
| POST | `/api/auth/logout` | — | `{message}` (client xóa token) |
| GET | `/api/auth/me` | — | `UserOut` |

```bash
curl -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@smartspend.vn","password":"Demo@12345"}'
```

## 3. Người dùng & cài đặt (`/api/users`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/users/me` | Hồ sơ |
| PUT | `/api/users/me` | Sửa `full_name`, `avatar_url` |
| POST | `/api/users/me/avatar` | Upload ảnh đại diện (multipart `file`, JPG/PNG/WEBP ≤2MB) |
| POST | `/api/users/me/password` | `{current_password, new_password}` |
| GET | `/api/users/me/settings` | `{monthly_income, savings_target, savings_rate, ai_persona, daily_food_budget, weekly_food_budget, people_count, dietary_goal, max_cook_minutes, preferred_foods[], disliked_foods[], theme}` |
| PUT | `/api/users/me/settings` | Cập nhật một phần các trường trên; `ai_persona ∈ gentle|direct|strict` |

## 4. Danh mục (`/api/categories`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/categories?type=expense` | Danh mục của user + mặc định hệ thống |
| POST | `/api/categories` | `{name, type, icon?, color?}` → 409 nếu trùng tên+loại |
| PUT | `/api/categories/{id}` | Sửa danh mục tùy chỉnh (mặc định → 403) |
| DELETE | `/api/categories/{id}` | Xóa nếu chưa dùng (đang dùng → 409) |

Danh mục mặc định được tạo khi đăng ký: Ăn uống, Di chuyển, Học tập, Mua sắm, Giải trí, Nhà ở, Hóa đơn, Sức khỏe, Thu nhập, Khác.

## 5. Giao dịch (`/api/transactions`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/transactions` | Lọc + tìm kiếm + phân trang |
| POST | `/api/transactions` | Tạo giao dịch (tự sinh cảnh báo) |
| GET | `/api/transactions/{id}` | Chi tiết |
| PUT | `/api/transactions/{id}` | Sửa (kiểm tra lại loại ↔ danh mục) |
| DELETE | `/api/transactions/{id}` | Xóa (nếu nguồn OCR: hóa đơn liên quan trở về `pending`) |

Query của `GET /api/transactions`:

| Tham số | Kiểu | Ghi chú |
|---|---|---|
| `search` | string | tìm trong `name`, `note` (ilike) |
| `type` | `income`/`expense` | |
| `category_id` | uuid | |
| `start_date`, `end_date` | `YYYY-MM-DD` | |
| `min_amount`, `max_amount` | number | |
| `page` (≥1), `page_size` (1..200) | int | |
| `sort` | `date_desc` (default) · `date_asc` · `amount_desc` · `amount_asc` | |

Response:

```json
{
  "items": [{
    "id": "...", "user_id": "...", "name": "Cơm trưa", "amount": 50000.0,
    "type": "expense", "category_id": "...", "category_name": "Ăn uống",
    "transaction_date": "2026-12-19", "note": "", "source": "manual",
    "receipt_id": null, "created_at": "...", "updated_at": "..."
  }],
  "total": 1, "page": 1, "page_size": 20, "total_pages": 1,
  "total_income": 0.0, "total_expense": 50000.0
}
```

Body tạo/sửa: `{name, amount (>0), type, category_id, transaction_date, note?}`. Danh mục phải thuộc user (hoặc mặc định) và đúng loại giao dịch (sai → 400).

## 6. Ngân sách (`/api/budgets`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/budgets?month=YYYY-MM` | Danh sách ngân sách kèm tiến độ đã tính |
| POST | `/api/budgets` | `{category_id (null = tổng), month, amount}` → 409 nếu trùng |
| PUT | `/api/budgets/{id}` | `{amount?, category_id?}` |
| DELETE | `/api/budgets/{id}` | Xóa |
| GET | `/api/budgets/compare/months?month=YYYY-MM&months=3` | So sánh nhiều tháng (1..12) |

`BudgetOut`: `id, user_id, category_id, category_name, category_color, month, amount, spent, remaining, percent, status (ok|warning|critical|exceeded), warnings [80,90,100], created_at`.

- `spent`: tổng chi tiêu thực tế trong tháng của danh mục (hoặc toàn bộ nếu `category_id=null`).
- `percent = spent / amount × 100` (2 chữ số thập phân); `status` theo ngưỡng 80/90/100; `remaining = amount − spent` (âm nếu vượt).
- `warnings` liệt kê các ngưỡng đã chạm (VD `[80, 90]`).

## 7. Dashboard, báo cáo, mục tiêu, cảnh báo

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/dashboard?month=YYYY-MM` | Tổng quan tháng |
| GET | `/api/reports/overview?start_date=&end_date=` | Báo cáo theo khoảng (mặc định tháng hiện tại; tối đa 3 năm) |
| GET | `/api/savings-goals` | Danh sách mục tiêu kèm tiến độ |
| POST | `/api/savings-goals` | `{name, target_amount, current_amount?, deadline?, note?}` |
| PUT | `/api/savings-goals/{id}` | Cập nhật |
| DELETE | `/api/savings-goals/{id}` | Xóa |
| POST | `/api/savings-goals/{id}/plan` | AI đề xuất kế hoạch tiết kiệm (fallback bằng số liệu backend khi Ollama lỗi) |
| GET | `/api/alerts?only_unread=false&limit=50` | Sinh cảnh báo mới rồi trả danh sách |
| POST | `/api/alerts/{id}/read` | Đánh dấu đã đọc |
| POST | `/api/alerts/read-all` | Đánh dấu tất cả |
| DELETE | `/api/alerts/{id}` | Xóa cảnh báo |

`GET /api/dashboard` trả:

```json
{
  "month": "2026-12",
  "total_income": 8000000.0, "total_expense": 4615000.0, "balance": 3385000.0,
  "savings_rate": 42.31, "current_month_expense": 4615000.0,
  "previous_month": {"month": "2026-11", "income": 8300000.0, "expense": 3900000.0,
                     "income_change_percent": -3.61, "expense_change_percent": 18.33},
  "monthly_series": [{"month": "2026-07", "income": 0.0, "expense": 0.0}],
  "by_category": [{"category_id": "...", "name": "Nhà ở", "color": "#14b8a6", "amount": 2000000.0, "percent": 43.34}],
  "top_categories": [...], "recent_transactions": [...],
  "budgets": [BudgetOut...], "budget_alerts": [BudgetOut có warnings...],
  "unread_alerts": 9
}
```

- `savings_rate = (income − expense) / income × 100` (0 nếu income = 0).
- `monthly_series`: 6 tháng gần nhất kết thúc ở tháng đang xem.

`GET /api/reports/overview` trả: `start_date, end_date, total_income, total_expense, balance, savings_rate, by_category[], daily[{date,income,expense}], monthly[{month,income,expense}], top_expenses[10]`.

`SavingsGoalOut`: `remaining = max(target − current, 0)`, `progress_percent = min(current/target×100, 100)`, `months_left` (tính theo tháng từ hôm nay đến deadline), `monthly_required = remaining / max(months_left, 1)` (null nếu không có deadline hoặc đã đủ).

Cảnh báo (`AlertOut`): `id, type, severity (info|warning|danger), title, message, is_read, created_at`.
Các `type`: `budget_threshold`, `food_spending_spike`, `large_transaction`, `shopping_frequency`, `budget_runout_risk`. Có `dedup_key` để không tạo trùng cùng loại/cùng tháng/cùng ngân sách.

## 8. AI (`/api/ai`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/ai/status` | Trạng thái Ollama + RAG + danh sách persona |
| GET | `/api/ai/personas` | `[{id, label, description}]` |
| GET | `/api/ai/conversations` | Danh sách hội thoại (kèm messages) |
| POST | `/api/ai/conversations` | Tạo hội thoại mới |
| GET | `/api/ai/conversations/{id}` | Chi tiết hội thoại |
| DELETE | `/api/ai/conversations/{id}` | Xóa hội thoại |
| POST | `/api/ai/chat` | Gửi tin nhắn, nhận câu trả lời |
| POST | `/api/ai/rag/reindex` | Embedding lại toàn bộ tài liệu (món ăn, thực phẩm, kiến thức) |
| POST | `/api/ai/rag/search?query=&limit=5` | Tìm kiếm ngữ nghĩa trong chỉ mục |

`POST /api/ai/chat` body: `{message, conversation_id?}` (message 1..4000 ký tự). Nếu không có `conversation_id` → tạo mới.

Response `ChatReplyOut`:

```json
{
  "conversation_id": "...",
  "message": {"id": "...", "role": "assistant", "content": "...", "sources": [{"kind":"recipe","name":"...","score":0.71}], "created_at": "..."},
  "persona": "Nhẹ nhàng",
  "ai_available": true,
  "fallback": false
}
```

- `ai_available=false, fallback=true` khi Ollama không phản hồi — `content` là bảng số liệu backend tính (không bịa số).
- Lịch sử hội thoại luôn được lưu (cả tin user và assistant).
- Phong cách lấy từ `user_settings.ai_persona` (đổi trong Cài đặt hoặc `PUT /api/users/me/settings`).
- Qwen3 được gọi với `think:false`, `format:"json"`, yêu cầu `{"answer": "..."}`.

## 9. Thực phẩm & giá (`/api/food-products`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/food-products?search=&category=&limit=&offset=` | Danh sách kèm giá mới nhất |
| GET | `/api/food-products/categories` | Danh sách nhóm thực phẩm |
| POST | `/api/food-products` | `{name, unit, category, calories?, protein?, fat?, carbs?, description?, price?, price_source?}` |
| GET | `/api/food-products/{id}` | Chi tiết |
| PUT | `/api/food-products/{id}` | Sửa thông tin (không sửa giá ở đây) |
| DELETE | `/api/food-products/{id}` | Xóa (đang dùng trong món ăn → 409) |
| GET | `/api/food-products/{id}/prices` | Lịch sử giá (mới nhất trước, tối đa 50) |
| POST | `/api/food-products/{id}/prices` | `{price, source, source_url?, is_estimated?}` — thêm bản ghi giá mới |
| POST | `/api/food-products/import-csv` | Multipart `file` (CSV UTF-8, ≤5MB) |

`FoodProductOut`: `id, name, unit, category, calories, protein, fat, carbs, description, latest_price, price_source, price_is_estimated, price_updated_at`. `latest_price=null` nếu chưa có giá.

CSV cột: `name, unit, category, calories, protein, fat, carbs, description, price, source, is_estimated` (cột `name` bắt buộc). Kết quả: `{created, updated, prices_added, error_count, errors:[{line, error}]}`.

## 10. Món ăn (`/api/recipes`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/recipes?search=&meal_type=&max_cook_minutes=&tag=&limit=&offset=` | Danh sách kèm chi phí ước tính |
| POST | `/api/recipes` | Tạo món |
| GET | `/api/recipes/{id}` | Chi tiết |
| PUT | `/api/recipes/{id}` | Sửa (kể cả danh sách nguyên liệu) |
| DELETE | `/api/recipes/{id}` | Xóa; nếu đang dùng trong thực đơn → ẩn (`is_active=false`) |

Body tạo:

```json
{
  "name": "Trứng chiên cà chua",
  "description": "...", "image_url": "", "meal_type": "breakfast",
  "cook_minutes": 10, "servings": 1,
  "instructions": ["Đánh trứng", "Xào cà chua", "Đổ trứng"],
  "calories": 320, "tags": ["tiết kiệm"],
  "ingredients": [
    {"product_id": "<id Trứng gà>", "name": "Trứng gà", "quantity": 2, "unit": "quả"},
    {"name": "Gia vị", "quantity": 1, "unit": "muỗng"}
  ]
}
```

`RecipeOut` thêm `ingredients[]` (kèm `unit_price`, `line_cost`, `price_is_estimated`, `price_source`), `estimated_cost` = Σ(line_cost) của các nguyên liệu có giá, `cost_is_estimated = true` nếu có nguyên liệu thiếu giá hoặc giá ước tính.

## 11. Thực đơn (`/api/ai/meal-plans`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/ai/meal-plans` | Danh sách thực đơn đã tạo (30 gần nhất) |
| POST | `/api/ai/meal-plans/generate` | Tạo thực đơn theo ngân sách |
| GET | `/api/ai/meal-plans/{id}` | Chi tiết |
| PUT | `/api/ai/meal-plans/{id}/items/{item_id}?recipe_id=&custom_name=` | Đổi món cho một bữa (tính lại chi phí) |
| POST | `/api/ai/meal-plans/{id}/shopping-list` | Tạo danh sách đi chợ từ thực đơn |
| DELETE | `/api/ai/meal-plans/{id}` | Xóa thực đơn |

Body `generate`:

```json
{
  "start_date": "2026-12-20", "days": 7, "people_count": 1,
  "daily_budget": 70000, "total_budget": null,
  "available_ingredients": ["trứng", "cà chua", "rau muống"],
  "preferred_foods": ["trứng"], "disliked_foods": ["hải sản"],
  "max_cook_minutes": 30, "goal": "Ăn uống tiết kiệm, đủ chất",
  "title": "", "meal_types": ["breakfast", "lunch", "dinner"], "use_ai": false
}
```

- `days ∈ {1,3,7}`; `meal_types ⊆ {breakfast,lunch,dinner}`; `daily_budget` → `budget = daily_budget × days` nếu không truyền `total_budget`.
- `use_ai=true`: nhờ Ollama gợi ý thứ tự món trong tập món đã có (nếu Ollama lỗi → vẫn trả thực đơn thuật toán, không lỗi 500); backend tính lại chi phí sau khi áp dụng.
- `MealPlanOut`: `id, title, start_date, days, people_count, budget, estimated_cost, budget_remaining, within_budget, status, notes, items[]`; mỗi item: `id, day_date, meal_type, recipe_id, custom_name, name, servings, estimated_cost, cost_is_estimated, cook_minutes, image_url, notes, ingredients[]`.
- Thuật toán ưu tiên: món AI gợi ý → vừa ngân sách ngày → nguyên liệu sẵn có → ít lặp → sở thích → rẻ. Món không thích bị loại khỏi pool.

## 12. Danh sách đi chợ (`/api/shopping-lists`)

| Method | Path | Mô tả |
|---|---|---|
| GET | `/api/shopping-lists` | Danh sách (30 gần nhất, kèm items) |
| POST | `/api/shopping-lists` | `{title}` |
| GET | `/api/shopping-lists/{id}` | Chi tiết |
| DELETE | `/api/shopping-lists/{id}` | Xóa |
| POST | `/api/shopping-lists/{id}/items` | `{name, quantity, unit?, estimated_price?, product_id?}` — nếu có `product_id` và sản phẩm có giá → tính theo giá DB |
| PUT | `/api/shopping-lists/{id}/items/{item_id}` | `{quantity?, estimated_price?, is_checked?, note?}` (sửa giá → `price_is_estimated=false`) |
| DELETE | `/api/shopping-lists/{id}/items/{item_id}` | Xóa mục |

`ShoppingListOut`: `id, user_id, meal_plan_id, title, status, estimated_total, items[], created_at, updated_at`; item: `id, product_id, name, quantity, unit, estimated_price, price_is_estimated, is_checked, note`.

## 13. Hóa đơn OCR (`/api/receipts`)

| Method | Path | Mô tả |
|---|---|---|
| POST | `/api/receipts/scan` | Multipart `file` (JPG/PNG/WEBP/BMP ≤ 8MB) → OCR + trích xuất, lưu `pending` |
| GET | `/api/receipts?status=pending&limit=30` | Danh sách hóa đơn |
| GET | `/api/receipts/{id}` | Chi tiết |
| PUT | `/api/receipts/{id}` | Sửa cửa hàng/ngày/tổng/items (chỉ khi `pending`) |
| POST | `/api/receipts/{id}/confirm` | Xác nhận → tạo giao dịch `source=ocr` |
| POST | `/api/receipts/{id}/discard` | Hủy hóa đơn nháp |

`POST /api/receipts/scan` trả `ReceiptScanOut`:

```json
{
  "receipt": {
    "id": "...", "store_name": "Bach Hoa Xanh", "purchase_date": "2026-12-19",
    "total_amount": 71000.0, "image_path": "/uploads/<user>/<file>.png",
    "raw_text": "...", "ocr_engine": "paddleocr", "status": "pending",
    "warnings": ["Tổng hóa đơn (71.000 đ) không khớp tổng các dòng (29.000 đ)..."],
    "items": [{"id":"...","name":"Trung ga","quantity":2,"unit":"qua","unit_price":3500,"total_price":7000}],
    "created_at": "...", "updated_at": "..."
  },
  "extracted": {"store_name":"...","purchase_date":"...","items":[...],"total_amount":71000},
  "warnings": ["..."], "duplicate": false, "ai_used": true
}
```

`confirm` body:

```json
{
  "store_name": "Bách Hóa Xanh", "purchase_date": "2026-12-19",
  "category_id": "<id danh mục chi tiêu>", "total_amount": 71000, "note": "",
  "items": [{"name":"Trứng gà","quantity":2,"unit":"quả","unit_price":3500,"total_price":7000}]
}
```

- Chỉ tạo giao dịch khi `confirm` thành công; gọi lại → 409.
- Danh mục phải là `expense` và thuộc user (sai → 400/404).
- `PUT` tính lại `warnings` sau khi sửa.
- Lỗi upload: 415 (loại file), 413 (quá lớn), 400 (ảnh không đọc được), 503 (chưa có engine OCR).

## 14. Ví dụ quy trình đầy đủ (curl)

```bash
BASE=http://127.0.0.1:8000
TOKEN=$(curl -s -X POST $BASE/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"demo@smartspend.vn","password":"Demo@12345"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer $TOKEN"

curl -s $BASE/api/dashboard -H "$AUTH" | python -m json.tool
curl -s -X POST $BASE/api/ai/chat -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"message":"Tháng này tôi chi tiêu thế nào?"}' | python -m json.tool
curl -s -X POST $BASE/api/ai/meal-plans/generate -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"days":7,"people_count":1,"daily_budget":70000,"meal_types":["breakfast","lunch","dinner"],"use_ai":false}' | python -m json.tool
curl -s -X POST $BASE/api/receipts/scan -H "$AUTH" -F "file=@hoa-don.png" | python -m json.tool
```
