"""Phân tích văn bản OCR hóa đơn thành JSON có cấu trúc.

Quy trình: OCR text → Qwen3 (Ollama) chuẩn hóa thành JSON → backend kiểm tra
phép tính & tổng tiền. Nếu Ollama không chạy → dùng bộ parser quy tắc dự phòng.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.ai.ollama_client import OllamaUnavailable, extract_json, ollama
from app.core.logging import get_logger

logger = get_logger(__name__)

MONEY_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+)(?![\d.,])")
DATE_PATTERNS = [
    re.compile(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})"),
    re.compile(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})"),
]
TOTAL_KEYWORDS = ("tổng", "tong", "total", "thanh toán", "thanh toan", "phải trả", "phai tra", "cộng", "cong")
UNIT_WORDS = {"kg", "g", "gram", "lạng", "hộp", "hop", "chai", "lon", "gói", "goi", "cái", "cai", "quả", "qua", "bó", "bo", "lít", "lit", "ml", "viên", "vien", "ly", "ly", "phần", "phan", "suất", "suat", "trứng", "trung"}


def _to_int_money(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def _parse_date(text: str) -> str | None:
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if m:
            g1, g2, g3 = m.groups()
            try:
                if len(g1) == 4:
                    d = date(int(g1), int(g2), int(g3))
                else:
                    d = date(int(g3), int(g2), int(g1))
                return d.isoformat()
            except ValueError:
                continue
    return None


def fallback_parse(text: str) -> dict[str, Any]:
    """Parser theo quy tắc khi Ollama không khả dụng. Cố gắng đủ tốt cho hóa đơn đơn giản."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    store_name = ""
    for ln in lines[:6]:
        if not re.search(r"\d{4,}", ln) and len(ln) > 2 and not any(k in ln.lower() for k in TOTAL_KEYWORDS):
            store_name = ln
            break
    purchase_date = None
    for ln in lines[:10]:
        purchase_date = _parse_date(ln)
        if purchase_date:
            break

    total_amount: int | None = None
    for ln in reversed(lines):
        low = ln.lower()
        if any(k in low for k in TOTAL_KEYWORDS):
            monies = MONEY_RE.findall(ln)
            if monies:
                total_amount = _to_int_money(monies[-1])
                break

    items: list[dict[str, Any]] = []
    for ln in lines:
        low = ln.lower()
        if any(k in low for k in TOTAL_KEYWORDS) or _parse_date(ln) or re.search(r"^\s*(sdt|điện thoại|tel|hotline)", low):
            continue
        monies = MONEY_RE.findall(ln)
        if not monies:
            continue
        name_part = re.sub(r"[\d.,]+\s*(đ|d|vnd|vnđ)?\s*$", "", ln).strip(" -:|")
        name_part = re.sub(r"^\s*[\d]+\s*[.)]\s*", "", name_part)
        if len(name_part) < 2:
            continue
        amounts = [_to_int_money(m) or 0 for m in monies]
        if len(amounts) >= 3:
            qty = amounts[0] if amounts[0] <= 1000 else 1
            unit_price = amounts[1]
            total_price = amounts[2]
        elif len(amounts) == 2:
            if amounts[0] <= 1000 and amounts[1] >= amounts[0] * 100:
                qty, unit_price = amounts[0], amounts[1]
                total_price = qty * unit_price
            else:
                qty, unit_price, total_price = 1, amounts[0], amounts[1]
        else:
            qty, unit_price, total_price = 1, amounts[0], amounts[0]
        unit = ""
        m_unit = re.search(r"\b(" + "|".join(sorted(UNIT_WORDS, key=len, reverse=True)) + r")\b", name_part, re.IGNORECASE)
        if m_unit:
            unit = m_unit.group(1).lower()
            name_part = (name_part[: m_unit.start()] + name_part[m_unit.end():]).strip(" -:|")
        items.append(
            {
                "name": name_part[:150] or "Sản phẩm",
                "quantity": qty,
                "unit": unit,
                "unit_price": unit_price,
                "total_price": total_price,
            }
        )
    if total_amount is None and items:
        total_amount = sum(int(i["total_price"]) for i in items)
    return {
        "store_name": store_name,
        "purchase_date": purchase_date,
        "items": items,
        "total_amount": total_amount,
    }


AI_SYSTEM_PROMPT = """Bạn là bộ trích xuất dữ liệu hóa đơn. Chỉ trả về JSON hợp lệ, không giải thích.
Lược đồ JSON:
{
  "store_name": string,
  "purchase_date": "YYYY-MM-DD" hoặc null,
  "items": [{"name": string, "quantity": number, "unit": string, "unit_price": number, "total_price": number}],
  "total_amount": number hoặc null
}
Quy tắc:
- Số tiền là số nguyên VND, bỏ dấu chấm/phẩy phân cách nghìn (30.000 → 30000).
- Không bịa sản phẩm hoặc số tiền không có trong văn bản OCR.
- Nếu không đọc được tổng tiền, để total_amount = null.
- Nếu không rõ ngày mua, để purchase_date = null.
- Tên sản phẩm giữ nguyên tiếng Việt như trong hóa đơn."""


def _sanitize_extracted(data: dict[str, Any]) -> dict[str, Any]:
    def num(v: Any, default: float | None = None) -> float | None:
        if v is None:
            return default
        if isinstance(v, (int, float)):
            return float(v)
        text = str(v).strip()
        if not text:
            return default
        text = re.sub(r"[^\d.,-]", "", text)
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "").replace(".", "")
        try:
            return float(Decimal(text))
        except (InvalidOperation, ValueError):
            return default

    items_raw = data.get("items") or []
    items: list[dict[str, Any]] = []
    if isinstance(items_raw, list):
        for it in items_raw:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()[:150]
            if not name:
                continue
            qty = num(it.get("quantity"), 1) or 1
            unit_price = num(it.get("unit_price"), 0) or 0
            total_price = num(it.get("total_price"), None)
            if total_price is None:
                total_price = qty * unit_price
            items.append(
                {
                    "name": name,
                    "quantity": round(max(qty, 0), 2),
                    "unit": str(it.get("unit") or "").strip()[:30],
                    "unit_price": round(max(unit_price, 0), 2),
                    "total_price": round(max(total_price, 0), 2),
                }
            )
    total = num(data.get("total_amount"), None)
    purchase = data.get("purchase_date")
    if purchase:
        purchase = _parse_date(str(purchase))
    return {
        "store_name": str(data.get("store_name") or "").strip()[:200],
        "purchase_date": purchase,
        "items": items,
        "total_amount": round(total, 2) if total is not None else None,
    }


def validate_totals(extracted: dict[str, Any]) -> list[str]:
    """Backend kiểm tra phép tính: tổng dòng = đơn giá × số lượng; tổng hóa đơn = tổng dòng."""
    warnings: list[str] = []
    items = extracted.get("items") or []
    computed_sum = Decimal("0")
    for idx, it in enumerate(items, 1):
        qty = Decimal(str(it.get("quantity", 1) or 1))
        unit_price = Decimal(str(it.get("unit_price", 0) or 0))
        total_price = Decimal(str(it.get("total_price", 0) or 0))
        expected = qty * unit_price
        if expected > 0 and abs(expected - total_price) > Decimal("1"):
            warnings.append(
                f"Dòng {idx} ('{it.get('name')}'): {qty:g} × {unit_price:,.0f} = {expected:,.0f} đ "
                f"nhưng thành tiền ghi {total_price:,.0f} đ."
            )
        computed_sum += total_price
    total_amount = extracted.get("total_amount")
    if total_amount is None:
        if items:
            warnings.append(
                f"Không đọc được tổng tiền trên hóa đơn — tạm tính theo các dòng: {computed_sum:,.0f} đ."
            )
    elif items and abs(Decimal(str(total_amount)) - computed_sum) > Decimal("1"):
        warnings.append(
            f"Tổng hóa đơn ({Decimal(str(total_amount)):,.0f} đ) không khớp tổng các dòng "
            f"({computed_sum:,.0f} đ). Vui lòng kiểm tra lại."
        )
    return warnings


async def extract_receipt(ocr_text: str) -> tuple[dict[str, Any], bool, list[str]]:
    """Trả về (extracted, ai_used, warnings)."""
    warnings: list[str] = []
    ai_used = False
    data: dict[str, Any] | None = None
    try:
        messages = [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": "Văn bản OCR hóa đơn:\n" + ocr_text[:6000]},
        ]
        raw = await ollama.chat(messages, temperature=0.0, num_predict=700, format_json=True)
        parsed = extract_json(raw)
        if isinstance(parsed, dict):
            data = _sanitize_extracted(parsed)
            ai_used = True
        else:
            warnings.append("AI trả về dữ liệu không đúng cấu trúc — đã dùng bộ phân tích dự phòng.")
    except (OllamaUnavailable, ValueError) as exc:
        logger.info("OCR AI extraction fallback: %s", exc)
        warnings.append("Không thể dùng AI để chuẩn hóa hóa đơn (Ollama không phản hồi) — đã dùng bộ phân tích dự phòng.")
    if data is None:
        data = fallback_parse(ocr_text)
    if not data.get("items"):
        warnings.append("Không nhận dạng được sản phẩm nào — hãy thêm dòng thủ công hoặc chụp lại ảnh rõ hơn.")
    if not data.get("store_name"):
        warnings.append("Không nhận dạng được tên cửa hàng.")
    warnings.extend(validate_totals(data))
    return data, ai_used, warnings


def receipt_to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)
