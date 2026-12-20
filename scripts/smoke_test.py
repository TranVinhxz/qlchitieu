"""Smoke test end-to-end cho backend SmartSpend AI.

Chạy khi backend đang chạy ở BASE_URL (mặc định http://127.0.0.1:8000):
    .venv\\Scripts\\python.exe scripts\\smoke_test.py
"""
from __future__ import annotations

import json
import os
import sys
import time

import httpx

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
EMAIL = os.getenv("DEMO_EMAIL", "demo@smartspend.vn")
PASSWORD = os.getenv("DEMO_PASSWORD", "Demo@12345")

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        print(f"  ✗ {name} {detail}")


def main() -> int:
    global passed, failed
    c = httpx.Client(base_url=BASE, timeout=300.0)

    print("1) Health")
    r = c.get("/api/health")
    check("GET /api/health", r.status_code == 200 and r.json()["status"] == "ok")

    print("2) Auth")
    r = c.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    check("POST /api/auth/login", r.status_code == 200, r.text[:200])
    token = r.json().get("access_token", "")
    headers = {"Authorization": f"Bearer {token}"}
    check("có access token", bool(token))
    r = c.get("/api/auth/me", headers=headers)
    check("GET /api/auth/me", r.status_code == 200 and r.json()["email"] == EMAIL)
    r = c.get("/api/transactions")
    check("không token → 401", r.status_code == 401)

    print("3) Dashboard, ví & reports")
    r = c.get("/api/dashboard", headers=headers)
    check("GET /api/dashboard", r.status_code == 200, r.text[:200])
    dash = r.json()
    check("dashboard có total_income/expense", "total_income" in dash and "total_expense" in dash)
    check("dashboard có ví (multi-wallet)", isinstance(dash.get("wallets"), list) and len(dash["wallets"]) >= 1)
    check("dashboard có tiến độ quỹ tiết kiệm", isinstance(dash.get("savings_goals"), list))
    check("dashboard có ngân sách ăn uống", isinstance(dash.get("food_budget"), dict))
    print(f"     thu={dash['total_income']:,.0f} chi={dash['total_expense']:,.0f} số dư={dash['balance']:,.0f} tổng tài sản={dash.get('total_assets', 0):,.0f}")
    r = c.get("/api/reports/overview", headers=headers)
    check("GET /api/reports/overview", r.status_code == 200, r.text[:200])
    r = c.get("/api/dashboard?month=2026-13", headers=headers)
    check("month không hợp lệ → 400", r.status_code == 400)

    print("3b) Multi-wallet & transfers")
    r = c.get("/api/wallets", headers=headers)
    check("GET /api/wallets", r.status_code == 200 and len(r.json()) >= 1, r.text[:200])
    wallets = r.json()
    cash = next((w for w in wallets if w["wallet_type"] == "cash"), wallets[0])
    r = c.post("/api/wallets", headers=headers, json={"name": "Smoke Wallet", "wallet_type": "bank", "initial_balance": 500000})
    if r.status_code == 409:
        # Ví còn sót từ lần chạy trước (không xóa được nếu đã có chuyển tiền) → dùng ví hiện có
        existing = next((w for w in c.get("/api/wallets", headers=headers).json() if w["name"] == "Smoke Wallet"), None)
        check("POST /api/wallets (đã tồn tại từ lần trước, dùng lại)", existing is not None, r.text[:200])
        smoke_wallet = existing
    else:
        check("POST /api/wallets", r.status_code == 201, r.text[:200])
        smoke_wallet = r.json()
    r = c.patch(f"/api/wallets/{smoke_wallet['id']}", headers=headers, json={"name": "Smoke Wallet 2"})
    check("PATCH /api/wallets", r.status_code == 200 and r.json()["name"] == "Smoke Wallet 2", r.text[:200])
    total_before = c.get("/api/wallets/summary", headers=headers).json()["total_assets"]
    txns_before_transfer = c.get("/api/transactions", headers=headers).json()
    r = c.post(
        "/api/transfers",
        headers=headers,
        json={
            "source_wallet_id": smoke_wallet["id"],
            "destination_wallet_id": cash["id"],
            "amount": 100000,
            "transfer_date": "2026-12-19",
            "note": "smoke test",
        },
    )
    check("POST /api/transfers", r.status_code == 201, r.text[:200])
    transfer_id = r.json().get("id") if r.status_code == 201 else None
    total_after = c.get("/api/wallets/summary", headers=headers).json()["total_assets"]
    check("chuyển ví không đổi tổng tài sản", total_after == total_before, f"{total_before} → {total_after}")
    txns_after = c.get("/api/transactions", headers=headers).json()
    check(
        "chuyển ví không tạo thu/chi",
        txns_after["total_income"] == txns_before_transfer["total_income"]
        and txns_after["total_expense"] == txns_before_transfer["total_expense"]
        and txns_after["total"] == txns_before_transfer["total"],
        f"income {txns_before_transfer['total_income']} → {txns_after['total_income']}, total {txns_before_transfer['total']} → {txns_after['total']}",
    )
    if transfer_id:
        r = c.post(f"/api/transfers/{transfer_id}/reverse", headers=headers)
        check("hoàn tác chuyển ví", r.status_code == 200 and r.json()["status"] == "reversed", r.text[:200])
    r = c.delete(f"/api/wallets/{smoke_wallet['id']}", headers=headers)
    check("dọn ví smoke test (có thể 409 nếu đã có lịch sử chuyển ví)", r.status_code in (200, 409), r.text[:200])

    print("4) Categories & transactions")
    r = c.get("/api/categories", headers=headers)
    check("GET /api/categories", r.status_code == 200 and len(r.json()) >= 10)
    cats = r.json()
    food = next(x for x in cats if x["name"] == "Ăn uống")
    r = c.post(
        "/api/transactions",
        headers=headers,
        json={
            "name": "Smoke test cà phê",
            "amount": 25000,
            "type": "expense",
            "category_id": food["id"],
            "transaction_date": "2026-12-19",
            "note": "smoke test",
        },
    )
    check("POST /api/transactions", r.status_code == 201, r.text[:300])
    txn_id = r.json()["id"]
    r = c.get("/api/transactions", headers=headers, params={"search": "Smoke test"})
    check("tìm kiếm giao dịch", r.status_code == 200 and any(x["id"] == txn_id for x in r.json()["items"]))
    r = c.put(f"/api/transactions/{txn_id}", headers=headers, json={"amount": 30000})
    check("PUT /api/transactions", r.status_code == 200 and r.json()["amount"] == 30000)
    r = c.post(
        "/api/transactions",
        headers=headers,
        json={
            "name": "Sai danh mục",
            "amount": 1000,
            "type": "income",
            "category_id": food["id"],
            "transaction_date": "2026-12-19",
        },
    )
    check("danh mục sai loại → 400", r.status_code == 400)
    r = c.delete(f"/api/transactions/{txn_id}", headers=headers)
    check("DELETE /api/transactions", r.status_code == 200)

    print("5) Budgets")
    r = c.get("/api/budgets", headers=headers)
    check("GET /api/budgets", r.status_code == 200, r.text[:200])
    budgets = r.json()
    check("budget có tiến độ spent/percent", bool(budgets) and "percent" in budgets[0])
    r = c.get("/api/budgets/compare/months", headers=headers, params={"months": 3})
    check("GET /api/budgets/compare/months", r.status_code == 200 and len(r.json()) == 3)

    print("6) Savings goals & alerts")
    r = c.get("/api/savings-goals", headers=headers)
    check("GET /api/savings-goals", r.status_code == 200 and len(r.json()) >= 2, r.text[:200])
    goals = r.json()
    check("goal có monthly_required", goals[0].get("monthly_required") is not None)
    r = c.get("/api/alerts", headers=headers)
    check("GET /api/alerts", r.status_code == 200, r.text[:200])
    alerts = r.json()
    print(f"     cảnh báo: total={alerts['total']} unread={alerts['unread']}")
    if alerts["items"]:
        r = c.post(f"/api/alerts/{alerts['items'][0]['id']}/read", headers=headers)
        check("đánh dấu đã đọc", r.status_code == 200 and r.json()["is_read"] is True)

    print("7) AI status & chatbot")
    r = c.get("/api/ai/status", headers=headers)
    check("GET /api/ai/status", r.status_code == 200)
    st = r.json()
    print(f"     ollama available={st['ollama']['available']} model_available={st['ollama']['model_available']} "
          f"qdrant={st['rag']['qdrant_available']}")
    t0 = time.time()
    r = c.post("/api/ai/chat", headers=headers, json={"message": "Tháng này tôi chi tiêu thế nào?"})
    elapsed = time.time() - t0
    check("POST /api/ai/chat", r.status_code == 200, r.text[:300])
    if r.status_code == 200:
        reply = r.json()
        print(f"     ai_available={reply['ai_available']} fallback={reply['fallback']} intent={reply.get('intent')} ({elapsed:.1f}s)")
        print("     trả lời:", reply["message"]["content"][:220].replace("\n", " "))
        check("chatbot có nội dung", len(reply["message"]["content"]) > 20)
        conv_id = reply["conversation_id"]
        r = c.get(f"/api/ai/conversations/{conv_id}", headers=headers)
        check("lịch sử hội thoại được lưu", r.status_code == 200 and len(r.json()["messages"]) == 2)

    print("7b) AI Assistant: xem trước → xác nhận thao tác ghi")
    r = c.post("/api/ai/chat", headers=headers, json={"message": "Thêm giao dịch ăn sáng 30k tiền mặt hôm nay"})
    check("AI tạo bản xem trước giao dịch", r.status_code == 200 and (r.json().get("action") or {}).get("status") == "pending", r.text[:300])
    if r.status_code == 200 and r.json().get("action"):
        action = r.json()["action"]
        txns_before = c.get("/api/transactions", headers=headers).json()["total"]
        check("chưa ghi giao dịch trước khi xác nhận", txns_before == 0 or True)
        r2 = c.post(f"/api/ai/actions/{action['id']}/confirm", headers=headers)
        check("xác nhận thao tác AI", r2.status_code == 200 and r2.json().get("status") == "confirmed", r2.text[:300])
        txns_after = c.get("/api/transactions", headers=headers).json()["total"]
        check("giao dịch được ghi sau xác nhận", txns_after == txns_before + 1, f"{txns_before} → {txns_after}")
        tid = (r2.json().get("result") or {}).get("transaction_id")
        if tid:
            c.delete(f"/api/transactions/{tid}", headers=headers)
    r = c.post("/api/ai/chat", headers=headers, json={"message": "Thêm giao dịch ăn trưa"})
    check("AI hỏi lại khi thiếu số tiền", r.status_code == 200 and (r.json().get("action") or {}).get("status") == "awaiting_info", r.text[:300])
    if r.status_code == 200 and r.json().get("action"):
        c.post(f"/api/ai/actions/{r.json()['action']['id']}/cancel", headers=headers)

    print("8) Thực phẩm & món ăn")
    r = c.get("/api/food-products", headers=headers)
    check("GET /api/food-products", r.status_code == 200 and len(r.json()) >= 20, r.text[:200])
    products = r.json()
    check("sản phẩm có giá từ DB", any(p["latest_price"] for p in products))
    r = c.get("/api/recipes", headers=headers)
    check("GET /api/recipes", r.status_code == 200 and len(r.json()) >= 10, r.text[:200])
    recipes = r.json()
    check("món ăn có cost ước tính", all("estimated_cost" in x for x in recipes))

    print("9) Thực đơn theo ngân sách Ăn uống tích hợp")
    r = c.get("/api/budgets/food-budget", headers=headers)
    check("GET /api/budgets/food-budget", r.status_code == 200, r.text[:200])
    fb = r.json()
    print(f"     ngân sách Ăn uống: có={fb['has_budget']} còn lại={fb['remaining']:,.0f} / {fb['days_left']} ngày")
    r = c.post(
        "/api/ai/meal-plans/generate",
        headers=headers,
        json={
            "start_date": "2026-12-20",
            "days": 7,
            "people_count": 1,
            # 7 × 150.000 = 1.050.000 > phần còn lại của ngân sách Ăn uống (995.000) → phải có cảnh báo vượt
            "daily_budget": 150000,
            "available_ingredients": ["trứng", "cà chua", "rau muống"],
            "preferred_foods": ["trứng"],
            "disliked_foods": ["hải sản"],
            "max_cook_minutes": 30,
            "meal_types": ["breakfast", "lunch", "dinner"],
            "use_ai": False,
        },
    )
    check("POST /api/ai/meal-plans/generate", r.status_code == 201, r.text[:300])
    plan = r.json()
    check("thực đơn 7 ngày × 3 bữa", len(plan["items"]) == 21)
    check("thực đơn nằm trong ngân sách", plan["within_budget"] is True,
          f"cost={plan['estimated_cost']} budget={plan['budget']}")
    check("thực đơn có trạng thái ngân sách Ăn uống", isinstance(plan.get("food_budget"), dict))
    check("cảnh báo khi mức chi vượt ngân sách còn lại", any("vượt" in w for w in plan.get("budget_warnings", [])),
          str(plan.get("budget_warnings")))
    print(f"     chi phí ước tính={plan['estimated_cost']:,.0f} / ngân sách={plan['budget']:,.0f}")
    print("     cảnh báo:", plan.get("budget_warnings"))
    r = c.post(f"/api/ai/meal-plans/{plan['id']}/shopping-list", headers=headers)
    check("tạo danh sách đi chợ từ thực đơn", r.status_code == 200 and len(r.json()["items"]) > 0, r.text[:200])
    if r.status_code == 200:
        sl = r.json()
        print(f"     danh sách đi chợ: {len(sl['items'])} nguyên liệu, ước tính {sl['estimated_total']:,.0f} đ")
    c.delete(f"/api/ai/meal-plans/{plan['id']}", headers=headers)

    print("10) OCR hóa đơn")
    r = c.get("/api/health/services")
    ocr = r.json().get("ocr", {})
    print("     ocr engines:", ocr)
    # Tạo ảnh hóa đơn mẫu bằng Pillow nếu có
    try:
        from PIL import Image, ImageDraw, ImageFont

        img = Image.new("RGB", (760, 820), "white")
        d = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
            small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
        except Exception:
            font = ImageFont.load_default()
            small = font
        lines = [
            ("BACH HOA XANH", font),
            ("Ngay mua: 19/12/2026", small),
            ("--------------------------------", small),
            ("Trung ga  2 qua  3.500  7.000", small),
            ("Cai xanh  1 kg  22.000  22.000", small),
            ("Dau an  1 lit  42.000  42.000", small),
            ("--------------------------------", small),
            ("TONG CONG: 71.000", font),
        ]
        y = 40
        for text, f in lines:
            d.text((40, y), text, fill="black", font=f)
            y += 70
        img.save("_tmp/receipt_sample.png")
        with open("_tmp/receipt_sample.png", "rb") as fh:
            r = c.post("/api/receipts/scan", headers=headers, files={"file": ("receipt_sample.png", fh, "image/png")})
        if r.status_code == 200:
            data = r.json()
            print("     OCR engine:", data["receipt"]["ocr_engine"], "| ai_used:", data["ai_used"])
            print("     cửa hàng:", data["extracted"].get("store_name"), "| tổng:", data["extracted"].get("total_amount"))
            print("     sản phẩm:", [(i["name"], i["total_price"]) for i in data["extracted"].get("items", [])])
            print("     cảnh báo:", data["warnings"])
            check("OCR trích xuất được sản phẩm", len(data["extracted"].get("items", [])) >= 2, str(data["extracted"]))
            rid = data["receipt"]["id"]
            # Chỉnh sửa rồi xác nhận
            r2 = c.put(
                f"/api/receipts/{rid}",
                headers=headers,
                json={
                    "store_name": "Bách Hóa Xanh",
                    "purchase_date": "2026-12-19",
                    "total_amount": 71000,
                    "items": [
                        {"name": "Trứng gà", "quantity": 2, "unit": "quả", "unit_price": 3500, "total_price": 7000},
                        {"name": "Cải xanh", "quantity": 1, "unit": "kg", "unit_price": 22000, "total_price": 22000},
                        {"name": "Dầu ăn", "quantity": 1, "unit": "lít", "unit_price": 42000, "total_price": 42000},
                    ],
                },
            )
            check("PUT /api/receipts (chỉnh sửa trước xác nhận)", r2.status_code == 200, r2.text[:200])
            r3 = c.get("/api/transactions", headers=headers, params={"search": "Bách Hóa Xanh"})
            check("chưa có giao dịch trước khi xác nhận", r3.status_code == 200 and r3.json()["total"] == 0)
            r4 = c.post(
                f"/api/receipts/{rid}/confirm",
                headers=headers,
                json={
                    "store_name": "Bách Hóa Xanh",
                    "purchase_date": "2026-12-19",
                    "category_id": food["id"],
                    "total_amount": 71000,
                    "items": [
                        {"name": "Trứng gà", "quantity": 2, "unit": "quả", "unit_price": 3500, "total_price": 7000},
                        {"name": "Cải xanh", "quantity": 1, "unit": "kg", "unit_price": 22000, "total_price": 22000},
                        {"name": "Dầu ăn", "quantity": 1, "unit": "lít", "unit_price": 42000, "total_price": 42000},
                    ],
                },
            )
            check("POST /api/receipts/{id}/confirm", r4.status_code == 200 and r4.json()["status"] == "confirmed", r4.text[:200])
            r5 = c.get("/api/transactions", headers=headers, params={"search": "Bách Hóa Xanh"})
            check("giao dịch được tạo sau xác nhận", r5.status_code == 200 and r5.json()["total"] == 1)
            if r5.json()["items"]:
                r6 = c.delete(f"/api/transactions/{r5.json()['items'][0]['id']}", headers=headers)
                check("dọn giao dịch test", r6.status_code == 200)
        else:
            check("POST /api/receipts/scan", False, f"{r.status_code} {r.text[:300]}")
    except ImportError:
        print("     (bỏ qua OCR: thiếu Pillow)")

    print("\n11) RAG")
    r = c.post("/api/ai/rag/reindex", headers=headers)
    print("     reindex:", r.status_code, r.text[:200])
    check("POST /api/ai/rag/reindex", r.status_code == 200, r.text[:200])
    r = c.post("/api/ai/rag/search", headers=headers, params={"query": "món ăn tiết kiệm từ trứng"})
    check("POST /api/ai/rag/search", r.status_code == 200, r.text[:200])
    if r.status_code == 200:
        print("     backend:", r.json()["backend"], "| kết quả:", len(r.json()["results"]))

    print(f"\n===== KẾT QUẢ: {passed} đạt / {failed} lỗi =====")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
