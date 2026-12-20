"""AI Assistant: nhận diện ý định, trích xuất trường, hỏi lại khi thiếu,
xem trước và CHỈ thực thi sau khi người dùng xác nhận rõ ràng.

Quy trình chuẩn (theo đặc tả):
1. Xác định ý định (intent).
2. Trích xuất các trường bắt buộc.
3. Phát hiện thông tin thiếu/mơ hồ → hỏi lại.
4. Xác thực bằng service backend (ví, danh mục, số dư, ngân sách...).
5. Hiển thị bản xem trước hành động.
6. Chờ xác nhận rõ ràng cho thao tác ghi.
7. Thực thi API tương ứng.
8. Trả về kết quả thật từ API.

Không bao giờ tự bịa giao dịch, số dư, giá hay thống kê; không thực thi thao tác ghi mơ hồ.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.chatbot import AIAction
from app.models.finance import SavingsGoal, Transfer, Wallet
from app.models.user import Category, User
from app.services.finance import D, money

# ---------------------------------------------------------------------------
# Tiện ích
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"(\d+(?:[.,]\d+)*)\s*(k|nghìn|nghin|ngàn|ngan|triệu|trieu|tr|m)?\b", re.IGNORECASE)


def parse_amount(text: str) -> float | None:
    """Trích số tiền từ câu tiếng Việt: '50k', '50.000', '1,5 triệu', '2tr'...

    Bỏ qua các số là ngày/tháng/năm (VD 'tháng 12', '7 ngày', 'ngày 19') và ưu tiên
    số có đơn vị tiền (k/tr/triệu) hoặc giá trị lớn nhất.
    """
    if not text:
        return None
    candidates: list[tuple[float, bool]] = []
    for m in _NUM_RE.finditer(text):
        raw = m.group(1).replace(" ", "")
        unit = (m.group(2) or "").lower()
        before = text[max(0, m.start() - 12) : m.start()].lower()
        after = text[m.end() : m.end() + 10].lower()
        # Bỏ qua số thuộc ngày/tháng/năm/số ngày/số người
        if re.search(r"(tháng|thang|ngày|ngay|năm|nam|tuần|tuan|hạn|han)\s*$", before):
            continue
        if re.match(r"\s*(tháng|thang|ngày|ngay|năm|nam|tuần|tuan|người|nguoi)\b", after):
            continue
        if unit in {"k", "nghìn", "nghin", "ngàn", "ngan"}:
            try:
                value = float(raw.replace(",", ".")) * 1000
            except ValueError:
                continue
        elif unit in {"triệu", "trieu", "tr", "m"}:
            try:
                value = float(raw.replace(",", ".")) * 1_000_000
            except ValueError:
                continue
        else:
            if re.fullmatch(r"\d{1,3}([.,]\d{3})+", raw):
                value = float(raw.replace(".", "").replace(",", ""))
            else:
                try:
                    value = float(raw.replace(",", "."))
                except ValueError:
                    continue
        if value <= 0:
            continue
        candidates.append((value, bool(unit)))
    if not candidates:
        return None
    # Ưu tiên số có đơn vị tiền; nếu không có, lấy số lớn nhất
    with_unit = [v for v, has_unit in candidates if has_unit]
    value = max(with_unit) if with_unit else max(v for v, _ in candidates)
    return round(value, 2)


def parse_date(text: str, today: date | None = None) -> date | None:
    """Hiểu 'hôm nay', 'hôm qua', 'dd/mm', 'dd/mm/yyyy', 'ngày mai'..."""
    today = today or date.today()
    low = text.lower()
    if "hôm nay" in low or "hom nay" in low or "bây giờ" in low:
        return today
    if "hôm qua" in low or "hom qua" in low:
        return today - timedelta(days=1)
    if "ngày mai" in low or "ngay mai" in low or "mai" in low.split():
        return today + timedelta(days=1)
    m = re.search(r"(\d{1,2})[/\-](\d{1,2})(?:[/\-](\d{2,4}))?", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = today.year
        if y:
            year = int(y) + (2000 if len(y) == 2 else 0)
        try:
            return date(year, mo, d)
        except ValueError:
            return None
    return None


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(w in low for w in words)


# ---------------------------------------------------------------------------
# Danh mục & ví: so khớp tên (không phân biệt dấu/hoa thường)
# ---------------------------------------------------------------------------


def _norm(s: str) -> str:
    import unicodedata

    s = s.lower().replace("đ", "d")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.split())


def _kw_in_text(kw: str, text_n: str) -> bool:
    """So khớp từ khóa theo ranh giới từ (tránh 'ao ' khớp giữa 'giao dich')."""
    kw = kw.strip()
    if not kw:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text_n) is not None


def _categories(db: Session, user: User) -> list[Category]:
    return list(
        db.execute(
            select(Category).where((Category.user_id == user.id) | (Category.user_id.is_(None)))
        ).scalars().all()
    )


def _match_category(db: Session, user: User, text: str, txn_type: str) -> Category | None:
    text_n = _norm(text)
    # Từ khóa gợi ý danh mục phổ biến (tên món/khoản chi không trùng tên danh mục).
    # Khóa là tên danh mục đã chuẩn hóa (bỏ dấu) để khớp với _norm(c.name).
    hints: dict[str, tuple[str, ...]] = {
        "an uong": ("an ", "uong", "com ", "pho ", "bun ", "ca phe", "tra sua", "di cho", "thuc pham", "sang ", "trua", "toi ", "quan ", "cho ", "cafe"),
        "di chuyen": ("xe buyt", "bus", "xang", "grab", "taxi", "gui xe", "di lai", "ve xe", "tau ", "tien xe"),
        "hoc tap": ("hoc phi", "sach ", "giao trinh", "khoa hoc", "tieng anh", "hoc ", "sach vo"),
        "mua sam": ("quan ao", "giay ", "do moi", "mua sam", "dien thoai", "laptop", "my pham"),
        "giai tri": ("xem phim", "phim", "game", "ca nhac", "giai tri", "du lich"),
        "nha o": ("tien nha", "tien phong", "thue nha", "nha o", "tien tro"),
        "hoa don": ("tien dien", "tien nuoc", "dien nuoc", "hoa don", "internet", "wifi"),
        "suc khoe": ("thuoc", "kham ", "benh vien", "suc khoe", "gym", "y te"),
        "thu nhap": ("luong", "thuong", "thu nhap", "ban ", "ban do"),
    }
    best: tuple[int, Category] | None = None
    for c in _categories(db, user):
        if c.type != txn_type:
            continue
        name_n = _norm(c.name)
        score = 0
        if name_n and name_n in text_n:
            score = 100 + len(name_n)
        else:
            for kw in hints.get(name_n, ()):
                if _kw_in_text(kw, text_n):
                    score = max(score, len(kw))
        if score and (best is None or score > best[0]):
            best = (score, c)
    return best[1] if best else None


def _wallets(db: Session, user: User) -> list[Wallet]:
    return list(
        db.execute(
            select(Wallet).where(Wallet.user_id == user.id).order_by(Wallet.created_at.asc())
        ).scalars().all()
    )


def _match_wallet(db: Session, user: User, text: str) -> Wallet | None:
    text_n = _norm(text)
    best: tuple[int, Wallet] | None = None
    for w in _wallets(db, user):
        name_n = _norm(w.name)
        if name_n and name_n in text_n:
            score = len(name_n)
            if best is None or score > best[0]:
                best = (score, w)
    return best[1] if best else None


# ---------------------------------------------------------------------------
# Nhận diện ý định
# ---------------------------------------------------------------------------

INTENT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("create_transfer", ("chuyển tiền", "chuyen tien", "chuyển ví", "chuyen vi", "chuyển từ", "chuyen tu", "chuyển khoản", "chuyen khoan")),
    ("query_budget", ("ngân sách", "ngan sach", "hạn mức", "han muc", "còn lại", "con lai")),
    ("query_wallet", ("số dư", "so du", "tài sản", "tai san", "tiền mặt", "tien mat", "ví của tôi", "vi cua toi")),
    ("query_spending", ("chi tiêu", "chi tieu", "thống kê", "thong ke", "chi bao nhiêu", "chi bao nhieu", "báo cáo", "bao cao", "tình hình", "tinh hinh", "tổng chi", "tong chi", "tổng thu", "tong thu", "phân tích", "phan tich", "nhận xét", "nhan xet")),
    ("query_goal", ("mục tiêu", "muc tieu", "tiết kiệm", "tiet kiem", "quỹ", "quy")),
]

_QUESTION_WORDS = ("?", "bao nhiêu", "bao nhieu", "thế nào", "the nao", "nên ", "nen ", "có nên", "co nen", "là gì", "la gi", "như thế nào", "ra sao", "tình hình", "tinh hinh", "nhận xét", "nhan xet", "phân tích", "phan tich", "còn bao", "con bao", "được không", "duoc khong")

_WRITE_VERBS = ("thêm", "them", "ghi ", "tạo", "tao", "lập", "lap", "đặt", "dat", "thiết lập", "thiet lap", "nhập", "nhap", "lưu", "luu", "chuyển", "chuyen", "cập nhật", "cap nhat", "set ")


def detect_intent(text: str) -> str:
    low = text.lower().strip()
    is_question = any(q in low for q in _QUESTION_WORDS)
    has_write_verb = any(v in low for v in _WRITE_VERBS)

    # 1) Thao tác ghi rõ ràng
    if _contains_any(low, ("chuyển tiền", "chuyen tien", "chuyển ví", "chuyen vi", "chuyển khoản", "chuyen khoan", "chuyển từ", "chuyen tu")):
        return "create_transfer"
    if has_write_verb and _contains_any(low, ("ngân sách", "ngan sach", "hạn mức", "han muc")):
        return "create_budget"
    if has_write_verb and _contains_any(low, ("mục tiêu", "muc tieu", "quỹ tiết kiệm", "quy tiet kiem")):
        return "create_goal"
    if has_write_verb and _contains_any(low, ("thực đơn", "thuc don", "meal plan")):
        return "create_meal_plan"
    if has_write_verb and _contains_any(low, ("giao dịch", "giao dich", "khoản chi", "khoan chi", "khoản thu", "khoan thu", "chi tiêu", "chi tieu")):
        return "create_transaction"
    # Câu kể đã mua/đã chi (không phải câu hỏi) → ghi giao dịch
    if not is_question and _contains_any(low, ("đã mua", "da mua", "đã chi", "da chi", "vừa mua", "vua mua", "vừa chi", "vua chi", "mới mua", "moi mua")):
        return "create_transaction"
    # Câu ngắn dạng "ăn sáng 30k tiền mặt" (có số tiền, không phải câu hỏi) → ghi giao dịch
    if not is_question and parse_amount(text) is not None and len(low.split()) <= 12 and _contains_any(low, ("ăn ", "an ", "uống", "uong", "mua", "đi chợ", "di cho", "cà phê", "ca phe", "trà sữa", "tra sua", "xăng", "xang", "học phí", "hoc phi", "tiền ", "tien ")):
        return "create_transaction"

    # 2) Truy vấn
    for intent, words in INTENT_KEYWORDS:
        if any(w in low for w in words):
            return intent
    return "chat"


# ---------------------------------------------------------------------------
# Trích xuất trường cho từng ý định
# ---------------------------------------------------------------------------


def extract_create_transaction(db: Session, user: User, text: str) -> dict[str, Any]:
    """Trích giao dịch: loại thu/chi, số tiền, danh mục, ví, ngày, tên."""
    low = text.lower()
    txn_type = "income" if _contains_any(low, ("thu nhập", "thu nhap", "nhận lương", "nhan luong", "lương", "luong", "được trả", "thu ")) else "expense"
    if _contains_any(low, ("chi ", "chi tiêu", "mua", "trả", "tra ", "đã chi", "đã mua", "tốn", "het", "hết", "ăn ", "an ", "uống", "uong", "tiền nhà", "tien nha", "học phí", "hoc phi")):
        txn_type = "expense"
    amount = parse_amount(text)
    category = _match_category(db, user, text, txn_type)
    wallet = _match_wallet(db, user, text)
    txn_date = parse_date(text) or date.today()

    # Tên giao dịch: lấy cụm sau "cho"/"mua"/"tên là" hoặc phần đầu câu bỏ số tiền
    name = ""
    m = re.search(r"(?:tên là|ten la|ghi là|ghi la|nội dung|noi dung)\s+[\"']?([^,;\"']+)", text, re.IGNORECASE)
    if m:
        name = m.group(1).strip()
    if not name:
        # bỏ số tiền + các từ khóa (mỗi nhánh phải khớp ít nhất 1 từ, tránh khớp chuỗi rỗng)
        cleaned = re.sub(
            r"(?i)\b(?:thêm|them|ghi|tạo|tao)\b|\b(?:giao dịch|giao dich|khoản chi|khoan chi|khoản thu|khoan thu|chi tiêu|chi tieu)\b",
            " ",
            text,
        )
        cleaned = _NUM_RE.sub(" ", cleaned)
        cleaned = re.sub(
            r"(?i)\b(?:hôm nay|hom nay|hôm qua|hom qua|ngày mai|ngay mai|bằng|bang|vào|vao|cho|với|voi|từ|tu|ví|vi|tiền mặt|tien mat|tài khoản ngân hàng|tai khoan ngan hang|ví điện tử|vi dien tu|ví tiết kiệm|vi tiet kiem|vào ví|vao vi|vào danh mục|vao danh muc|danh mục|danh muc)\b|\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?",
            " ",
            cleaned,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
        name = cleaned[:120] if cleaned else ""
    if not name:
        name = "Khoản chi" if txn_type == "expense" else "Khoản thu"

    missing: list[str] = []
    if amount is None:
        missing.append("amount")
    if category is None:
        missing.append("category")
    return {
        "type": txn_type,
        "amount": amount,
        "category_id": category.id if category else None,
        "category_name": category.name if category else None,
        "wallet_id": wallet.id if wallet else None,
        "wallet_name": wallet.name if wallet else None,
        "transaction_date": txn_date.isoformat(),
        "name": name,
        "note": "",
        "missing": missing,
    }


def extract_create_transfer(db: Session, user: User, text: str) -> dict[str, Any]:
    amount = parse_amount(text)
    wallets = _wallets(db, user)
    # Tìm "từ <ví nguồn>" và "sang/đến/qua <ví đích>"
    source = None
    destination = None
    m = re.search(r"(?:từ|tu)\s+(?:ví|vi)?\s*([^,;]+?)\s+(?:sang|đến|den|qua|vào|vao)\s+(?:ví|vi)?\s*([^,;]+?)(?:\s+(?:số tiền|so tien|với|voi|ngày|ngay|$))", text, re.IGNORECASE)
    if m:
        source = _match_wallet(db, user, m.group(1))
        destination = _match_wallet(db, user, m.group(2))
    if source is None or destination is None:
        # tìm theo thứ tự xuất hiện trong câu
        found: list[Wallet] = []
        for w in wallets:
            idx = _norm(text).find(_norm(w.name))
            if idx >= 0 and w not in found:
                found.append(w)
        found.sort(key=lambda w: _norm(text).find(_norm(w.name)))
        if len(found) >= 2:
            if source is None:
                source = found[0]
            if destination is None:
                destination = found[1]
    txn_date = parse_date(text) or date.today()
    missing: list[str] = []
    if amount is None:
        missing.append("amount")
    if source is None:
        missing.append("source_wallet")
    if destination is None:
        missing.append("destination_wallet")
    return {
        "source_wallet_id": source.id if source else None,
        "source_wallet_name": source.name if source else None,
        "destination_wallet_id": destination.id if destination else None,
        "destination_wallet_name": destination.name if destination else None,
        "amount": amount,
        "transfer_date": txn_date.isoformat(),
        "note": "",
        "missing": missing,
    }


def extract_create_budget(db: Session, user: User, text: str) -> dict[str, Any]:
    amount = parse_amount(text)
    category = _match_category(db, user, text, "expense")
    today = date.today()
    month = today.strftime("%Y-%m")
    m = re.search(r"tháng\s*(\d{1,2})(?:\s*/\s*(\d{4}))?", text, re.IGNORECASE)
    if m:
        mo = int(m.group(1))
        yr = int(m.group(2)) if m.group(2) else today.year
        if 1 <= mo <= 12:
            month = f"{yr:04d}-{mo:02d}"
    missing: list[str] = []
    if amount is None:
        missing.append("amount")
    if category is None:
        missing.append("category")
    return {
        "category_id": category.id if category else None,
        "category_name": category.name if category else None,
        "amount": amount,
        "month": month,
        "period_type": "monthly",
        "missing": missing,
    }


def extract_create_goal(db: Session, user: User, text: str) -> dict[str, Any]:
    amount = parse_amount(text)
    name = ""
    m = re.search(r"(?:mục tiêu|muc tieu|quỹ|quy|tên là|ten la)\s+(?:tiết kiệm\s+)?[\"']?([^,;]+?)[\"']?(?:\s+(?:với|số tiền|so tien|trị giá|tri gia|mục tiêu|muc tieu|$))", text, re.IGNORECASE)
    if m:
        name = m.group(1).strip()
    if not name:
        cleaned = re.sub(r"(?i)(tạo|tao|thêm|them|mục tiêu|muc tieu|tiết kiệm|tiet kiem|quỹ|quy)", " ", text)
        cleaned = _NUM_RE.sub(" ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
        name = cleaned[:100] or ""
    deadline = None
    m_deadline = re.search(r"(?:hạn|han|trước|truoc|đến|den|trong)\s*(?:ngày|ngay)?\s*(\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?|\d+\s*tháng)", text, re.IGNORECASE)
    if m_deadline:
        if "tháng" in m_deadline.group(1).lower():
            months = int(re.search(r"\d+", m_deadline.group(1)).group(0))
            deadline = (date.today() + timedelta(days=30 * months)).isoformat()
        else:
            d = parse_date(m_deadline.group(1))
            deadline = d.isoformat() if d else None
    missing: list[str] = []
    if amount is None:
        missing.append("amount")
    if not name:
        missing.append("name")
    return {
        "name": name,
        "target_amount": amount,
        "current_amount": 0,
        "deadline": deadline,
        "note": "",
        "missing": missing,
    }


def extract_create_meal_plan(db: Session, user: User, text: str) -> dict[str, Any]:
    low = text.lower()
    days = 7 if _contains_any(low, ("tuần", "tuan", "7 ngày", "7 ngay")) else 1
    daily = None
    m = re.search(r"(\d[\d.,]*\s*(?:k|nghìn|ngàn|triệu|tr|đ|d)?)\s*(?:/|mỗi|moi)\s*ngày", low)
    if m:
        daily = parse_amount(m.group(1))
    if daily is None:
        m2 = re.search(r"(?:ngân sách|ngan sach)\s*(?:là|la)?\s*(\d[\d.,]*\s*(?:k|nghìn|ngàn|triệu|tr)?)", low)
        if m2:
            daily = parse_amount(m2.group(1))
    # Không bắt buộc: nếu thiếu ngân sách → backend dùng ngân sách Ăn uống còn lại
    return {
        "days": days,
        "people_count": 1,
        "daily_budget": daily,
        "total_budget": None,
        "meal_types": ["breakfast", "lunch", "dinner"],
        "available_ingredients": [],
        "missing": [],
    }


# ---------------------------------------------------------------------------
# Kiểm tra & xem trước
# ---------------------------------------------------------------------------


def validate_action(db: Session, user: User, action_type: str, payload: dict[str, Any]) -> tuple[list[str], str]:
    """Trả về (danh sách lỗi, preview). Lỗi rỗng = hợp lệ để xem trước/xác nhận."""
    errors: list[str] = []
    if action_type == "create_transaction":
        cat = db.get(Category, payload.get("category_id") or "")
        if cat is None or (cat.user_id is not None and cat.user_id != user.id):
            errors.append("Danh mục không tồn tại.")
        elif cat.type != payload.get("type"):
            errors.append("Danh mục không khớp loại giao dịch.")
        if payload.get("wallet_id"):
            w = db.get(Wallet, payload["wallet_id"])
            if w is None or w.user_id != user.id or not w.is_active:
                errors.append("Ví không tồn tại hoặc đã ẩn.")
        if not payload.get("amount") or payload["amount"] <= 0:
            errors.append("Số tiền phải lớn hơn 0.")
        preview = (
            f"Loại: {'Thu nhập' if payload.get('type') == 'income' else 'Chi tiêu'}\n"
            f"Tên: {payload.get('name')}\n"
            f"Số tiền: {payload.get('amount'):,.0f} đ\n"
            f"Danh mục: {payload.get('category_name') or '—'}\n"
            f"Ví: {payload.get('wallet_name') or 'Ví mặc định'}\n"
            f"Ngày: {payload.get('transaction_date')}"
        ).replace(",", ".")
    elif action_type == "create_transfer":
        src = db.get(Wallet, payload.get("source_wallet_id") or "")
        dst = db.get(Wallet, payload.get("destination_wallet_id") or "")
        if src is None or src.user_id != user.id or not src.is_active:
            errors.append("Ví nguồn không hợp lệ.")
        if dst is None or dst.user_id != user.id or not dst.is_active:
            errors.append("Ví đích không hợp lệ.")
        if src and dst and src.id == dst.id:
            errors.append("Ví nguồn và ví đích phải khác nhau.")
        if not payload.get("amount") or payload["amount"] <= 0:
            errors.append("Số tiền phải lớn hơn 0.")
        if src and dst and payload.get("amount"):
            from app.services.wallet import wallet_balance

            bal = wallet_balance(db, src)["balance"]
            if payload["amount"] > bal:
                errors.append(f"Ví nguồn '{src.name}' chỉ có {bal:,.0f} đ, không đủ để chuyển.".replace(",", "."))
        preview = (
            f"Chuyển từ: {src.name if src else '—'}\n"
            f"Sang ví: {dst.name if dst else '—'}\n"
            f"Số tiền: {payload.get('amount'):,.0f} đ\n"
            f"Ngày: {payload.get('transfer_date')}\n"
            "Không tính là thu nhập/chi tiêu, tổng tài sản không đổi."
        ).replace(",", ".")
    elif action_type == "create_budget":
        cat = db.get(Category, payload.get("category_id") or "")
        if cat is None or (cat.user_id is not None and cat.user_id != user.id):
            errors.append("Danh mục không tồn tại.")
        if not payload.get("amount") or payload["amount"] <= 0:
            errors.append("Số tiền ngân sách phải lớn hơn 0.")
        preview = (
            f"Danh mục: {payload.get('category_name') or '—'}\n"
            f"Hạn mức: {payload.get('amount'):,.0f} đ\n"
            f"Tháng: {payload.get('month')}"
        ).replace(",", ".")
    elif action_type == "create_goal":
        if not payload.get("target_amount") or payload["target_amount"] <= 0:
            errors.append("Số tiền mục tiêu phải lớn hơn 0.")
        preview = (
            f"Tên mục tiêu: {payload.get('name') or '—'}\n"
            f"Số tiền mục tiêu: {payload.get('target_amount'):,.0f} đ\n"
            f"Hạn: {payload.get('deadline') or 'Không đặt hạn'}"
        ).replace(",", ".")
    elif action_type == "create_meal_plan":
        preview = (
            f"Số ngày: {payload.get('days')}\n"
            f"Ngân sách/ngày: {(payload.get('daily_budget') or 0):,.0f} đ" if payload.get("daily_budget") else "Ngân sách: theo ngân sách Ăn uống còn lại"
        )
        preview = (
            f"Số ngày: {payload.get('days')}\n"
            + (f"Ngân sách/ngày: {payload['daily_budget']:,.0f} đ" if payload.get("daily_budget") else "Ngân sách: dùng ngân sách danh mục Ăn uống còn lại")
        ).replace(",", ".")
    else:
        errors.append("Loại hành động không hỗ trợ.")
        preview = ""
    return errors, preview


# ---------------------------------------------------------------------------
# Lưu / thực thi hành động
# ---------------------------------------------------------------------------


def action_to_dict(action: AIAction) -> dict[str, Any]:
    def _loads(raw: str, default: Any) -> Any:
        try:
            return json.loads(raw or "")
        except ValueError:
            return default

    return {
        "id": action.id,
        "conversation_id": action.conversation_id,
        "action_type": action.action_type,
        "payload": _loads(action.payload_json, {}),
        "preview": action.preview,
        "status": action.status,
        "question": action.question,
        "result": _loads(action.result_json, {}),
        "created_at": action.created_at,
        "updated_at": action.updated_at,
    }


def execute_action(db: Session, user: User, action: AIAction) -> dict[str, Any]:
    """Thực thi hành động đã được xác nhận bằng service/API thật. Trả kết quả thật."""
    payload = json.loads(action.payload_json or "{}")
    t = action.action_type
    if t == "create_transaction":
        from app.models.finance import Transaction
        from app.services.wallet import default_wallet, ensure_default_wallet

        wallet = db.get(Wallet, payload.get("wallet_id")) if payload.get("wallet_id") else None
        if wallet is None:
            ensure_default_wallet(db, user)
            wallet = default_wallet(db, user)
        txn = Transaction(
            user_id=user.id,
            wallet_id=wallet.id if wallet else None,
            category_id=payload["category_id"],
            name=payload["name"],
            amount=Decimal(str(payload["amount"])),
            type=payload["type"],
            transaction_date=date.fromisoformat(payload["transaction_date"]),
            note=payload.get("note", ""),
            source="ai",
            status="posted",
        )
        db.add(txn)
        db.commit()
        db.refresh(txn)
        from app.services.finance import generate_alerts

        generate_alerts(db, user)
        return {"transaction_id": txn.id, "amount": money(txn.amount), "wallet": wallet.name if wallet else None}
    if t == "create_transfer":
        transfer = Transfer(
            user_id=user.id,
            source_wallet_id=payload["source_wallet_id"],
            destination_wallet_id=payload["destination_wallet_id"],
            amount=Decimal(str(payload["amount"])),
            transfer_date=date.fromisoformat(payload["transfer_date"]),
            note=payload.get("note", "") or "Chuyển ví qua Trợ lý AI",
            status="completed",
        )
        db.add(transfer)
        db.commit()
        db.refresh(transfer)
        return {"transfer_id": transfer.id, "amount": money(transfer.amount)}
    if t == "create_budget":
        from app.models.finance import Budget
        from app.services.finance import month_bounds

        month_date = month_bounds(payload["month"])[0]
        budget = Budget(
            user_id=user.id,
            category_id=payload["category_id"],
            month=month_date,
            amount=Decimal(str(payload["amount"])),
            period_type="monthly",
        )
        db.add(budget)
        db.commit()
        db.refresh(budget)
        from app.services.finance import generate_alerts

        generate_alerts(db, user)
        return {"budget_id": budget.id, "amount": money(budget.amount)}
    if t == "create_goal":
        goal = SavingsGoal(
            user_id=user.id,
            name=payload["name"],
            target_amount=Decimal(str(payload["target_amount"])),
            current_amount=Decimal(str(payload.get("current_amount") or 0)),
            deadline=date.fromisoformat(payload["deadline"]) if payload.get("deadline") else None,
            note=payload.get("note", ""),
        )
        db.add(goal)
        db.commit()
        db.refresh(goal)
        return {"goal_id": goal.id, "target_amount": money(goal.target_amount)}
    if t == "create_meal_plan":
        # Thực thi qua service thực đơn (backend tính chi phí); trả id thực đơn thật
        from app.services.finance import food_budget_state
        from app.services.meal import generate_plan

        fb = food_budget_state(db, user)
        daily = payload.get("daily_budget")
        if daily is None and fb["has_budget"]:
            daily = fb["remaining_per_day"]
        plan = generate_plan(
            db,
            user,
            start_date=date.today(),
            days=int(payload.get("days") or 7),
            people_count=int(payload.get("people_count") or 1),
            daily_budget=daily,
            total_budget=None,
            available=list(payload.get("available_ingredients") or []),
            preferred=[],
            disliked=[],
            max_cook_minutes=60,
            goal="",
            meal_types=list(payload.get("meal_types") or ["breakfast", "lunch", "dinner"]),
            title="Thực đơn tạo bởi Trợ lý AI",
        )
        return {"meal_plan_id": plan.id, "estimated_cost": money(plan.estimated_cost)}
    raise ValueError("Loại hành động không hỗ trợ")
