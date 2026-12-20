# Báo cáo triển khai SmartSpend AI

> **Cập nhật lần 2 – theo `promt.txt` (Dashboard-first + AI-assisted + Multi-wallet).**
> Báo cáo gốc theo 7 giai đoạn của MASTER PROMPT được giữ bên dưới (v1). Mục **"Cập nhật v2"** ở đầu tóm tắt các thay đổi mới nhất: multi-wallet, chuyển ví, ngân sách Ăn uống tích hợp cho thực đơn, Trợ lý AI có xem trước + xác nhận, menu mới, migration và kiểm thử.

## Cập nhật v2 (theo `promt.txt`)

### 1. Database & migration

- Bảng mới: `wallets` (id, user_id, name, wallet_type, initial_balance, is_active, created_at, updated_at), `transfers` (id, user_id, source_wallet_id, destination_wallet_id, amount, transfer_date, note, status, timestamps), `ai_actions` (id, user_id, conversation_id, action_type, payload_json, preview, status, question, result_json, timestamps).
- `transactions` thêm `wallet_id` (FK → wallets, SET NULL), `status` (`posted|void`), index `(user_id, wallet_id)`; `source` nhận thêm `ai`.
- `budgets` thêm `period_type` (`monthly|custom`), `start_date`, `end_date`; bỏ unique constraint cũ (chặn trùng ở service để hỗ trợ ngân sách theo kỳ).
- Migration `2fef9670f8fb_multi_wallet_transfers_integrated_.py`: tạo bảng + cột, **di trú dữ liệu** (tạo ví "Tiền mặt" cho user hiện có, gán giao dịch cũ vào ví) → đã chạy thử upgrade → downgrade → upgrade trên SQLite mới và chạy trên DB demo cũ (25 giao dịch cũ được gán ví, không mất dữ liệu).
- Đăng ký mới: tự tạo 4 ví mặc định (Tiền mặt, Tài khoản ngân hàng, Ví điện tử, Ví tiết kiệm).

### 2. Backend – Multi-wallet & chuyển ví

- `app/services/wallet.py`: `wallet_balance` (tính bằng Decimal từ initial_balance + thu + chuyển vào − chi − chuyển ra, chỉ tính giao dịch `posted`/chuyển `completed` hoặc `reversed`), `wallets_summary`, `total_assets`, `seed_default_wallets`, `ensure_default_wallet`, `wallet_to_dict`, `transfer_to_dict`.
- `app/api/v1/endpoints/wallets.py`: `GET/POST /api/wallets`, `GET/PATCH/DELETE /api/wallets/{id}`, `GET /api/wallets/summary`; `GET/POST /api/transfers`, `POST /api/transfers/{id}/reverse`.
- Quy tắc: ví phải thuộc user; chặn cùng ví; chặn vượt số dư ví nguồn (Decimal); không xóa ví đã có giao dịch/chuyển tiền (409 → dùng ẩn); không cho ẩn ví cuối cùng; hoàn tác tạo bản ghi đảo chiều (giữ vết kiểm toán).
- Giao dịch: `wallet_id` tùy chọn (mặc định ví đầu tiên đang hoạt động), lọc `GET /api/transactions?wallet_id=`; `TransactionOut` có `wallet_id/wallet_name/status`; hóa đơn OCR xác nhận cũng gắn ví mặc định.
- Chuyển ví **không** tạo bản ghi `transactions` → dashboard/báo cáo không tính là thu/chi; tổng tài sản không đổi (có test).

### 3. Backend – Ngân sách tích hợp cho bữa ăn

- Không có bảng/ngân sách ăn uống riêng. `food_budget_state` (trong `services/finance.py`) đọc ngân sách danh mục "Ăn uống" của tháng: `amount, spent, remaining, days_left, remaining_per_day, has_budget`.
- `GET /api/budgets/food-budget`; dashboard có `food_budget`.
- `POST /api/ai/meal-plans/generate`: nếu không truyền ngân sách và `use_food_budget=true` → lấy phần còn lại/mức mỗi ngày; nếu người dùng nhập mức chi vượt phần còn lại → vẫn tạo theo yêu cầu nhưng trả `budget_warnings` rõ ràng (không tự đổi ngân sách). `MealPlanOut` thêm `food_budget`, `budget_warnings`.
- `services/meal.py::plan_to_dict` bổ sung cảnh báo vượt ngân sách thực đơn và vượt ngân sách Ăn uống còn lại.
- Quỹ tiết kiệm: `POST /api/savings-goals/{id}/contribute` / `withdraw` (tùy chọn ví → tạo chuyển ví sang/từ ví tiết kiệm; không tính thu/chi).

### 4. Backend – Trợ lý AI (ý định → xem trước → xác nhận)

- `app/ai/assistant.py`: `detect_intent` (create_transaction, create_transfer, create_budget, create_goal, create_meal_plan, query_wallet, query_budget, query_spending, query_goal, chat), `parse_amount` (50k, 1,5 triệu, 50.000; bỏ qua số ngày/tháng), `parse_date` (hôm nay/hôm qua/dd/mm), trích danh mục theo tên + từ khóa gợi ý, trích ví theo tên, `validate_action`, `execute_action`, `action_to_dict`.
- `POST /api/ai/chat` trả `intent` + `action` (khi là thao tác ghi): thiếu thông tin → `awaiting_info` + câu hỏi; hợp lệ → `pending` + `preview` (**chưa ghi dữ liệu tài chính**). Tin nhắn tiếp theo được gộp để trích xuất lại.
- `POST /api/ai/actions/{id}/confirm` thực thi (tạo giao dịch `source=ai` / chuyển ví / ngân sách / mục tiêu / thực đơn), trả kết quả thật; `cancel` hủy; xác nhận lại/hủy rồi xác nhận → 409; hành động người khác → 404.
- Truy vấn (số dư ví, ngân sách, chi tiêu…) không tạo action; `finance_context` đã thêm ví + tổng tài sản + ngân sách Ăn uống; prompt nhấn mạnh không tự ghi dữ liệu.
- Thao tác ghi hoạt động **không phụ thuộc Ollama** (nhận diện/trích xuất/kiểm tra chạy ở backend).

### 5. Frontend

- Menu chính thức: **Tổng quan · Trợ lý AI · Giao dịch · Ví & Ngân sách · Quỹ tiết kiệm · Kế hoạch bữa ăn · Báo cáo**; tiện ích **Quét hóa đơn · Cài đặt**; phụ trong menu tài khoản: Cảnh báo, Thực phẩm & món ăn, Danh sách đi chợ. Trang mặc định `/` = Tổng quan.
- Dashboard: thêm khối **Ví của tôi** (tổng tài sản, số dư từng ví), **lối tắt Trợ lý AI** (ô hỏi nhanh → `/chat?q=`), **tiến độ quỹ tiết kiệm**, **ngân sách Ăn uống còn lại → nút lập thực đơn**, khối cảnh báo; vẫn giữ thu/chi/số dư, biểu đồ, chi theo danh mục, giao dịch gần đây.
- `BudgetsPage` → trang **Ví & Ngân sách** (route `/wallets`, `/budgets` dùng chung): tab "Ví của tôi" (thẻ ví, số dư, thu/chi/chuyển vào/ra, tạo/sửa/ẩn/xóa, nút **Chuyển ví** + modal, bảng lịch sử chuyển ví có Hoàn tác); tab "Ngân sách" giữ nguyên + ghi chú ngân sách Ăn uống dùng cho thực đơn.
- Giao dịch: chọn **ví** khi thêm/sửa, lọc theo ví, cột Ví, nguồn "Trợ lý AI".
- Trợ lý AI: hiển thị **bản xem trước** + nút **Xác nhận thực hiện / Hủy**, trạng thái chờ bổ sung thông tin, gợi ý câu lệnh ví dụ (tạo giao dịch, chuyển ví), nhận câu hỏi từ Dashboard.
- Kế hoạch bữa ăn: thẻ ngân sách Ăn uống còn lại + mức/ngày; form để trống ngân sách = tự dùng ngân sách Ăn uống, công tắc "Dùng ngân sách danh mục Ăn uống"; hiển thị `budget_warnings` + `food_budget` trên chi tiết thực đơn.
- Quỹ tiết kiệm: nút **Góp tiền / Rút tiền** (chọn ví nguồn/nhận), ngoài nút AI đề xuất kế hoạch.
- Types/services: `Wallet`, `Transfer`, `FoodBudgetState`, `AIAction`; `walletApi`, `transferApi`, `budgetApi.foodBudget`, `goalApi.contribute/withdraw`, `aiApi.confirmAction/cancelAction`.

### 6. Kiểm thử v2

| Hạng mục | Kết quả |
|---|---|
| `pytest tests -q` | **109 passed** (71s) – gồm 31 test mới `tests/test_wallets_ai_assistant.py` |
| `tsc -b` | 0 lỗi |
| Build frontend | Thành công (esbuild bundle `dist/assets/main-*.js`, `dist/index.html`) |
| Alembic | `2fef9670f8fb` upgrade/downgrade/upgrade trên SQLite mới OK; DB demo cũ nâng cấp OK (25 giao dịch gán ví, không mất dữ liệu) |
| API thực tế (demo DB) | 4 ví + tổng tài sản; dashboard có `wallets/savings_goals/food_budget`; `food-budget` trả 2.000.000/1.005.000/995.000/12 ngày/82.917đ/ngày |
| Trợ lý AI thật (Ollama) | Hỏi số dư ví → trả lời đúng 4 ví + tổng tài sản; yêu cầu thêm giao dịch → xem trước (chưa ghi) → xác nhận → tạo giao dịch (26 → 27) → dọn dẹp; chuyển ví → xem trước → hủy OK; thiếu số tiền → hỏi lại OK |
| Thực đơn | 3 ngày tự lấy ngân sách Ăn uống: budget 248.750đ (phần còn lại 995.000đ × 3/12), chi phí 132.675đ, có cảnh báo nguồn ngân sách |
| Smoke test v2 | **61 đạt / 0 lỗi** (`docs/smoke_test_result_v2.txt`) – gồm dashboard có ví/quỹ/ngân sách ăn uống, CRUD ví, chuyển ví không đổi tổng tài sản và không tạo thu/chi, hoàn tác chuyển ví, AI xem trước → xác nhận → ghi giao dịch, AI hỏi lại khi thiếu số tiền, thực đơn dùng ngân sách Ăn uống + cảnh báo khi mức chi vượt phần còn lại, OCR, RAG |

### 7. File thêm/sửa trong v2

- Backend thêm: `app/models/finance.py` (Wallet, Transfer, Budget mở rộng), `app/models/chatbot.py` (AIAction), `app/services/wallet.py`, `app/services/savings.py`, `app/ai/assistant.py`, `app/api/v1/endpoints/wallets.py`, `app/schemas/wallet.py`, `alembic/versions/2fef9670f8fb_*.py`, `tests/test_wallets_ai_assistant.py`.
- Backend sửa: `app/models/{user,__init__}.py`, `app/schemas/{finance,more}.py`, `app/services/{finance,meal}.py`, `app/ai/{prompts,finance_context}.py`, `app/api/v1/router.py`, `app/api/v1/endpoints/{auth,transactions,budgets,reports,ai,meal_plans}.py`, `seed/seed_demo.py`.
- Frontend thêm/sửa: `src/types/index.ts`, `src/services/api.ts`, `src/layouts/MainLayout.tsx`, `src/App.tsx`, `src/pages/{DashboardPage,BudgetsPage,TransactionsPage,ChatbotPage,MealPlansPage,SavingsGoalsPage}.tsx`.
- Docs: `README.md`, `docs/{API,DATABASE,ARCHITECTURE}.md`, báo cáo này.

### 8. Còn thiếu / hạn chế của v2

- Trợ lý AI dùng bộ từ khóa/mẫu tiếng Việt để nhận diện ý định và trích trường (không gọi LLM cho bước này) → chính xác với các câu phổ biến, nhưng câu diễn đạt lạ có thể phải hỏi lại; có thể nâng cấp sang function-calling của Ollama sau.
- Hành động AI hỗ trợ 5 loại ghi (giao dịch, chuyển ví, ngân sách, mục tiêu, thực đơn); chưa hỗ trợ xóa/sửa giao dịch hay xử lý hóa đơn qua AI.
- Góp/rút quỹ gắn ví chuyển vào ví loại `savings` đầu tiên (chưa cho chọn ví tiết kiệm đích).
- Chưa có giao diện "chuyển ví" riêng trong trang Giao dịch (hiện nằm trong tab Ví của trang Ví & Ngân sách) — dữ liệu chuyển ví vẫn hiển thị ở bảng lịch sử chuyển ví.
- Quản lý ngân sách theo kỳ tùy chỉnh (`period_type=custom`) đã có ở model/API nhưng form UI mới chỉ tạo ngân sách tháng.
- Kiểm thử UI tự động bằng trình duyệt vẫn chưa làm được trong môi trường sandbox (Chrome headless bị chặn).
- Các hạn chế v1 còn lại (crawler giá, ảnh món ăn, streaming AI, refresh token, Qdrant thật, Docker Compose chưa chạy thử) giữ nguyên.

---

# Báo cáo triển khai v1 (7 giai đoạn theo MASTER PROMPT)

Báo cáo theo 7 giai đoạn bắt buộc trong MASTER PROMPT.docx, kèm danh sách file đã tạo và phần còn thiếu.

## Giai đoạn 1 – Phân tích, kiến trúc, database, cấu trúc thư mục, môi trường

**Đã làm**

- Đọc và phân tích yêu cầu trong `MASTER PROMPT.docx` (13 mục, 10 module chức năng, 19 bảng).
- Thiết kế kiến trúc: xem `docs/ARCHITECTURE.md` (sơ đồ thành phần, luồng dữ liệu, sơ đồ thư mục).
- Thiết kế database: xem `docs/DATABASE.md` (ERD Mermaid, PK/FK, kiểu dữ liệu, index, quy tắc).
- Tạo cấu trúc thư mục backend (app/api, core, db, models, schemas, repositories, services, ai, rag, ocr, utils, alembic, seed, tests) và frontend (components, pages, layouts, services, hooks, context, types, utils).
- Thiết lập môi trường: `backend/requirements.txt`, `backend/.env.example`, `.env.example` gốc, `.gitignore`, `.dockerignore`, `Dockerfile`, `docker-compose.yml`, `docker/nginx.conf`.
- Alembic: `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, migration `262db08d0b87_initial_schema.py` (19 bảng) – đã chạy thử `alembic upgrade head` trên SQLite tạm: OK.

**File chính**: `backend/app/models/*.py`, `backend/alembic/**`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`.

## Giai đoạn 2 – Backend: database, authentication, API giao dịch & ngân sách

**Đã làm**

- 19 model SQLAlchemy 2 (Mapped/mapped_column), tiền `Numeric(15,2)`, index, unique constraint.
- Auth: đăng ký (bcrypt, tạo UserSettings + 10 danh mục mặc định), đăng nhập, đăng xuất, `/me`, JWT HS256, hạn token cấu hình.
- Người dùng: hồ sơ, avatar (upload ≤2MB, JPG/PNG/WEBP), đổi mật khẩu, cài đặt (thu nhập, mục tiêu tiết kiệm, phong cách AI, ngân sách ăn uống, sở thích, dark mode).
- Danh mục: 10 mặc định + tùy chỉnh (không sửa/xóa mặc định; chặn xóa khi đang dùng).
- Giao dịch: CRUD, tìm kiếm theo tên/ghi chú, lọc loại/danh mục/khoảng ngày/khoảng tiền, sắp xếp, phân trang, tổng thu/chi theo bộ lọc; kiểm tra danh mục đúng loại; tự sinh cảnh báo sau khi thêm/sửa.
- Ngân sách: thiết lập theo tháng & danh mục (hoặc tổng), chặn trùng, tính `spent/remaining/percent/status` bằng Decimal, ngưỡng 80/90/100%, so sánh nhiều tháng.
- Dashboard & báo cáo: tổng thu/chi/số dư/tỷ lệ tiết kiệm, chuỗi 6 tháng, chi theo danh mục, so sánh tháng trước, top danh mục, giao dịch gần đây, cảnh báo ngân sách; báo cáo theo khoảng ngày (daily/monthly/top expenses).
- Mục tiêu tiết kiệm: CRUD + tiến độ + số tiền cần tiết kiệm/tháng.
- Cảnh báo: 5 loại quy tắc backend (ngưỡng ngân sách, chi ăn uống tăng bất thường, giao dịch lớn so với trung vị, tần suất chi tiêu tăng, nguy cơ hết ngân sách trước cuối tháng), `dedup_key` chống trùng, đánh dấu đã đọc, xóa.
- Seed dữ liệu demo: `backend/seed/seed_demo.py` (tài khoản demo, giao dịch, ngân sách, mục tiêu, thực phẩm, món ăn, cảnh báo).

**Kiểm thử**: `pytest` – 78 test pass (xem giai đoạn 7).

## Giai đoạn 3 – Frontend: Dashboard, giao dịch, ngân sách, báo cáo

**Đã làm**

- React 18 + Vite + TypeScript + Ant Design 5 + Recharts + React Router + React Hook Form/Zod + Axios.
- Layout SaaS: Sider điều hướng (responsive, thu gọn trên mobile), Header (avatar, tên, email, đổi dark/light, chuông cảnh báo chưa đọc, menu tài khoản).
- 12 trang: Đăng nhập, Đăng ký, Tổng quan, Giao dịch, Ngân sách, Báo cáo, Mục tiêu tiết kiệm, Cảnh báo, AI Chatbot, Gợi ý bữa ăn, Thực phẩm & món ăn, Danh sách đi chợ, Quét hóa đơn, Cài đặt (mỗi module một trang riêng, không gộp).
- Dashboard: 4 thẻ chỉ số, biểu đồ cột thu chi 6 tháng, biểu đồ tròn theo danh mục, tiến độ ngân sách, giao dịch gần đây, top danh mục, truy cập nhanh.
- Giao dịch: bộ lọc đầy đủ, bảng có phân trang, modal thêm/sửa validate, Popconfirm xóa, thống kê theo bộ lọc, hỗ trợ `?new=1` để mở nhanh modal.
- Ngân sách: thẻ tổng quan, bảng tiến độ + trạng thái + ngưỡng, biểu đồ so sánh 4 tháng, modal thêm/sửa.
- Báo cáo: chọn khoảng ngày, biểu đồ tháng, tròn danh mục, area theo ngày, top khoản chi, line số dư, xuất CSV.
- Mục tiêu tiết kiệm: card tiến độ dashboard, tính tiền cần/tháng, nút "AI đề xuất kế hoạch tiết kiệm".
- Cảnh báo: lọc tất cả/chưa đọc, đánh dấu đã đọc/tất cả, xóa.
- Cài đặt: hồ sơ, avatar, đổi mật khẩu, cài đặt tài chính/AI, dark mode, quản lý danh mục, trạng thái dịch vụ AI/OCR/RAG.
- Trạng thái: loading (Skeleton/Spin/loading table), empty state, error state, toast (`App.useApp().message`), modal xác nhận khi xóa, responsive.
- `AuthContext` (user, settings, theme), `AlertsContext` (số chưa đọc), `useApi` hook.

**Kiểm tra**: `tsc` không lỗi; bundle bằng Vite/esbuild thành công (xem giai đoạn 7).

## Giai đoạn 4 – Tích hợp Ollama, chatbot, prompt engineering, RAG Qdrant

**Đã làm**

- `app/ai/ollama_client.py`: client httpx tới `/api/chat`, `/api/embed`, `/api/tags`; `OllamaUnavailable` khi lỗi; bật `think:false` cho Qwen3; `extract_json` bóc JSON khỏi phản hồi; `stream_chat` (dự phòng).
- `app/ai/prompts.py`: 3 phong cách (Nhẹ nhàng / Thẳng thắn / Nghiêm khắc) + quy tắc bắt buộc (chỉ dùng số liệu thật, không bịa, không tự giao dịch, phân biệt thực tế/ước tính, trả JSON `{"answer": "..."}`).
- `app/ai/finance_context.py`: ngữ cảnh tài chính thực tế (thu/chi/số dư/tỷ lệ tiết kiệm, tháng trước, chi theo danh mục 2 tháng, ngân sách đã tính, mục tiêu, 12 giao dịch gần nhất).
- Chatbot: lưu hội thoại/tin nhắn, tạo cuộc trò chuyện mới, xóa, lịch sử; fallback bằng bảng số liệu backend khi Ollama lỗi; trả `ai_available`, `fallback`, `persona`; UI hiển thị trạng thái dịch vụ, gợi ý câu hỏi, nguồn RAG, spinner chờ.
- RAG: `app/rag/qdrant_rest.py` (REST thuần + LocalVectorStore fallback), `app/rag/service.py` (build_documents, reindex, retrieve); embedding `bge-m3`; endpoint `/api/ai/rag/reindex`, `/api/ai/rag/search`; nút "Lập chỉ mục RAG" trên UI.
- Kiểm thử: chat với Ollama thật trả lời tiếng Việt đúng số liệu (đã chạy smoke test: `ai_available=true`); test mock kiểm tra prompt chứa số liệu thật và đúng phong cách; test fallback khi Ollama lỗi.
- RAG: đã reindex thành công bằng `bge-m3` với fallback local (`backend: "local"`, 42 tài liệu).

## Giai đoạn 5 – Module thực đơn, quản lý thực phẩm, danh sách đi chợ

**Đã làm**

- Thực phẩm: CRUD, nhóm, dinh dưỡng, lịch sử giá (`food_prices`), cập nhật giá kèm nguồn & cờ ước tính, import CSV (tạo mới/cập nhật/không trùng), danh sách nhóm.
- Món ăn: CRUD, nguyên liệu gắn `product_id`, các bước chế biến, tags, dinh dưỡng, ảnh; chi phí ước tính tự động = Σ(giá × số lượng); cảnh báo giá ước tính khi thiếu giá.
- Thuật toán thực đơn (`services/meal.py`): pool theo loại bữa/không thích/thời gian nấu; xếp 1/3/7 ngày × bữa sáng/trưa/tối; ưu tiên AI (nếu bật) → ngân sách ngày → nguyên liệu sẵn có → tránh lặp → sở thích → rẻ; kiểm tra tổng ≤ ngân sách; món tùy chỉnh khi thiếu dữ liệu.
- Tùy chọn `use_ai`: Ollama gợi ý thứ tự món trong tập món đã có, backend áp dụng và tính lại chi phí; lỗi Ollama không làm hỏng yêu cầu.
- Đổi món từng bữa (tính lại chi phí), xóa thực đơn.
- Danh sách đi chợ: tạo từ thực đơn (gộp nguyên liệu theo sản phẩm/đơn vị/tên, nhân khẩu phần, gắn giá DB, cờ ước tính), CRUD mục, tick đã mua, sửa giá (bỏ cờ ước tính), tổng cập nhật.
- UI: trang Gợi ý bữa ăn (form cấu hình đầy đủ, danh sách thực đơn, xem theo ngày/bữa, đổi món, tạo danh sách đi chợ), trang Thực phẩm & món ăn (2 tab, modal chi tiết/CRUD/import CSV/cập nhật giá), trang Danh sách đi chợ.

## Giai đoạn 6 – PaddleOCR và quy trình quét hóa đơn

**Đã làm**

- `app/ocr/preprocess.py`: OpenCV – đọc ảnh, EXIF, resize, phát hiện tờ hóa đơn (4 góc) + cắt phẳng, đo độ mờ (Laplacian), ước lượng & sửa nghiêng (Hough), CLAHE, khử nhiễu, đảo màu nếu tối, làm phẳng nền, làm sắc nét; trả cảnh báo.
- `app/ocr/engine.py`: ưu tiên PaddleOCR (qua `rapidocr-onnxruntime`), dự phòng Tesseract, báo `OcrUnavailable` rõ ràng.
- `app/ocr/extractor.py`: Qwen3 trích xuất JSON có cấu trúc (cửa hàng, ngày, items, tổng); parser quy tắc dự phòng khi Ollama lỗi; `validate_totals` kiểm tra SL×đơn giá, tổng hóa đơn, thiếu tổng.
- `app/services/receipt.py`: validate upload (loại, kích thước, đọc được ảnh), lưu ảnh đã xử lý vào `uploads/{user_id}/`, hash SHA-256 chống trùng, lưu `Receipt` (pending) + items, trả `extracted/warnings/duplicate/ai_used`; sửa hóa đơn trước xác nhận; **chỉ tạo giao dịch khi xác nhận** (`source=ocr`, `receipt_id`); chặn xác nhận trùng (409); hủy hóa đơn.
- API: `/api/receipts/scan`, `GET/PUT /api/receipts/{id}`, `/confirm`, `/discard`.
- UI Quét hóa đơn: upload ảnh, danh sách hóa đơn, modal kiểm tra (ảnh gốc, OCR thô, form sửa cửa hàng/ngày/tổng/danh mục/ghi chú, bảng sản phẩm sửa được, thêm/xóa dòng, tổng dòng), cảnh báo, nút lưu nháp / xác nhận, xem ảnh lớn.
- Đã test thực tế: ảnh hóa đơn mẫu 760×820 tiếng Việt không dấu → PaddleOCR đọc được → tạo receipt pending → sửa → xác nhận → giao dịch xuất hiện (xem `docs/REPORT.md` mục kết quả smoke test).

## Giai đoạn 7 – Cảnh báo, mục tiêu tiết kiệm, kiểm thử, sửa lỗi, hoàn thiện

**Đã làm**

- Cảnh báo (đã ở giai đoạn 2) + UI trang Cảnh báo, chuông header, cảnh báo trên Dashboard.
- Mục tiêu tiết kiệm + AI đề xuất kế hoạch (`POST /api/savings-goals/{id}/plan`, fallback số liệu backend).
- Test: 78 test pytest (unit + integration + AI/meal/receipt với Ollama mock), `scripts/smoke_test.py` end-to-end.
- Sửa lỗi phát hiện trong quá trình chạy thật:
  - `preprocess.py`: `cv2.HoughLinesP` trả mảng khác shape giữa các phiên bản OpenCV → `reshape(-1, 4)`; thêm import `PIL.Image`.
  - `extractor.py`: regex tiền không nhận số ngắn (VD `2`) → sửa `MONEY_RE`.
  - `recipes.py`/`receipt.py`/`receipts.py`: cập nhật collection qua quan hệ (`recipe.ingredients.append`, `receipt.items.append`, `shopping.items.append`) để tránh stale relationship khi trả response ngay sau khi thêm.
  - Cảnh báo giao dịch lớn: chuyển từ trung bình cộng sang **trung vị** để giao dịch lớn không tự "kéo" ngưỡng lên.
  - Chatbot: Qwen3:4B chèn suy luận tiếng Anh vào câu trả lời → thêm `think:false` + `format:"json"` + yêu cầu `{"answer": "..."}`; `OLLAMA_TIMEOUT` 240s, `OLLAMA_EMBED_TIMEOUT` 300s để chờ Ollama tải embedding model lần đầu.
  - `Settings.BASE_DIR` bổ sung (lifespan dùng cho vector store local).
- Frontend: sửa type `parser` của InputNumber cho `tsc`; cài `@types/node`; build thử bằng esbuild (Vite CLI bị sandbox chặn tiến trình con esbuild trong môi trường này).

## Kết quả kiểm thử (tại thời điểm báo cáo)

| Hạng mục | Kết quả |
|---|---|
| `pytest tests -q` | **78 passed** (48s) |
| `tsc -b` (frontend) | 0 lỗi |
| Build frontend (esbuild/Vite) | Thành công, `dist/index.html` + assets |
| Alembic upgrade trên SQLite mới | Thành công (19 bảng) |
| Seed demo | Thành công (24 thực phẩm, 14 món, 24 giao dịch, 13 ngân sách, 2 mục tiêu, 9 cảnh báo) |
| Smoke test end-to-end (backend + Ollama + OCR thật) | **42 đạt / 0 lỗi** (xem `docs/smoke_test_result.txt`) |
| Chatbot với Ollama thật (`qwen3:4b`) | Trả lời tiếng Việt đúng số liệu (thu 8.000.000, chi 4.615.000, tiết kiệm 42,3%) |
| OCR ảnh mẫu (PaddleOCR + Qwen) | `engine=paddleocr`, `ai_used=true`, cửa hàng `BACHHOAXANH`, tổng 71.000; cảnh báo sai dòng được phát hiện |
| RAG reindex (`bge-m3`, fallback local) | `{"indexed": 42, "backend": "local"}` |
| AI đề xuất kế hoạch tiết kiệm | `POST /api/savings-goals/{id}/plan` trả kế hoạch tiếng Việt (`ai_available=true`, ~97s) |
| Backend phục vụ frontend build | `http://127.0.0.1:5173` → index 200, JS asset 200, proxy `/api/health` 200 |

## Danh sách file đã tạo (nhóm chính)

**Backend**

- `app/main.py`; `app/core/{config,security,deps,logging}.py`; `app/db/{base,session}.py`
- `app/models/{user,finance,receipt,food,meal,chatbot,__init__}.py`
- `app/schemas/{common,user,finance,more}.py`
- `app/services/{finance,food,meal,receipt}.py`
- `app/ai/{ollama_client,prompts,finance_context}.py`
- `app/rag/{qdrant_rest,service}.py`
- `app/ocr/{preprocess,engine,extractor}.py`
- `app/api/v1/router.py`; `app/api/v1/endpoints/{auth,users,transactions,budgets,reports,ai,food_products,recipes,meal_plans,receipts}.py`
- `alembic.ini`; `alembic/env.py`; `alembic/script.py.mako`; `alembic/versions/262db08d0b87_initial_schema.py`
- `seed/seed_demo.py`; `seed/foods_sample.csv`
- `tests/{conftest,test_finance_unit,test_api_integration,test_ai_meal}.py`
- `requirements.txt`; `.env.example`

**Frontend**

- `src/main.tsx`, `src/App.tsx`, `src/styles.css`, `src/vite-env.d.ts`
- `src/layouts/MainLayout.tsx`
- `src/pages/{LoginPage,RegisterPage,DashboardPage,TransactionsPage,BudgetsPage,ReportsPage,SavingsGoalsPage,AlertsPage,ChatbotPage,MealPlansPage,FoodsPage,ShoppingListsPage,ReceiptsPage,SettingsPage}.tsx`
- `src/services/{http,api}.ts`; `src/hooks/useApi.ts`; `src/context/{AuthContext,AlertsContext}.tsx`
- `src/types/index.ts`; `src/utils/format.ts`
- `package.json`, `vite.config.ts`, `tsconfig.json`, `tsconfig.node.json`, `index.html`, `.env.example`

**Khác**: `scripts/{smoke_test,serve_frontend}.py`; `Dockerfile`; `docker-compose.yml`; `docker/nginx.conf`; `.env.example`; `.gitignore`; `.dockerignore`; `README.md`; `docs/{ARCHITECTURE,DATABASE,API,REPORT,HUONG_DAN_CAI_DAT}.md`.

## Phần còn thiếu / hạn chế (trung thực)

1. **Crawler giá tự động** (Bách Hóa Xanh...): chưa triển khai; dùng CSV/nhập tay để không vi phạm cơ chế bảo vệ website. Có thể bổ sung script gọi API công khai được phép.
2. **Hình ảnh món ăn**: có trường `image_url`, seed để trống; chưa có ảnh thật trong repo.
3. **Dinh dưỡng món ăn**: nhập tay/seed, chưa tự tính từ nguyên liệu.
4. **Streaming câu trả lời AI**: chưa stream token trên UI (Ollama local chậm trên CPU).
5. **Refresh token / thu hồi token / rate limiting**: chưa có.
6. **Vai trò admin**: chưa có; danh mục mặc định chỉ đọc.
7. **Qdrant thật**: chưa chạy thử trong môi trường này (không có Docker daemon); đã test fallback local. Endpoint `/api/ai/rag/reindex` sẽ trả `backend:"qdrant"` khi Qdrant chạy.
8. **Docker Compose**: chưa chạy thử do thiếu Docker daemon; cấu hình theo tài liệu chính thức (nginx phục vụ `frontend/dist` đã build sẵn).
9. **Tesseract**: không có sẵn trong môi trường; đã có code nhánh nhưng chưa test thực tế.
10. **OCR độ chính xác**: PaddleOCR nhận dạng tốt văn bản không dấu; hóa đơn tiếng Việt có dấu/chữ nhỏ có thể sai — đã có bước người dùng kiểm tra & sửa trước khi xác nhận (đúng yêu cầu).
11. **Kiểm thử UI tự động**: Chrome headless không khởi chạy được trong môi trường sandbox (thiếu quyền tiến trình con); đã kiểm tra bằng `tsc`, build bundle, và kiểm tra HTTP thủ công (index.html, assets, proxy /api).
12. **Model mặc định**: Qwen3:4B chạy CPU ~40–90s/câu trả lời sau khi nạp; nếu máy có GPU, Ollama tự tăng tốc.
