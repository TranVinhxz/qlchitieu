"""Test multi-wallet, transfers, ngân sách tích hợp cho bữa ăn, AI Assistant có xác nhận."""
from __future__ import annotations

from datetime import date

from tests.conftest import register_user

TODAY = date.today().isoformat()
MONTH = date.today().strftime("%Y-%m")


def _add_txn(client, headers, cat_id, amount, ttype="expense", name="Test", d=TODAY, wallet_id=None):
    body = {
        "name": name,
        "amount": amount,
        "type": ttype,
        "category_id": cat_id,
        "transaction_date": d,
        "note": "",
    }
    if wallet_id:
        body["wallet_id"] = wallet_id
    return client.post("/api/transactions", headers=headers, json=body)


class TestWallets:
    def test_vi_mac_dinh_duoc_tao_khi_dang_ky(self, wallets):
        assert "Tiền mặt" in wallets
        assert "Tài khoản ngân hàng" in wallets
        assert "Ví điện tử" in wallets
        assert "Ví tiết kiệm" in wallets
        assert wallets["Tiền mặt"]["balance"] == 0
        assert wallets["Tiền mặt"]["wallet_type"] == "cash"

    def test_tao_sua_an_xoa_vi(self, client, auth_headers):
        r = client.post("/api/wallets", headers=auth_headers, json={"name": "Vietcombank", "wallet_type": "bank", "initial_balance": 5000000})
        assert r.status_code == 201, r.text
        w = r.json()
        assert w["balance"] == 5000000
        wid = w["id"]
        # Trùng tên → 409
        r = client.post("/api/wallets", headers=auth_headers, json={"name": "Vietcombank", "wallet_type": "bank"})
        assert r.status_code == 409
        # PATCH sửa tên + số dư ban đầu
        r = client.patch(f"/api/wallets/{wid}", headers=auth_headers, json={"name": "VCB", "initial_balance": 6000000})
        assert r.status_code == 200 and r.json()["name"] == "VCB" and r.json()["balance"] == 6000000
        # Ẩn ví
        r = client.patch(f"/api/wallets/{wid}", headers=auth_headers, json={"is_active": False})
        assert r.status_code == 200 and r.json()["is_active"] is False
        # Mặc định list vẫn thấy, include_archived=false thì không
        assert any(x["id"] == wid for x in client.get("/api/wallets", headers=auth_headers).json())
        assert not any(x["id"] == wid for x in client.get("/api/wallets", headers=auth_headers, params={"include_archived": False}).json())
        # Xóa ví chưa dùng
        r = client.delete(f"/api/wallets/{wid}", headers=auth_headers)
        assert r.status_code == 200

    def test_khong_xoa_vi_da_co_giao_dich(self, client, auth_headers, categories, wallets):
        w = wallets["Tiền mặt"]
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 20000, wallet_id=w["id"])
        r = client.delete(f"/api/wallets/{w['id']}", headers=auth_headers)
        assert r.status_code == 409

    def test_so_du_vi_cap_nhat_theo_giao_dich(self, client, auth_headers, categories):
        w = client.post("/api/wallets", headers=auth_headers, json={"name": "MoMo", "wallet_type": "ewallet", "initial_balance": 500000}).json()
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 50000, wallet_id=w["id"])
        _add_txn(client, auth_headers, categories["Thu nhập"]["id"], 100000, ttype="income", wallet_id=w["id"])
        r = client.get(f"/api/wallets/{w['id']}", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["balance"] == 550000
        assert body["expense_total"] == 50000
        assert body["income_total"] == 100000

    def test_loc_giao_dich_theo_vi(self, client, auth_headers, categories, wallets):
        cash = wallets["Tiền mặt"]["id"]
        bank = wallets["Tài khoản ngân hàng"]["id"]
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 10000, name="Ví tiền mặt", wallet_id=cash)
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 20000, name="Ví ngân hàng", wallet_id=bank)
        r = client.get("/api/transactions", headers=auth_headers, params={"wallet_id": bank})
        assert r.status_code == 200
        assert r.json()["total"] == 1
        assert r.json()["items"][0]["name"] == "Ví ngân hàng"
        assert r.json()["items"][0]["wallet_name"] == "Tài khoản ngân hàng"

    def test_giao_dich_khong_truyen_vi_dung_vi_mac_dinh(self, client, auth_headers, categories):
        r = _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 30000)
        assert r.status_code == 201
        assert r.json()["wallet_id"] is not None

    def test_khong_dung_duoc_vi_nguoi_khac(self, client, auth_headers, other_headers, categories, wallets):
        other_wallet = client.post("/api/wallets", headers=other_headers, json={"name": "Ví người khác", "wallet_type": "cash"}).json()
        r = _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 10000, wallet_id=other_wallet["id"])
        assert r.status_code == 404
        assert client.get(f"/api/wallets/{other_wallet['id']}", headers=auth_headers).status_code == 404
        assert client.patch(f"/api/wallets/{other_wallet['id']}", headers=auth_headers, json={"name": "Hack"}).status_code == 404
        assert client.delete(f"/api/wallets/{other_wallet['id']}", headers=auth_headers).status_code == 404

    def test_tong_tai_san_va_dashboard_co_vi(self, client, auth_headers, categories, wallets):
        cash = wallets["Tiền mặt"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 1000000})
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 200000, wallet_id=cash["id"])
        r = client.get("/api/dashboard", headers=auth_headers)
        assert r.status_code == 200
        d = r.json()
        assert d["wallet_count"] >= 4
        assert len(d["wallets"]) >= 4
        assert any(w["id"] == cash["id"] and w["balance"] == 800000 for w in d["wallets"])
        assert "total_assets" in d
        r = client.get("/api/wallets/summary", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["total_assets"] == d["total_assets"]


class TestTransfers:
    def test_chuyen_vi_khong_phai_thu_chi_va_tong_tai_san_khong_doi(self, client, auth_headers, categories, wallets):
        cash = wallets["Tiền mặt"]
        momo = client.post("/api/wallets", headers=auth_headers, json={"name": "MoMo", "wallet_type": "ewallet", "initial_balance": 0}).json()
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 1000000})
        before = client.get("/api/wallets/summary", headers=auth_headers).json()["total_assets"]
        r = client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": momo["id"], "amount": 500000, "transfer_date": TODAY},
        )
        assert r.status_code == 201, r.text
        t = r.json()
        assert t["amount"] == 500000
        assert t["source_wallet_name"] == "Tiền mặt"
        assert t["destination_wallet_name"] == "MoMo"
        # Số dư hai ví thay đổi đúng
        assert client.get(f"/api/wallets/{cash['id']}", headers=auth_headers).json()["balance"] == 500000
        assert client.get(f"/api/wallets/{momo['id']}", headers=auth_headers).json()["balance"] == 500000
        # Tổng tài sản không đổi
        after = client.get("/api/wallets/summary", headers=auth_headers).json()["total_assets"]
        assert after == before
        # Không tạo giao dịch thu/chi nào
        r = client.get("/api/transactions", headers=auth_headers)
        assert r.json()["total"] == 0
        assert r.json()["total_income"] == 0 and r.json()["total_expense"] == 0
        # Dashboard không tính chuyển ví là thu/chi
        d = client.get("/api/dashboard", headers=auth_headers).json()
        assert d["total_income"] == 0 and d["total_expense"] == 0
        assert d["total_assets"] == after

    def test_chuyen_vi_khong_du_so_du(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        bank = wallets["Tài khoản ngân hàng"]
        r = client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": bank["id"], "amount": 100000, "transfer_date": TODAY},
        )
        assert r.status_code == 400
        assert "không đủ số dư" in r.json()["detail"]

    def test_chuyen_vi_cung_vi_bi_tu_choi(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        r = client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": cash["id"], "amount": 1000, "transfer_date": TODAY},
        )
        assert r.status_code == 400

    def test_khong_chuyen_duoc_giua_vi_nguoi_khac(self, client, auth_headers, other_headers, wallets):
        other_wallet = client.post("/api/wallets", headers=other_headers, json={"name": "Ví B", "wallet_type": "cash", "initial_balance": 100000}).json()
        cash = wallets["Tiền mặt"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 100000})
        r = client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": other_wallet["id"], "amount": 1000, "transfer_date": TODAY},
        )
        assert r.status_code == 404
        r = client.post(
            "/api/transfers",
            headers=other_headers,
            json={"source_wallet_id": other_wallet["id"], "destination_wallet_id": cash["id"], "amount": 1000, "transfer_date": TODAY},
        )
        assert r.status_code == 404

    def test_hoan_tac_chuyen_vi_tao_ban_ghi_dao_chieu(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        bank = wallets["Tài khoản ngân hàng"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 1000000})
        t = client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": bank["id"], "amount": 200000, "transfer_date": TODAY},
        ).json()
        r = client.post(f"/api/transfers/{t['id']}/reverse", headers=auth_headers)
        assert r.status_code == 200 and r.json()["status"] == "reversed"
        # Bản ghi đảo chiều đã được tạo và số dư quay về như cũ (chỉ tính bản ghi completed)
        hist = client.get("/api/transfers", headers=auth_headers).json()
        assert len(hist) == 2
        assert client.get(f"/api/wallets/{cash['id']}", headers=auth_headers).json()["balance"] == 1000000
        assert client.get(f"/api/wallets/{bank['id']}", headers=auth_headers).json()["balance"] == 0
        # Không hoàn tác lần 2
        assert client.post(f"/api/transfers/{t['id']}/reverse", headers=auth_headers).status_code == 409

    def test_danh_sach_chuyen_vi_loc_theo_vi(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        bank = wallets["Tài khoản ngân hàng"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 1000000})
        client.post(
            "/api/transfers",
            headers=auth_headers,
            json={"source_wallet_id": cash["id"], "destination_wallet_id": bank["id"], "amount": 100000, "transfer_date": TODAY},
        )
        r = client.get("/api/transfers", headers=auth_headers, params={"wallet_id": bank["id"]})
        assert r.status_code == 200 and len(r.json()) == 1


class TestIntegratedFoodBudget:
    def _setup_food_budget(self, client, headers, categories, amount=1500000):
        r = client.post("/api/budgets", headers=headers, json={"category_id": categories["Ăn uống"]["id"], "month": MONTH, "amount": amount})
        assert r.status_code == 201, r.text
        return r.json()

    def test_food_budget_state_va_dashboard(self, client, auth_headers, categories):
        self._setup_food_budget(client, auth_headers, categories)
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 900000, name="Chi ăn uống")
        r = client.get("/api/budgets/food-budget", headers=auth_headers)
        assert r.status_code == 200, r.text
        fb = r.json()
        assert fb["has_budget"] is True
        assert fb["amount"] == 1500000
        assert fb["spent"] == 900000
        assert fb["remaining"] == 600000
        assert fb["days_left"] >= 1
        assert fb["remaining_per_day"] == round(600000 / fb["days_left"], 2)
        d = client.get("/api/dashboard", headers=auth_headers).json()
        assert d["food_budget"]["remaining"] == 600000

    def test_food_budget_chua_co_ngan_sach(self, client, auth_headers):
        r = client.get("/api/budgets/food-budget", headers=auth_headers)
        assert r.status_code == 200
        fb = r.json()
        assert fb["has_budget"] is False
        assert fb["remaining"] == 0
        assert fb["remaining_per_day"] == 0

    def _seed_recipes(self, client, headers):
        suffix = headers["Authorization"][-6:]
        products = {}
        for name, unit, price in [("Gạo", "kg", 18000), ("Trứng", "quả", 3500), ("Cải xanh", "kg", 22000)]:
            p = client.post(
                "/api/food-products",
                headers=headers,
                json={"name": f"{name} {suffix}", "unit": unit, "category": "Khác", "price": price},
            )
            assert p.status_code == 201, p.text
            products[name] = p.json()
        specs = [
            ("Cơm trứng test", "lunch", 15, [("Gạo", 0.1), ("Trứng", 1)]),
            ("Cơm rau test", "lunch", 15, [("Gạo", 0.1), ("Cải xanh", 0.15)]),
            ("Cháo trứng test", "breakfast", 20, [("Gạo", 0.05), ("Trứng", 1)]),
            ("Cơm cải test", "dinner", 15, [("Gạo", 0.1), ("Cải xanh", 0.2)]),
        ]
        for name, mt, cook, ings in specs:
            r = client.post(
                "/api/recipes",
                headers=headers,
                json={
                    "name": f"{name} {suffix}",
                    "description": "test",
                    "meal_type": mt,
                    "cook_minutes": cook,
                    "servings": 1,
                    "instructions": ["Làm"],
                    "tags": [],
                    "ingredients": [
                        {"product_id": products[n]["id"], "name": f"{n} {suffix}", "quantity": q, "unit": products[n]["unit"]}
                        for n, q in ings
                    ],
                },
            )
            assert r.status_code == 201, r.text

    def test_thuc_don_dung_ngan_sach_an_uong_con_lai(self, client, auth_headers, categories):
        self._setup_food_budget(client, auth_headers, categories, 1500000)
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 900000, name="Đã chi ăn uống")
        self._seed_recipes(client, auth_headers)
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={"days": 3, "people_count": 1, "meal_types": ["breakfast", "lunch", "dinner"], "use_ai": False},
        )
        assert r.status_code == 201, r.text
        plan = r.json()
        fb = plan["food_budget"]
        assert fb["remaining"] == 600000
        assert plan["budget"] is not None
        assert plan["budget"] <= 600000 + 1  # dùng phần còn lại (không vượt)
        assert plan["estimated_cost"] <= plan["budget"]
        assert any("Ngân sách thực đơn được lấy từ danh mục Ăn uống" in w for w in plan["budget_warnings"])

    def test_thuc_don_vuot_ngan_sach_con_lai_co_canh_bao(self, client, auth_headers, categories):
        self._setup_food_budget(client, auth_headers, categories, 1500000)
        _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 1400000, name="Gần hết ngân sách")
        self._seed_recipes(client, auth_headers)
        # Yêu cầu 100.000đ/ngày trong khi còn 100.000đ cho cả tháng → vượt
        r = client.post(
            "/api/ai/meal-plans/generate",
            headers=auth_headers,
            json={"days": 7, "people_count": 1, "daily_budget": 100000, "meal_types": ["breakfast", "lunch", "dinner"], "use_ai": False},
        )
        assert r.status_code == 201, r.text
        plan = r.json()
        assert any("vượt số tiền còn lại" in w for w in plan["budget_warnings"]), plan["budget_warnings"]
        assert plan["food_budget"]["remaining"] == 100000

    def test_khong_tao_ngan_sach_an_uong_rieng(self, client, auth_headers, categories):
        # Chỉ có một bản ghi budgets cho danh mục Ăn uống (không có bảng/ngân sách riêng)
        self._setup_food_budget(client, auth_headers, categories)
        budgets = client.get("/api/budgets", headers=auth_headers, params={"month": MONTH}).json()
        food_budgets = [b for b in budgets if b["category_id"] == categories["Ăn uống"]["id"]]
        assert len(food_budgets) == 1


class TestSavingsContributions:
    def test_gop_va_rut_quy(self, client, auth_headers, wallets):
        g = client.post(
            "/api/savings-goals",
            headers=auth_headers,
            json={"name": "Mua laptop", "target_amount": 15000000, "current_amount": 0, "deadline": "2027-12-31"},
        ).json()
        cash = wallets["Tiền mặt"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 2000000})
        # Góp không chọn ví
        r = client.post(f"/api/savings-goals/{g['id']}/contribute", headers=auth_headers, json={"amount": 1000000})
        assert r.status_code == 200, r.text
        assert r.json()["current_amount"] == 1000000
        # Góp từ ví tiền mặt → chuyển sang ví tiết kiệm
        r = client.post(f"/api/savings-goals/{g['id']}/contribute", headers=auth_headers, json={"amount": 500000, "wallet_id": cash["id"]})
        assert r.status_code == 200
        assert r.json()["current_amount"] == 1500000
        assert client.get(f"/api/wallets/{cash['id']}", headers=auth_headers).json()["balance"] == 1500000
        # Rút nhiều hơn số dư quỹ → 400
        r = client.post(f"/api/savings-goals/{g['id']}/withdraw", headers=auth_headers, json={"amount": 9999999})
        assert r.status_code == 400
        # Rút hợp lệ
        r = client.post(f"/api/savings-goals/{g['id']}/withdraw", headers=auth_headers, json={"amount": 500000, "wallet_id": cash["id"]})
        assert r.status_code == 200
        assert r.json()["current_amount"] == 1000000
        assert client.get(f"/api/wallets/{cash['id']}", headers=auth_headers).json()["balance"] == 2000000


class TestAIAssistant:
    def _login(self, client):
        r = client.post("/api/auth/login", json={"email": "demo@smartspend.vn", "password": "Demo@12345"})
        if r.status_code == 200:
            return {"Authorization": f"Bearer {r.json()['access_token']}"}
        return None

    def test_tao_giao_dich_qua_ai_can_xac_nhan(self, client, auth_headers, categories, wallets):
        before = client.get("/api/transactions", headers=auth_headers).json()["total"]
        # 1) Yêu cầu ghi giao dịch → AI trả bản xem trước, chưa ghi
        r = client.post(
            "/api/ai/chat",
            headers=auth_headers,
            json={"message": "Thêm giao dịch ăn sáng 30k tiền mặt hôm nay"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "create_transaction"
        action = body["action"]
        assert action is not None and action["status"] == "pending"
        assert action["payload"]["amount"] == 30000
        assert action["payload"]["type"] == "expense"
        assert action["payload"]["category_id"] == categories["Ăn uống"]["id"]
        assert action["payload"]["wallet_id"] == wallets["Tiền mặt"]["id"]
        assert "Số tiền" in action["preview"]
        # CHƯA ghi dữ liệu
        assert client.get("/api/transactions", headers=auth_headers).json()["total"] == before
        # 2) Xác nhận → ghi dữ liệu thật
        r = client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers)
        assert r.status_code == 200, r.text
        result = r.json()
        assert result["status"] == "confirmed"
        assert "transaction_id" in result["result"]
        # Giao dịch đã xuất hiện với source=ai
        txns = client.get("/api/transactions", headers=auth_headers).json()
        assert txns["total"] == before + 1
        txn = next(t for t in txns["items"] if t["id"] == result["result"]["transaction_id"])
        assert txn["amount"] == 30000 and txn["source"] == "ai" and txn["wallet_id"] == wallets["Tiền mặt"]["id"]
        # 3) Xác nhận lại → 409
        assert client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers).status_code == 409

    def test_huy_hanh_dong_ai_khong_ghi_du_lieu(self, client, auth_headers):
        before = client.get("/api/transactions", headers=auth_headers).json()["total"]
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Thêm khoản chi mua quần áo 200k tiền mặt"})
        action = r.json()["action"]
        assert action["status"] == "pending"
        r = client.post(f"/api/ai/actions/{action['id']}/cancel", headers=auth_headers)
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        assert client.get("/api/transactions", headers=auth_headers).json()["total"] == before
        assert client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers).status_code == 409

    def test_thieu_so_tien_thi_ai_hoi_lai(self, client, auth_headers):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Thêm giao dịch ăn trưa"})
        assert r.status_code == 200, r.text
        body = r.json()
        action = body["action"]
        assert action["status"] == "awaiting_info"
        assert "số tiền" in action["question"]
        # Bổ sung số tiền trong tin nhắn tiếp theo → chuyển sang xem trước
        r = client.post(
            "/api/ai/chat",
            headers=auth_headers,
            json={"message": "50k", "conversation_id": body["conversation_id"]},
        )
        assert r.status_code == 200, r.text
        body2 = r.json()
        assert body2["action"]["status"] == "pending"
        assert body2["action"]["payload"]["amount"] == 50000

    def test_thieu_danh_muc_thi_ai_hoi_lai(self, client, auth_headers):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Thêm giao dịch 50k hôm nay"})
        body = r.json()
        assert body["action"]["status"] == "awaiting_info"
        assert "danh mục" in body["action"]["question"]

    def test_chuyen_vi_qua_ai(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        bank = wallets["Tài khoản ngân hàng"]
        client.patch(f"/api/wallets/{cash['id']}", headers=auth_headers, json={"initial_balance": 1000000})
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Chuyển tiền từ Tiền mặt sang Tài khoản ngân hàng 200k"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "create_transfer"
        action = body["action"]
        assert action["status"] == "pending", action
        assert action["payload"]["amount"] == 200000
        assert action["payload"]["source_wallet_id"] == cash["id"]
        assert action["payload"]["destination_wallet_id"] == bank["id"]
        r = client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert client.get(f"/api/wallets/{cash['id']}", headers=auth_headers).json()["balance"] == 800000
        assert client.get(f"/api/wallets/{bank['id']}", headers=auth_headers).json()["balance"] == 200000
        # Không tạo giao dịch thu/chi
        assert client.get("/api/transactions", headers=auth_headers).json()["total"] == 0

    def test_chuyen_vi_qua_ai_khong_du_so_du_bi_chan(self, client, auth_headers, wallets):
        cash = wallets["Tiền mặt"]
        bank = wallets["Tài khoản ngân hàng"]
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Chuyển tiền từ Tiền mặt sang Tài khoản ngân hàng 99999999"})
        body = r.json()
        assert body["action"]["status"] == "awaiting_info"
        assert "không đủ" in body["action"]["question"]

    def test_tao_ngan_sach_qua_ai(self, client, auth_headers, categories):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Đặt ngân sách ăn uống tháng 12 1500000"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "create_budget"
        action = body["action"]
        assert action["status"] == "pending", action
        assert action["payload"]["category_id"] == categories["Ăn uống"]["id"]
        assert action["payload"]["amount"] == 1500000
        assert action["payload"]["month"] == MONTH
        r = client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers)
        assert r.status_code == 200, r.text
        budgets = client.get("/api/budgets", headers=auth_headers, params={"month": MONTH}).json()
        assert any(b["category_id"] == categories["Ăn uống"]["id"] and b["amount"] == 1500000 for b in budgets)

    def test_tao_muc_tieu_qua_ai(self, client, auth_headers):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Tạo mục tiêu tiết kiệm mua xe 20 triệu"})
        body = r.json()
        assert body["intent"] == "create_goal"
        action = body["action"]
        assert action["status"] == "pending", action
        assert action["payload"]["target_amount"] == 20000000
        r = client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers)
        assert r.status_code == 200
        goals = client.get("/api/savings-goals", headers=auth_headers).json()
        assert any(g["id"] == r.json()["result"]["goal_id"] for g in goals)

    def test_lap_thuc_don_qua_ai(self, client, auth_headers):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Lập thực đơn 7 ngày tiết kiệm"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "create_meal_plan"
        action = body["action"]
        assert action["status"] == "pending", action
        assert action["payload"]["days"] == 7
        r = client.post(f"/api/ai/actions/{action['id']}/confirm", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert "meal_plan_id" in r.json()["result"]

    def test_phan_quyen_hanh_dong_ai(self, client, auth_headers, other_headers):
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Thêm giao dịch ăn sáng 30k hôm nay"})
        action = r.json()["action"]
        assert client.post(f"/api/ai/actions/{action['id']}/confirm", headers=other_headers).status_code == 404
        assert client.post(f"/api/ai/actions/{action['id']}/cancel", headers=other_headers).status_code == 404

    def test_cau_hoi_truy_van_khong_tao_hanh_dong(self, client, auth_headers, monkeypatch):
        from app.ai import ollama_client

        async def fake_chat(messages, **kwargs):
            return '{"answer": "Số dư ví Tiền mặt là 0 đ."}'

        monkeypatch.setattr(ollama_client.ollama, "chat", fake_chat)
        r = client.post("/api/ai/chat", headers=auth_headers, json={"message": "Ví Tiền mặt của tôi còn bao nhiêu?"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "query_wallet"
        assert body["action"] is None
        assert body["ai_available"] is True
        # Prompt có dữ liệu ví thật
        # (kiểm tra gián tiếp: câu trả lời lấy từ fake)
        assert "0 đ" in body["message"]["content"]
