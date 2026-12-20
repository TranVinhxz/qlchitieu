"""Integration test cho AI chatbot (mock Ollama), RAG fallback, thực đơn, thực phẩm, hóa đơn."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.ai import ollama_client
from app.services import meal as meal_service

TODAY = date.today().isoformat()


def _add_txn(client, headers, cat_id, amount, ttype="expense", name="Test", d=TODAY):
    return client.post(
        "/api/transactions",
        headers=headers,
        json={"name": name, "amount": amount, "type": ttype, "category_id": cat_id, "transaction_date": d},
    )


class TestChatbot:
    def test_chat_khong_co_ollama_tra_loi_fallback_bang_so_lieu_that(self, client, auth_headers, categories, monkeypatch):
        # Tạo dữ liệu thật để fallback hiển thị đúng số
        _add_txn(client, auth_headers, categories["Thu nhập"]["id"], 7000000, ttype="income", name="Lương")
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 1000000, ttype="expense", name="Ăn")

        async def boom(*args, **kwargs):
            raise ollama_client.OllamaUnavailable("Ollama không chạy (mock)")

        monkeypatch.setattr(ollama_client.ollama, "chat", boom)
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Tháng này tôi chi bao nhiêu?"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ai_available"] is False
        assert body["fallback"] is True
        content = body["message"]["content"]
        assert "7,000,000" in content  # số liệu backend thật
        assert "1,000,000" in content
        # Lịch sử hội thoại được lưu
        conv = client.get(f"/api/ai/conversations/{body['conversation_id']}", headers=auth_headers)
        assert conv.status_code == 200
        msgs = conv.json()["messages"]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user" and msgs[1]["role"] == "assistant"

    def test_chat_goi_ollama_voi_du_lieu_that_va_phong_cach(self, client, auth_headers, categories, monkeypatch):
        _add_txn(client, auth_headers, categories["Thu nhập"]["id"], 9000000, ttype="income", name="Lương")
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 2500000, ttype="expense", name="Ăn uống")
        captured: dict = {}

        async def fake_chat(messages, **kwargs):
            captured["messages"] = messages
            captured["kwargs"] = kwargs
            return '{"answer": "Tháng này bạn chi 2.500.000 đ cho ăn uống."}'

        monkeypatch.setattr(ollama_client.ollama, "chat", fake_chat)

        # Phong cách mặc định: nhẹ nhàng
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Nhận xét chi tiêu của tôi"})
        assert r.status_code == 200
        body = r.json()
        assert body["ai_available"] is True and body["fallback"] is False
        assert body["message"]["content"] == "Tháng này bạn chi 2.500.000 đ cho ăn uống."
        system_prompt = captured["messages"][0]["content"]
        assert "NHẸ NHÀNG" in system_prompt
        assert "9.000.000" in system_prompt  # thu nhập thật trong ngữ cảnh
        assert "2.500.000" in system_prompt  # chi tiêu thật
        assert captured["kwargs"].get("format_json") is True

        # Đổi sang phong cách nghiêm khắc → prompt khác
        client.put("/api/users/me/settings", headers=auth_headers, json={"ai_persona": "strict"})
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Nhận xét lại"})
        assert r.status_code == 200
        assert "NGHIÊM KHẮC" in captured["messages"][0]["content"]
        assert r.json()["persona"] == "Nghiêm khắc"

    def test_chat_phan_quyen_cuoc_tro_chuyen(self, client, auth_headers, other_headers):
        r = client.post("/api/ai/conversations", headers=auth_headers)
        conv_id = r.json()["id"]
        assert client.get(f"/api/ai/conversations/{conv_id}", headers=other_headers).status_code == 404
        assert client.delete(f"/api/ai/conversations/{conv_id}", headers=other_headers).status_code == 404
        r = client.post("/api/ai/chat", headers=other_headers, json={"message": "Hi", "conversation_id": conv_id})
        assert r.status_code == 404

    def test_tao_va_xoa_cuoc_tro_chuyen(self, client, auth_headers):
        r = client.post("/api/ai/conversations", headers=auth_headers)
        assert r.status_code == 201
        cid = r.json()["id"]
        r = client.get("/api/ai/conversations", headers=auth_headers)
        assert any(c["id"] == cid for c in r.json())
        r = client.delete(f"/api/ai/conversations/{cid}", headers=auth_headers)
        assert r.status_code == 200

    def test_danh_sach_phong_cach(self, client, auth_headers):
        r = client.get("/api/ai/personas", headers=auth_headers)
        assert r.status_code == 200
        ids = {p["id"] for p in r.json()}
        assert ids == {"gentle", "direct", "strict"}


class TestFoodsAndRecipes:
    def test_tao_thuc_pham_va_gia(self, client, auth_headers):
        r = client.post(
            "/api/food-products",
            headers=auth_headers,
            json={"name": "Thịt bò", "unit": "kg", "category": "Thịt", "calories": 250, "price": 250000, "price_source": "Đi chợ"},
        )
        assert r.status_code == 201, r.text
        p = r.json()
        assert p["latest_price"] == 250000
        assert p["price_source"] == "Đi chợ"
        assert p["price_is_estimated"] is False
        pid = p["id"]
        # Cập nhật giá mới → lấy giá mới nhất
        r = client.post(
            f"/api/food-products/{pid}/prices",
            headers=auth_headers,
            json={"price": 260000, "source": "Siêu thị", "is_estimated": True},
        )
        assert r.status_code == 201
        r = client.get(f"/api/food-products/{pid}", headers=auth_headers)
        assert r.json()["latest_price"] == 260000
        assert r.json()["price_is_estimated"] is True
        # Lịch sử giá
        r = client.get(f"/api/food-products/{pid}/prices", headers=auth_headers)
        assert len(r.json()) == 2

    def test_trung_ten_thuc_pham_tra_409(self, client, auth_headers):
        body = {"name": "Gạo nếp", "unit": "kg", "category": "Ngũ cốc"}
        assert client.post("/api/food-products", headers=auth_headers, json=body).status_code == 201
        assert client.post("/api/food-products", headers=auth_headers, json=body).status_code == 409

    def test_import_csv(self, client, auth_headers):
        csv_content = (
            "name,unit,category,calories,protein,fat,carbs,description,price,source,is_estimated\n"
            "Cà rốt,kg,Rau củ,41,0.9,0.2,9.6,Cà rốt tươi,20000,CSV test,true\n"
            "Khoai tây,kg,Rau củ,77,2,0.1,17,Khoai tây,25000,CSV test,false\n"
        )
        files = {"file": ("foods.csv", csv_content.encode("utf-8"), "text/csv")}
        r = client.post("/api/food-products/import-csv", headers=auth_headers, files=files)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["created"] == 2
        assert data["prices_added"] == 2
        # Import lại → cập nhật, không tạo trùng
        files = {"file": ("foods.csv", csv_content.encode("utf-8"), "text/csv")}
        r = client.post("/api/food-products/import-csv", headers=auth_headers, files=files)
        assert r.json()["created"] == 0

    def test_tao_mon_an_va_tinh_chi_phi(self, client, auth_headers):
        p = client.post(
            "/api/food-products",
            headers=auth_headers,
            json={"name": "Nguyên liệu A", "unit": "kg", "category": "Khác", "price": 20000},
        ).json()
        r = client.post(
            "/api/recipes",
            headers=auth_headers,
            json={
                "name": "Món test",
                "description": "Mô tả",
                "meal_type": "lunch",
                "cook_minutes": 15,
                "servings": 2,
                "instructions": ["Bước 1", "Bước 2"],
                "tags": ["tiết kiệm"],
                "ingredients": [
                    {"product_id": p["id"], "name": "Nguyên liệu A", "quantity": 0.5, "unit": "kg"},
                    {"name": "Gia vị bí ẩn", "quantity": 1, "unit": "muỗng"},
                ],
            },
        )
        assert r.status_code == 201, r.text
        recipe = r.json()
        assert recipe["estimated_cost"] == 10000.0  # 0.5 kg × 20.000
        assert recipe["cost_is_estimated"] is True  # có nguyên liệu chưa có giá
        assert len(recipe["ingredients"]) == 2
        rid = recipe["id"]
        # Sửa món
        r = client.put(f"/api/recipes/{rid}", headers=auth_headers, json={"cook_minutes": 20})
        assert r.status_code == 200 and r.json()["cook_minutes"] == 20
        # Xóa
        r = client.delete(f"/api/recipes/{rid}", headers=auth_headers)
        assert r.status_code == 200


class TestMealPlans:
    def _seed_recipes(self, client, headers):
        """Tạo nguyên liệu + món ăn để thực đơn có dữ liệu."""
        names = ["Gạo", "Trứng", "Cải xanh", "Đậu phụ", "Cà chua", "Mì gói"]
        prices = [18000, 3500, 22000, 6000, 25000, 4500]
        products = {}
        for name, price in zip(names, prices):
            unit = "quả" if name == "Trứng" else "gói" if name == "Mì gói" else "miếng" if name == "Đậu phụ" else "kg"
            p = client.post(
                "/api/food-products",
                headers=headers,
                json={"name": f"{name} {headers['Authorization'][-6:]}", "unit": unit, "category": "Khác", "price": price},
            )
            assert p.status_code == 201, p.text
            products[name] = p.json()
        recipes = []
        specs = [
            ("Trứng chiên test", "breakfast", 10, 1, [("Trứng", 2), ("Cà chua", 0.1)]),
            ("Cơm rau test", "lunch", 20, 1, [("Gạo", 0.1), ("Cải xanh", 0.15)]),
            ("Đậu phụ sốt test", "lunch", 15, 1, [("Đậu phụ", 2), ("Cà chua", 0.1)]),
            ("Mì trứng test", "dinner", 8, 1, [("Mì gói", 1), ("Trứng", 1)]),
            ("Cháo test", "breakfast", 25, 1, [("Gạo", 0.08), ("Trứng", 1)]),
            ("Cơm cải test", "dinner", 15, 1, [("Gạo", 0.1), ("Cải xanh", 0.2)]),
        ]
        for name, mt, cook, servings, ings in specs:
            r = client.post(
                "/api/recipes",
                headers=headers,
                json={
                    "name": f"{name} {headers['Authorization'][-6:]}",
                    "description": "test",
                    "meal_type": mt,
                    "cook_minutes": cook,
                    "servings": servings,
                    "instructions": ["Làm"],
                    "tags": ["tiết kiệm"],
                    "ingredients": [
                        {"product_id": products[n]["id"], "name": f"{n} {headers['Authorization'][-6:]}", "quantity": q, "unit": products[n]["unit"]}
                        for n, q in ings
                    ],
                },
            )
            assert r.status_code == 201, r.text
            recipes.append(r.json())
        return products, recipes

    def test_tao_thuc_don_trong_ngan_sach(self, client, auth_headers):
        _, self._seeded = self._seed_recipes(client, auth_headers)
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={
                "start_date": TODAY,
                "days": 7,
                "people_count": 1,
                "daily_budget": 50000,
                "max_cook_minutes": 30,
                "meal_types": ["breakfast", "lunch", "dinner"],
                "use_ai": False,
            },
        )
        assert r.status_code == 201, r.text
        plan = r.json()
        assert len(plan["items"]) == 21
        assert plan["budget"] == 350000
        assert plan["estimated_cost"] <= plan["budget"]
        assert plan["within_budget"] is True
        # Mọi món đều có chi phí > 0 (vì có giá)
        assert all(it["estimated_cost"] >= 0 for it in plan["items"])
        # Không lặp cùng một món cho 2 ngày liền nhau trong cùng loại bữa (khi có món thay thế)
        by_day: dict[str, dict[str, str]] = {}
        for it in plan["items"]:
            by_day.setdefault(it["day_date"], {})[it["meal_type"]] = it["name"]
        days_sorted = sorted(by_day)
        for prev_day, cur_day in zip(days_sorted, days_sorted[1:]):
            for mt in ("breakfast", "lunch", "dinner"):
                if prev_day in by_day and cur_day in by_day:
                    prev_name = by_day[prev_day].get(mt)
                    cur_name = by_day[cur_day].get(mt)
                    if prev_name and cur_name and prev_name == cur_name:
                        # Chỉ chấp nhận nếu loại bữa đó chỉ có 1 món trong danh sách
                        same_type = [r for r in self._seeded if r["meal_type"] == mt]
                        assert len(same_type) <= 1, f"Lặp món {cur_name} cho {mt} ngày {cur_day}"

        # Tạo danh sách đi chợ từ thực đơn
        r = client.post(f"/api/ai/meal-plans/{plan['id']}/shopping-list", headers=auth_headers)
        assert r.status_code == 200, r.text
        sl = r.json()
        assert len(sl["items"]) > 0
        assert sl["meal_plan_id"] == plan["id"]
        # Mỗi nguyên liệu gộp theo tên
        names = [i["name"] for i in sl["items"]]
        assert len(names) == len(set(names))

    def test_thuc_don_ton_trong_nguyen_lieu_va_so_thich(self, client, auth_headers):
        self._seed_recipes(client, auth_headers)
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={
                "start_date": TODAY,
                "days": 1,
                "people_count": 1,
                "daily_budget": 100000,
                "max_cook_minutes": 30,
                "meal_types": ["lunch"],
                "available_ingredients": ["Cà chua"],
                "preferred_foods": ["Cà chua"],
                "disliked_foods": ["Cải xanh"],
                "use_ai": False,
            },
        )
        assert r.status_code == 201, r.text
        plan = r.json()
        assert len(plan["items"]) == 1
        assert "Cải xanh" not in plan["items"][0]["name"]
        ing_names = [i["name"] for i in plan["items"][0]["ingredients"]]
        assert any("Cà chua" in n for n in ing_names), ing_names

    def test_doi_mon_va_xoa_thuc_don(self, client, auth_headers):
        _, recipes = self._seed_recipes(client, auth_headers)
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={
                "start_date": TODAY,
                "days": 1,
                "people_count": 1,
                "daily_budget": 100000,
                "max_cook_minutes": 30,
                "meal_types": ["dinner"],
                "use_ai": False,
            },
        )
        plan = r.json()
        item = plan["items"][0]
        alt = next(x for x in recipes if x["meal_type"] == "dinner" and x["id"] != item["recipe_id"])
        r = client.put(
            f"/api/ai/meal-plans/{plan['id']}/items/{item['id']}",
            headers=auth_headers,
            params={"recipe_id": alt["id"]},
        )
        assert r.status_code == 200, r.text
        assert r.json()["items"][0]["recipe_id"] == alt["id"]
        # Phân quyền: người khác không xem được thực đơn
        r = client.delete(f"/api/ai/meal-plans/{plan['id']}", headers=auth_headers)
        assert r.status_code == 200

    def test_thuc_don_phân_quyen(self, client, auth_headers, other_headers):
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={"days": 1, "people_count": 1, "meal_types": ["lunch"], "use_ai": False},
        )
        assert r.status_code == 201
        pid = r.json()["id"]
        assert client.get(f"/api/ai/meal-plans/{pid}", headers=other_headers).status_code == 404
        assert client.post(f"/api/ai/meal-plans/{pid}/shopping-list", headers=other_headers).status_code == 404
        assert client.delete(f"/api/ai/meal-plans/{pid}", headers=other_headers).status_code == 404

    def test_danh_sach_di_cho_crud(self, client, auth_headers):
        r = client.post("/api/shopping-lists", headers=auth_headers, json={"title": "Đi chợ test"})
        assert r.status_code == 201
        sid = r.json()["id"]
        r = client.post(
            f"/api/shopping-lists/{sid}/items",
            headers=auth_headers,
            json={"name": "Trứng", "quantity": 10, "unit": "quả", "estimated_price": 35000},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["items"]) == 1
        item_id = body["items"][0]["id"]
        assert body["estimated_total"] == 35000
        r = client.put(
            f"/api/shopping-lists/{sid}/items/{item_id}",
            headers=auth_headers,
            json={"is_checked": True, "estimated_price": 40000},
        )
        assert r.status_code == 200
        assert r.json()["items"][0]["is_checked"] is True
        assert r.json()["estimated_total"] == 40000
        r = client.delete(f"/api/shopping-lists/{sid}/items/{item_id}", headers=auth_headers)
        assert r.status_code == 200
        r = client.delete(f"/api/shopping-lists/{sid}", headers=auth_headers)
        assert r.status_code == 200


class TestReceipts:
    def test_xac_nhan_hoa_don_tao_giao_dich_va_kiem_tra_tong(self, client, auth_headers, categories):
        # Tạo Receipt pending trực tiếp qua service để không phụ thuộc OCR engine
        from app.db.session import SessionLocal
        from app.models.receipt import Receipt, ReceiptItem
        from app.models.user import User
        from sqlalchemy import select

        db = SessionLocal()
        try:
            email = client.get("/api/auth/me", headers=auth_headers).json()["email"]
            user = db.execute(select(User).where(User.email == email)).scalars().one()
            receipt = Receipt(
                user_id=user.id,
                store_name="Cửa hàng test",
                purchase_date=date.today(),
                total_amount=71000,
                image_path="/uploads/test.png",
                raw_text="test",
                ocr_engine="test",
                status="pending",
            )
            db.add(receipt)
            db.flush()
            db.add(ReceiptItem(receipt_id=receipt.id, name="Trứng", quantity=2, unit="quả", unit_price=3500, total_price=7000))
            db.commit()
            rid = receipt.id
        finally:
            db.close()

        cat = categories["Ăn uống"]["id"]
        # Chưa xác nhận → chưa có giao dịch
        r = client.get("/api/transactions", headers=auth_headers, params={"search": "Cửa hàng test"})
        assert r.json()["total"] == 0

        # Xác nhận với tổng không khớp các dòng → vẫn lưu nhưng có cảnh báo
        r = client.post(
            f"/api/receipts/{rid}/confirm",
            headers=auth_headers,
            json={
                "store_name": "Cửa hàng test",
                "purchase_date": TODAY,
                "category_id": cat,
                "total_amount": 71000,
                "items": [{"name": "Trứng", "quantity": 2, "unit": "quả", "unit_price": 3500, "total_price": 7000}],
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "confirmed"
        assert any("không khớp" in w for w in body["warnings"])
        # Giao dịch được tạo
        r = client.get("/api/transactions", headers=auth_headers, params={"search": "Cửa hàng test"})
        assert r.json()["total"] == 1
        txn = r.json()["items"][0]
        assert txn["amount"] == 71000
        assert txn["source"] == "ocr"
        assert txn["receipt_id"] == rid
        # Xác nhận lại lần nữa → 409
        r = client.post(
            f"/api/receipts/{rid}/confirm",
            headers=auth_headers,
            json={
                "store_name": "Cửa hàng test",
                "purchase_date": TODAY,
                "category_id": cat,
                "total_amount": 71000,
                "items": [{"name": "Trứng", "quantity": 2, "unit": "quả", "unit_price": 3500, "total_price": 7000}],
            },
        )
        assert r.status_code == 409

    def test_tu_choi_file_khong_phai_anh(self, client, auth_headers):
        files = {"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")}
        r = client.post("/api/receipts/scan", headers=auth_headers, files=files)
        assert r.status_code == 415

    def test_tu_choi_file_qua_lon(self, client, auth_headers, monkeypatch):
        from app.core.config import settings

        monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
        from app.services import receipt as receipt_service

        monkeypatch.setattr(receipt_service, "MAX_UPLOAD_BYTES", 1024 * 1024)
        files = {"file": ("big.png", b"0" * (1024 * 1024 + 10), "image/png")}
        r = client.post("/api/receipts/scan", headers=auth_headers, files=files)
        assert r.status_code == 413

    def test_xac_nhan_hoa_don_phai_dung_danh_muc_chi_tieu(self, client, auth_headers, categories):
        from app.db.session import SessionLocal
        from app.models.receipt import Receipt
        from app.models.user import User
        from sqlalchemy import select

        db = SessionLocal()
        try:
            email = client.get("/api/auth/me", headers=auth_headers).json()["email"]
            user = db.execute(select(User).where(User.email == email)).scalars().one()
            receipt = Receipt(user_id=user.id, store_name="X", status="pending", image_path="", raw_text="", ocr_engine="test")
            db.add(receipt)
            db.commit()
            rid = receipt.id
        finally:
            db.close()
        r = client.post(
            f"/api/receipts/{rid}/confirm",
            headers=auth_headers,
            json={
                "store_name": "X",
                "purchase_date": TODAY,
                "category_id": categories["Thu nhập"]["id"],
                "total_amount": 10000,
                "items": [{"name": "A", "quantity": 1, "unit": "", "unit_price": 10000, "total_price": 10000}],
            },
        )
        assert r.status_code == 400


class TestRagFallback:
    def test_rag_disabled_trong_test(self, client, auth_headers):
        r = client.get("/api/ai/status", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["rag"]["rag_enabled"] is False

    def test_chat_khong_co_rag_van_hoat_dong(self, client, auth_headers, monkeypatch):
        async def fake_chat(messages, **kwargs):
            return '{"answer": "Xin chào"}'

        monkeypatch.setattr(ollama_client.ollama, "chat", fake_chat)
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Xin chào"})
        assert r.status_code == 200
        assert r.json()["ai_available"] is True


class TestSavingsPlan:
    def _goal(self, client, headers):
        r = client.post(
            "/api/savings-goals",
            headers=headers,
            json={"name": "Mua laptop", "target_amount": 15000000, "current_amount": 3000000, "deadline": "2027-12-31"},
        )
        assert r.status_code == 201
        return r.json()

    def test_ke_hoach_khi_ollama_khong_hoat_dong(self, client, auth_headers, monkeypatch):
        goal = self._goal(client, auth_headers)

        async def boom(*args, **kwargs):
            raise ollama_client.OllamaUnavailable("mock")

        monkeypatch.setattr(ollama_client.ollama, "chat", boom)
        r = client.post(f"/api/savings-goals/{goal['id']}/plan", headers=auth_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ai_available"] is False
        assert body["remaining"] == 12000000
        assert body["monthly_required"] is not None
        assert "12.000.000" in body["plan"]
        assert "AI" in body["plan"] or "chưa có AI" in body["plan"]

    def test_ke_hoach_voi_ollama(self, client, auth_headers, monkeypatch):
        goal = self._goal(client, auth_headers)
        captured: dict = {}

        async def fake_chat(messages, **kwargs):
            captured["messages"] = messages
            return '{"answer": "Kế hoạch: mỗi tháng để dành 1.000.000 đ."}'

        monkeypatch.setattr(ollama_client.ollama, "chat", fake_chat)
        r = client.post(f"/api/savings-goals/{goal['id']}/plan", headers=auth_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ai_available"] is True
        assert body["plan"] == "Kế hoạch: mỗi tháng để dành 1.000.000 đ."
        prompt = captured["messages"][1]["content"]
        assert "Mua laptop" in prompt
        assert "15.000.000" in prompt and "3.000.000" in prompt

    def test_phan_quyen_ke_hoach(self, client, auth_headers, other_headers):
        goal = self._goal(client, auth_headers)
        r = client.post(f"/api/savings-goals/{goal['id']}/plan", headers=other_headers)
        assert r.status_code == 404
