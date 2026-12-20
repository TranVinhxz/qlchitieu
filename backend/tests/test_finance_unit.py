"""Unit test cho nghiệp vụ tài chính, thực đơn, OCR parser và cảnh báo."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.models.finance import SavingsGoal
from app.ocr.extractor import fallback_parse, validate_totals
from app.services.finance import (
    budget_status,
    month_bounds,
    month_key,
    money,
    q2,
    savings_goal_progress,
)


class TestMoney:
    def test_q2_lam_tron(self):
        assert q2(Decimal("1000.005")) == Decimal("1000.01")
        assert q2(Decimal("1000.004")) == Decimal("1000.00")

    def test_money_tra_float(self):
        assert money(Decimal("1500000.00")) == 1500000.0
        assert money(None) == 0.0

    def test_khong_dung_float_cho_tien(self):
        # 0.1 + 0.2 với Decimal chính xác
        total = Decimal("0.1") + Decimal("0.2")
        assert total == Decimal("0.3")


class TestMonth:
    def test_month_bounds(self):
        start, end = month_bounds("2026-12")
        assert start == date(2026, 12, 1)
        assert end == date(2026, 12, 31)

    def test_month_bounds_thang_2_nhuan(self):
        start, end = month_bounds("2028-02")
        assert end == date(2028, 2, 29)

    def test_month_bounds_thang_2_khong_nhuan(self):
        _, end = month_bounds("2026-02")
        assert end == date(2026, 2, 28)

    def test_month_key(self):
        assert month_key(date(2026, 1, 15)) == "2026-01"


class TestBudgetStatus:
    @pytest.mark.parametrize(
        "percent,expected",
        [(0, "ok"), (79.9, "ok"), (80, "warning"), (89.99, "warning"), (90, "critical"), (99.9, "critical"), (100, "exceeded"), (150, "exceeded")],
    )
    def test_nguong_canh_bao(self, percent, expected):
        assert budget_status(percent) == expected


class TestSavingsGoal:
    def _goal(self, target: str, current: str, deadline: date | None) -> SavingsGoal:
        return SavingsGoal(
            user_id="u1",
            name="Mua laptop",
            target_amount=Decimal(target),
            current_amount=Decimal(current),
            deadline=deadline,
        )

    def test_tien_do_va_so_tien_moi_thang(self):
        today = date(2026, 12, 19)
        goal = self._goal("15000000", "3000000", date(2027, 12, 19))
        p = savings_goal_progress(goal, today)
        assert p["remaining"] == 12_000_000
        assert p["progress_percent"] == 20.0
        assert p["months_left"] == 12
        assert p["monthly_required"] == 1_000_000

    def test_khong_co_han(self):
        goal = self._goal("5000000", "1000000", None)
        p = savings_goal_progress(goal, date(2026, 12, 19))
        assert p["monthly_required"] is None
        assert p["months_left"] is None
        assert p["remaining"] == 4_000_000

    def test_da_dat_muc_tieu(self):
        goal = self._goal("1000000", "1000000", date(2027, 1, 1))
        p = savings_goal_progress(goal, date(2026, 12, 19))
        assert p["progress_percent"] == 100.0
        assert p["remaining"] == 0
        assert p["monthly_required"] == 0.0

    def test_qua_han_van_tinh_it_nhat_1_thang(self):
        goal = self._goal("1000000", "0", date(2026, 1, 1))
        p = savings_goal_progress(goal, date(2026, 12, 19))
        assert p["months_left"] == 0
        assert p["monthly_required"] == 1_000_000


class TestOcrParser:
    def test_parse_hoa_don_don_gian(self):
        text = """BACH HOA XANH
Ngay mua: 19/12/2026
Trung ga 2 qua 3.500 7.000
Cai xanh 1 kg 22.000 22.000
TONG CONG: 29.000"""
        data = fallback_parse(text)
        assert data["store_name"] == "BACH HOA XANH"
        assert data["purchase_date"] == "2026-12-19"
        assert data["total_amount"] == 29000
        assert len(data["items"]) >= 2
        first = data["items"][0]
        assert first["quantity"] == 2
        assert first["unit_price"] == 3500
        assert first["total_price"] == 7000

    def test_khong_doc_duoc_tong_tien_thi_cong_cac_dong(self):
        text = "Cua hang ABC\nTrung ga 1 3.500 3.500\nSua 1 9.000 9.000"
        data = fallback_parse(text)
        assert data["total_amount"] == 12500

    def test_validate_totals_khop(self):
        data = {
            "items": [{"name": "Trứng", "quantity": 2, "unit_price": 3500, "total_price": 7000}],
            "total_amount": 7000,
        }
        assert validate_totals(data) == []

    def test_validate_totals_lech_dong(self):
        data = {
            "items": [{"name": "Trứng", "quantity": 2, "unit_price": 3500, "total_price": 5000}],
            "total_amount": 5000,
        }
        warnings = validate_totals(data)
        assert any("Dòng 1" in w for w in warnings)

    def test_validate_totals_lech_tong(self):
        data = {
            "items": [{"name": "Trứng", "quantity": 1, "unit_price": 3500, "total_price": 3500}],
            "total_amount": 99000,
        }
        warnings = validate_totals(data)
        assert any("không khớp" in w for w in warnings)

    def test_validate_totals_thieu_tong(self):
        data = {
            "items": [{"name": "Trứng", "quantity": 1, "unit_price": 3500, "total_price": 3500}],
            "total_amount": None,
        }
        warnings = validate_totals(data)
        assert any("Không đọc được tổng tiền" in w for w in warnings)
