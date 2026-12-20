"""Integration test cho API chính: auth, phân quyền, giao dịch, ngân sách, dashboard, cảnh báo."""
from __future__ import annotations

from datetime import date

from tests.conftest import register_user

TODAY = date.today().isoformat()
MONTH = date.today().strftime("%Y-%m")


def _add_txn(client, headers, cat_id, amount, ttype="expense", name="Test", d=TODAY):
    r = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "name": name,
            "amount": amount,
            "type": ttype,
            "category_id": cat_id,
            "transaction_date": d,
            "note": "",
        },
    )
    return r


class TestAuth:
    def test_dang_ky_dang_nhap(self, client):
        r = client.post(
            "/api/auth/register",
            json={"email": "newuser@test.vn", "password": "Abc@12345", "full_name": "Người Mới"},
        )
        assert r.status_code == 201
        token = r.json()["access_token"]
        r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.json()["email"] == "newuser@test.vn"
        r = client.post("/api/auth/login", json={"email": "newuser@test.vn", "password": "Abc@12345"})
        assert r.status_code == 200

    def test_email_trung_tra_409(self, client, auth_headers):
        r = client.post(
            "/api/auth/register",
            json={"email": "user_a1@test.vn", "password": "Abc@12345", "full_name": "Trùng"},
        )
        assert r.status_code == 409

    def test_sai_mat_khau_tra_401(self, client):
        client.post(
            "/api/auth/register",
            json={"email": "login_fail@test.vn", "password": "Abc@12345", "full_name": "Login"},
        )
        r = client.post("/api/auth/login", json={"email": "login_fail@test.vn", "password": "SaiMatKhau1"})
        assert r.status_code == 401

    def test_mat_khau_yeu_tra_422(self, client):
        r = client.post("/api/auth/register", json={"email": "weak@test.vn", "password": "12345678", "full_name": "Yếu"})
        assert r.status_code == 422
        r = client.post("/api/auth/register", json={"email": "weak2@test.vn", "password": "abcdefgh", "full_name": "Yếu"})
        assert r.status_code == 422

    def test_khong_token_tra_401(self, client):
        for path in ("/api/transactions", "/api/budgets", "/api/dashboard", "/api/categories"):
            r = client.get(path)
            assert r.status_code == 401, path
        r = client.post("/api/ai/chat", json={"message": "xin chào"})
        assert r.status_code == 401

    def test_token_khong_hop_le_tra_401(self, client):
        r = client.get("/api/auth/me", headers={"Authorization": "Bearer abc.def.ghi"})
        assert r.status_code == 401


class TestCategories:
    def test_danh_muc_mac_dinh_duoc_tao(self, categories):
        for name in ["Ăn uống", "Di chuyển", "Học tập", "Mua sắm", "Giải trí", "Nhà ở", "Hóa đơn", "Sức khỏe", "Thu nhập", "Khác"]:
            assert name in categories, name
        assert categories["Ăn uống"]["type"] == "expense"
        assert categories["Thu nhập"]["type"] == "income"

    def test_tao_va_xoa_danh_muc_tuy_chinh(self, client, auth_headers):
        r = client.post("/api/categories", headers=auth_headers, json={"name": "Thú cưng", "type": "expense", "color": "#f00"})
        assert r.status_code == 201
        cid = r.json()["id"]
        r = client.put(f"/api/categories/{cid}", headers=auth_headers, json={"name": "Thú cưng yêu"})
        assert r.status_code == 200
        assert r.json()["name"] == "Thú cưng yêu"
        r = client.delete(f"/api/categories/{cid}", headers=auth_headers)
        assert r.status_code == 200

    def test_khong_sua_duoc_danh_muc_mac_dinh(self, client, auth_headers, categories):
        cid = categories["Ăn uống"]["id"]
        r = client.put(f"/api/categories/{cid}", headers=auth_headers, json={"name": "Hack"})
        assert r.status_code == 403
        r = client.delete(f"/api/categories/{cid}", headers=auth_headers)
        assert r.status_code == 403


class TestTransactions:
    def test_crud_giao_dich(self, client, auth_headers, categories):
        cat = categories["Ăn uống"]["id"]
        r = _add_txn(client, auth_headers, cat, 50000, name="Cơm trưa")
        assert r.status_code == 201
        tid = r.json()["id"]
        assert r.json()["amount"] == 50000
        assert r.json()["category_name"] == "Ăn uống"

        r = client.put(f"/api/transactions/{tid}", headers=auth_headers, json={"amount": 60000, "name": "Cơm trưa + trà"})
        assert r.status_code == 200
        assert r.json()["amount"] == 60000

        r = client.get(f"/api/transactions/{tid}", headers=auth_headers)
        assert r.status_code == 200

        r = client.delete(f"/api/transactions/{tid}", headers=auth_headers)
        assert r.status_code == 200
        r = client.get(f"/api/transactions/{tid}", headers=auth_headers)
        assert r.status_code == 404

    def test_danh_muc_sai_loai_tra_400(self, client, auth_headers, categories):
        r = _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 100000, ttype="income", name="Sai loại")
        assert r.status_code == 400

    def test_so_tien_khong_hop_le_tra_422(self, client, auth_headers, categories):
        r = _add_txn(client, auth_headers, categories["Ăn uống"]["id"], -5000)
        assert r.status_code == 422
        r = _add_txn(client, auth_headers, categories["Ăn uống"]["id"], 0)
        assert r.status_code == 422

    def test_loc_tim_kiem_phan_trang(self, client, auth_headers, categories):
        cat = categories["Ăn uống"]["id"]
        _add_txn(client, auth_headers, cat, 10000, name="Alpha coffee")
        _add_txn(client, auth_headers, cat, 20000, name="Beta lunch")
        _add_txn(client, auth_headers, categories["Di chuyển"]["id"], 30000, name="Gamma bus")
        r = client.get("/api/transactions", headers=auth_headers, params={"search": "Alpha"})
        assert r.status_code == 200
        assert r.json()["total"] == 1
        assert r.json()["items"][0]["name"] == "Alpha coffee"
        r = client.get("/api/transactions", headers=auth_headers, params={"category_id": cat})
        assert r.json()["total"] == 2
        r = client.get("/api/transactions", headers=auth_headers, params={"type": "expense", "page_size": 2})
        assert len(r.json()["items"]) == 2
        assert r.json()["total_pages"] >= 2
        assert r.json()["total_expense"] >= 30000

    def test_phan_quyen_khong_xem_duoc_du_lieu_nguoi_khac(self, client, auth_headers, other_headers, categories):
        cat = categories["Ăn uống"]["id"]
        r = _add_txn(client, auth_headers, cat, 123000, name="Riêng tư")
        tid = r.json()["id"]
        # Người khác không xem/sửa/xóa được
        assert client.get(f"/api/transactions/{tid}", headers=other_headers).status_code == 404
        assert client.put(f"/api/transactions/{tid}", headers=other_headers, json={"amount": 1}).status_code == 404
        assert client.delete(f"/api/transactions/{tid}", headers=other_headers).status_code == 404
        # Danh sách của người khác không chứa giao dịch này
        r = client.get("/api/transactions", headers=other_headers, params={"search": "Riêng tư"})
        assert r.json()["total"] == 0
        # Không dùng được danh mục của người khác
        r = _add_txn(client, other_headers, cat, 5000)
        assert r.status_code == 404


class TestBudgets:
    def test_tinh_ngan_sach_va_nguong_canh_bao(self, client, auth_headers, categories):
        cat = categories["Ăn uống"]["id"]
        r = client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 1000000})
        assert r.status_code == 201
        bid = r.json()["id"]
        _add_txn(client, auth_headers, cat, 850000, name="Ăn uống nhiều")
        r = client.get("/api/budgets", headers=auth_headers, params={"month": MONTH})
        assert r.status_code == 200
        b = next(x for x in r.json() if x["id"] == bid)
        assert b["spent"] == 850000
        assert b["remaining"] == 150000
        assert b["percent"] == 85.0
        assert b["status"] == "warning"
        assert 80 in b["warnings"] and 90 not in b["warnings"]

        _add_txn(client, auth_headers, cat, 100000, name="Ăn thêm")
        r = client.get("/api/budgets", headers=auth_headers, params={"month": MONTH})
        b = next(x for x in r.json() if x["id"] == bid)
        assert b["status"] == "critical"
        assert 90 in b["warnings"]

        _add_txn(client, auth_headers, cat, 100000, name="Vượt")
        r = client.get("/api/budgets", headers=auth_headers, params={"month": MONTH})
        b = next(x for x in r.json() if x["id"] == bid)
        assert b["status"] == "exceeded"
        assert b["remaining"] == -50000
        assert 100 in b["warnings"]

    def test_trung_ngan_sach_tra_409(self, client, auth_headers, categories):
        cat = categories["Học tập"]["id"]
        r1 = client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 500000})
        assert r1.status_code == 201
        r2 = client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 600000})
        assert r2.status_code == 409

    def test_sua_xoa_ngan_sach(self, client, auth_headers, categories):
        cat = categories["Giải trí"]["id"]
        r = client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 300000})
        bid = r.json()["id"]
        r = client.put(f"/api/budgets/{bid}", headers=auth_headers, json={"amount": 400000})
        assert r.status_code == 200 and r.json()["amount"] == 400000
        r = client.delete(f"/api/budgets/{bid}", headers=auth_headers)
        assert r.status_code == 200

    def test_so_sanh_thang(self, client, auth_headers, categories):
        r = client.get("/api/budgets/compare/months", headers=auth_headers, params={"months": 3})
        assert r.status_code == 200
        assert len(r.json()) == 3


class TestDashboard:
    def test_dashboard_tinh_dung_so_lieu(self, client, auth_headers, categories):
        income_cat = categories["Thu nhập"]["id"]
        expense_cat = categories["Ăn uống"]["id"]
        _add_txn(client, auth_headers, income_cat, 8000000, ttype="income", name="Lương")
        _add_txn(client, auth_headers, expense_cat, 1500000, ttype="expense", name="Ăn uống")
        _add_txn(client, auth_headers, expense_cat, 500000, ttype="expense", name="Ăn thêm")
        r = client.get("/api/dashboard", headers=auth_headers)
        assert r.status_code == 200
        d = r.json()
        assert d["total_income"] == 8000000
        assert d["total_expense"] == 2000000
        assert d["balance"] == 6000000
        assert d["savings_rate"] == 75.0
        assert len(d["monthly_series"]) == 6
        assert any(c["name"] == "Ăn uống" and c["amount"] == 2000000 for c in d["by_category"])

    def test_dashboard_khong_co_du_lieu(self, client, other_headers):
        r = client.get("/api/dashboard", headers=other_headers)
        assert r.status_code == 200
        d = r.json()
        assert d["total_income"] == 0 and d["total_expense"] == 0
        assert d["savings_rate"] == 0

    def test_thang_khong_hop_le(self, client, auth_headers):
        r = client.get("/api/dashboard", headers=auth_headers, params={"month": "2026-13"})
        assert r.status_code == 400

    def test_bao_cao_overview(self, client, auth_headers, categories):
        _add_txn(client, auth_headers, categories["Thu nhập"]["id"], 5000000, ttype="income", name="Thu")
        _add_txn(client, auth_headers, categories["Mua sắm"]["id"], 1000000, ttype="expense", name="Mua")
        r = client.get("/api/reports/overview", headers=auth_headers)
        assert r.status_code == 200
        rep = r.json()
        assert rep["total_income"] == 5000000
        assert rep["total_expense"] == 1000000
        assert rep["by_category"]


class TestAlerts:
    def test_canh_bao_vuot_ngan_sach(self, client, auth_headers, categories):
        cat = categories["Nhà ở"]["id"]
        client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 100000})
        _add_txn(client, auth_headers, cat, 150000, name="Tiền nhà")
        r = client.get("/api/alerts", headers=auth_headers)
        assert r.status_code == 200
        alerts = r.json()["items"]
        assert any(a["type"] == "budget_threshold" and ("Vượt ngân sách" in a["title"] or "100%" in a["title"]) for a in alerts)
        # Đánh dấu đã đọc
        aid = alerts[0]["id"]
        r = client.post(f"/api/alerts/{aid}/read", headers=auth_headers)
        assert r.status_code == 200 and r.json()["is_read"] is True
        r = client.post("/api/alerts/read-all", headers=auth_headers)
        assert r.status_code == 200
        r = client.get("/api/alerts", headers=auth_headers, params={"only_unread": True})
        assert r.json()["total"] == 0

    def test_canh_bao_giao_dich_lon(self, client, auth_headers, categories):
        cat = categories["Mua sắm"]["id"]
        _add_txn(client, auth_headers, cat, 50000, name="Nhỏ 1")
        _add_txn(client, auth_headers, cat, 50000, name="Nhỏ 2")
        _add_txn(client, auth_headers, cat, 2000000, name="Mua điện thoại")
        r = client.get("/api/alerts", headers=auth_headers)
        assert any(a["type"] == "large_transaction" for a in r.json()["items"])

    def test_phan_quyen_canh_bao(self, client, auth_headers, other_headers, categories):
        cat = categories["Nhà ở"]["id"]
        client.post("/api/budgets", headers=auth_headers, json={"category_id": cat, "month": MONTH, "amount": 100000})
        _add_txn(client, auth_headers, cat, 150000, name="Tiền nhà")
        r = client.get("/api/alerts", headers=auth_headers)
        aid = r.json()["items"][0]["id"]
        assert client.post(f"/api/alerts/{aid}/read", headers=other_headers).status_code == 404
        assert client.delete(f"/api/alerts/{aid}", headers=other_headers).status_code == 404


class TestSavingsGoals:
    def test_crud_muc_tieu(self, client, auth_headers):
        r = client.post(
            "/api/savings-goals",
            headers=auth_headers,
            json={"name": "Mua laptop", "target_amount": 15000000, "current_amount": 3000000, "deadline": "2027-12-31"},
        )
        assert r.status_code == 201
        g = r.json()
        assert g["remaining"] == 12000000
        assert g["monthly_required"] is not None
        gid = g["id"]
        r = client.put(f"/api/savings-goals/{gid}", headers=auth_headers, json={"current_amount": 5000000})
        assert r.status_code == 200
        assert r.json()["current_amount"] == 5000000
        r = client.delete(f"/api/savings-goals/{gid}", headers=auth_headers)
        assert r.status_code == 200

    def test_muc_tieu_khong_hop_le(self, client, auth_headers):
        r = client.post(
            "/api/savings-goals",
            headers=auth_headers,
            json={"name": "Sai", "target_amount": 1000000, "current_amount": 2000000},
        )
        assert r.status_code == 400
        r = client.post(
            "/api/savings-goals",
            headers=auth_headers,
            json={"name": "Quá khứ", "target_amount": 1000000, "deadline": "2020-01-01"},
        )
        assert r.status_code == 400

    def test_phan_quyen_muc_tieu(self, client, auth_headers, other_headers):
        r = client.post(
            "/api/savings-goals",
            headers=auth_headers,
            json={"name": "Riêng tư", "target_amount": 1000000},
        )
        gid = r.json()["id"]
        assert client.put(f"/api/savings-goals/{gid}", headers=other_headers, json={"current_amount": 1}).status_code == 404
        assert client.delete(f"/api/savings-goals/{gid}", headers=other_headers).status_code == 404


class TestUserSettings:
    def test_cap_nhat_cai_dat(self, client, auth_headers):
        r = client.get("/api/users/me/settings", headers=auth_headers)
        assert r.status_code == 200
        r = client.put(
            "/api/users/me/settings",
            headers=auth_headers,
            json={"ai_persona": "strict", "daily_food_budget": 80000, "preferred_foods": ["trứng", "cá"]},
        )
        assert r.status_code == 200
        s = r.json()
        assert s["ai_persona"] == "strict"
        assert s["daily_food_budget"] == 80000
        assert s["preferred_foods"] == ["trứng", "cá"]

    def test_doi_mat_khau(self, client):
        r = client.post(
            "/api/auth/register",
            json={"email": "pass_change@test.vn", "password": "Test@12345", "full_name": "Đổi Mật Khẩu"},
        )
        assert r.status_code == 201
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = client.post(
            "/api/users/me/password",
            headers=headers,
            json={"current_password": "SaiMatKhau", "new_password": "NewPass123"},
        )
        assert r.status_code == 400
        r = client.post(
            "/api/users/me/password",
            headers=headers,
            json={"current_password": "Test@12345", "new_password": "NewPass123"},
        )
        assert r.status_code == 200
        r = client.post("/api/auth/login", json={"email": "pass_change@test.vn", "password": "NewPass123"})
        assert r.status_code == 200
