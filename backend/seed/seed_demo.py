"""Dữ liệu demo cho SmartSpend AI: tài khoản demo, giao dịch, ngân sách, món ăn, thực phẩm.

Chạy:  python -m seed.seed_demo  (trong thư mục backend, với venv đã cài dependencies)

Tài khoản demo: demo@smartspend.vn / Demo@12345
Idempotent: chạy nhiều lần không tạo trùng dữ liệu (trừ giao dịch demo chỉ tạo khi chưa có).
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    Budget,
    Category,
    FoodPrice,
    FoodProduct,
    Recipe,
    RecipeIngredient,
    SavingsGoal,
    Transaction,
    Transfer,
    User,
    UserSettings,
    Wallet,
)
from app.services.finance import month_bounds, month_key, seed_default_categories  # noqa: E402
from app.services.wallet import ensure_default_wallet, seed_default_wallets  # noqa: E402

DEMO_EMAIL = "demo@smartspend.vn"
DEMO_PASSWORD = "Demo@12345"

# ---------------------------------------------------------------------------
# Dữ liệu thực phẩm & giá tham khảo (giá VND, nguồn "Dữ liệu mẫu tham khảo")
# Giá là giá tham khảo nhập tay, KHÔNG phải giá realtime từ cửa hàng.
# ---------------------------------------------------------------------------
FOOD_PRODUCTS = [
    # name, unit, category, calories(100g), protein, fat, carbs, price, description
    ("Trứng gà", "quả", "Trứng & sữa", 155, 13.0, 11.0, 1.1, 3500, "Trứng gà tươi"),
    ("Gạo trắng", "kg", "Ngũ cốc", 365, 7.1, 0.7, 80.0, 18000, "Gạo trắng thường"),
    ("Ức gà", "kg", "Thịt", 165, 31.0, 3.6, 0.0, 85000, "Ức gà phi lê"),
    ("Thịt heo nạc", "kg", "Thịt", 143, 26.0, 3.5, 0.0, 110000, "Thịt heo nạc vai"),
    ("Cá basa phi lê", "kg", "Thủy sản", 90, 15.0, 3.0, 0.0, 75000, "Cá basa phi lê đông lạnh"),
    ("Đậu phụ", "miếng", "Đậu & đậu phụ", 76, 8.1, 4.8, 1.9, 6000, "Đậu phụ trắng"),
    ("Cải xanh", "kg", "Rau củ", 15, 1.5, 0.2, 2.2, 22000, "Rau cải xanh"),
    ("Rau muống", "kg", "Rau củ", 19, 2.6, 0.2, 2.4, 18000, "Rau muống"),
    ("Cà chua", "kg", "Rau củ", 18, 0.9, 0.2, 3.9, 25000, "Cà chua chín"),
    ("Hành lá", "bó", "Rau củ", 32, 1.8, 0.2, 7.3, 5000, "Hành lá"),
    ("Tỏi", "kg", "Rau củ", 149, 6.4, 0.5, 33.0, 60000, "Tỏi khô"),
    ("Dầu ăn", "lít", "Gia vị", 884, 0.0, 100.0, 0.0, 42000, "Dầu ăn thực vật"),
    ("Nước mắm", "lít", "Gia vị", 35, 5.0, 0.0, 3.0, 35000, "Nước mắm cá cơm"),
    ("Muối", "kg", "Gia vị", 0, 0.0, 0.0, 0.0, 6000, "Muối i-ốt"),
    ("Đường", "kg", "Gia vị", 387, 0.0, 0.0, 100.0, 22000, "Đường trắng"),
    ("Mì gói", "gói", "Mì & bún", 448, 9.0, 17.0, 64.0, 4500, "Mì ăn liền"),
    ("Bánh mì", "ổ", "Bánh mì", 265, 9.0, 3.2, 49.0, 12000, "Bánh mì sandwich"),
    ("Sữa tươi", "hộp", "Sữa", 61, 3.2, 3.4, 4.8, 9000, "Sữa tươi 180ml"),
    ("Chuối", "kg", "Trái cây", 89, 1.1, 0.3, 22.8, 25000, "Chuối chín"),
    ("Táo", "kg", "Trái cây", 52, 0.3, 0.2, 14.0, 45000, "Táo nhập khẩu"),
    ("Đậu đen", "kg", "Đậu & đậu phụ", 132, 8.9, 0.5, 23.7, 35000, "Đậu đen khô"),
    ("Bí đao", "kg", "Rau củ", 13, 0.4, 0.2, 3.0, 15000, "Bí đao"),
    ("Khoai lang", "kg", "Rau củ", 86, 1.6, 0.1, 20.1, 20000, "Khoai lang"),
    ("Sữa chua", "hộp", "Sữa", 100, 4.0, 4.5, 10.0, 8000, "Sữa chua 100g"),
]

RECIPES = [
    {
        "name": "Trứng chiên cà chua",
        "description": "Món trứng chiên cà chua nhanh gọn, giàu đạm, phù hợp bữa sáng hoặc bữa tối.",
        "meal_type": "breakfast",
        "cook_minutes": 10,
        "servings": 1,
        "calories": 320,
        "tags": ["tiết kiệm", "nhanh", "giàu đạm"],
        "instructions": [
            "Đánh tan 2 quả trứng với chút muối.",
            "Phi thơm hành, cho cà chua cắt múi cau vào xào mềm.",
            "Đổ trứng vào, đảo nhẹ đến khi chín tới.",
        ],
        "ingredients": [("Trứng gà", 2, "quả"), ("Cà chua", 1, "quả"), ("Hành lá", 0.1, "bó"), ("Dầu ăn", 0.01, "lít")],
    },
    {
        "name": "Bánh mì trứng ốp la",
        "description": "Bánh mì với trứng ốp la, nhanh và rẻ cho bữa sáng sinh viên.",
        "meal_type": "breakfast",
        "cook_minutes": 8,
        "servings": 1,
        "calories": 380,
        "tags": ["tiết kiệm", "nhanh"],
        "instructions": ["Rán trứng ốp la với chút dầu.", "Nướng bánh mì cho giòn.", "Kẹp trứng vào bánh mì, rắc chút muối."],
        "ingredients": [("Bánh mì", 1, "ổ"), ("Trứng gà", 1, "quả"), ("Dầu ăn", 0.005, "lít")],
    },
    {
        "name": "Cháo trứng gà",
        "description": "Cháo trứng gà nóng hổi, dễ tiêu, tiết kiệm.",
        "meal_type": "breakfast",
        "cook_minutes": 25,
        "servings": 2,
        "calories": 210,
        "tags": ["tiết kiệm", "dễ tiêu"],
        "instructions": ["Vo gạo, nấu cháo với nước trong 20 phút.", "Đập trứng vào khuấy đều, nêm nước mắm.", "Rắc hành lá và tiêu."],
        "ingredients": [("Gạo trắng", 0.1, "kg"), ("Trứng gà", 2, "quả"), ("Hành lá", 0.1, "bó"), ("Nước mắm", 0.01, "lít")],
    },
    {
        "name": "Sữa chua chuối yến mạch",
        "description": "Bữa sáng lành mạnh, ít nấu, no lâu.",
        "meal_type": "breakfast",
        "cook_minutes": 5,
        "servings": 1,
        "calories": 290,
        "tags": ["lành mạnh", "nhanh"],
        "instructions": ["Cắt chuối thành lát.", "Trộn sữa chua với chuối và yến mạch (nếu có)."],
        "ingredients": [("Sữa chua", 1, "hộp"), ("Chuối", 0.1, "kg")],
    },
    {
        "name": "Cơm gà xào cải xanh",
        "description": "Cơm trưa đủ chất với ức gà xào cải xanh.",
        "meal_type": "lunch",
        "cook_minutes": 25,
        "servings": 2,
        "calories": 520,
        "tags": ["giàu đạm", "lành mạnh"],
        "instructions": ["Nấu cơm.", "Ức gà cắt miếng, ướp nước mắm, xào chín.", "Xào cải xanh, trộn chung với gà.", "Dọn kèm cơm."],
        "ingredients": [("Gạo trắng", 0.2, "kg"), ("Ức gà", 0.2, "kg"), ("Cải xanh", 0.2, "kg"), ("Tỏi", 0.01, "kg"), ("Dầu ăn", 0.01, "lít")],
    },
    {
        "name": "Cơm thịt heo nạc xào rau muống",
        "description": "Cơm trưa thịt heo nạc xào rau muống, cân bằng dinh dưỡng.",
        "meal_type": "lunch",
        "cook_minutes": 25,
        "servings": 2,
        "calories": 560,
        "tags": ["giàu đạm"],
        "instructions": ["Nấu cơm.", "Thịt heo nạc thái mỏng, xào chín với tỏi.", "Cho rau muống vào xào nhanh, nêm nước mắm.", "Dọn với cơm."],
        "ingredients": [("Gạo trắng", 0.2, "kg"), ("Thịt heo nạc", 0.2, "kg"), ("Rau muống", 0.25, "kg"), ("Tỏi", 0.01, "kg"), ("Dầu ăn", 0.01, "lít")],
    },
    {
        "name": "Cơm cá basa kho cà chua",
        "description": "Cá basa kho cà chua đậm đà, giá rẻ, giàu đạm.",
        "meal_type": "lunch",
        "cook_minutes": 30,
        "servings": 2,
        "calories": 480,
        "tags": ["tiết kiệm", "giàu đạm"],
        "instructions": ["Cá basa rửa sạch, cắt khúc.", "Xào cà chua với tỏi cho mềm.", "Cho cá vào kho với nước mắm, đường trong 15 phút.", "Dọn với cơm."],
        "ingredients": [("Gạo trắng", 0.2, "kg"), ("Cá basa phi lê", 0.25, "kg"), ("Cà chua", 0.15, "kg"), ("Tỏi", 0.01, "kg"), ("Nước mắm", 0.02, "lít"), ("Đường", 0.01, "kg")],
    },
    {
        "name": "Cơm đậu phụ sốt cà chua",
        "description": "Món chay tiết kiệm với đậu phụ và cà chua.",
        "meal_type": "lunch",
        "cook_minutes": 20,
        "servings": 2,
        "calories": 400,
        "tags": ["tiết kiệm", "món chay"],
        "instructions": ["Đậu phụ cắt miếng, chiên vàng.", "Xào cà chua, thêm nước mắm và đường, cho đậu vào sốt 5 phút.", "Rắc hành lá, dọn với cơm."],
        "ingredients": [("Gạo trắng", 0.2, "kg"), ("Đậu phụ", 4, "miếng"), ("Cà chua", 0.15, "kg"), ("Hành lá", 0.1, "bó"), ("Dầu ăn", 0.02, "lít"), ("Nước mắm", 0.01, "lít")],
    },
    {
        "name": "Mì gói trứng rau",
        "description": "Mì gói nấu trứng và rau muống, cứu đói nhanh gọn.",
        "meal_type": "dinner",
        "cook_minutes": 10,
        "servings": 1,
        "calories": 520,
        "tags": ["tiết kiệm", "nhanh"],
        "instructions": ["Đun nước sôi, cho mì và rau muống vào.", "Đập trứng vào nấu chín.", "Nêm gói gia vị (bớt lại một nửa để đỡ mặn)."],
        "ingredients": [("Mì gói", 1, "gói"), ("Trứng gà", 1, "quả"), ("Rau muống", 0.1, "kg")],
    },
    {
        "name": "Cơm trứng chiên",
        "description": "Cơm chiên trứng đơn giản, tận dụng cơm nguội.",
        "meal_type": "dinner",
        "cook_minutes": 12,
        "servings": 1,
        "calories": 460,
        "tags": ["tiết kiệm", "nhanh"],
        "instructions": ["Đánh trứng, đổ vào chảo dầu nóng.", "Cho cơm nguội vào đảo đều tay.", "Nêm nước mắm, hành lá, đảo thêm 2 phút."],
        "ingredients": [("Gạo trắng", 0.1, "kg"), ("Trứng gà", 2, "quả"), ("Hành lá", 0.1, "bó"), ("Dầu ăn", 0.01, "lít"), ("Nước mắm", 0.005, "lít")],
    },
    {
        "name": "Đậu đen nấu cháo",
        "description": "Cháo đậu đen bổ dưỡng, tiết kiệm, phù hợp bữa tối.",
        "meal_type": "dinner",
        "cook_minutes": 40,
        "servings": 2,
        "calories": 280,
        "tags": ["tiết kiệm", "món chay"],
        "instructions": ["Ngâm đậu đen 2 giờ.", "Nấu đậu với gạo và nước đến khi mềm.", "Nêm chút muối, dọn nóng."],
        "ingredients": [("Đậu đen", 0.1, "kg"), ("Gạo trắng", 0.1, "kg"), ("Muối", 0.005, "kg")],
    },
    {
        "name": "Bí đao xào tỏi",
        "description": "Rau xào thanh mát, rẻ, dễ làm cho bữa tối.",
        "meal_type": "dinner",
        "cook_minutes": 12,
        "servings": 2,
        "calories": 90,
        "tags": ["tiết kiệm", "món chay"],
        "instructions": ["Bí đao gọt vỏ, thái lát.", "Phi thơm tỏi, xào bí đao đến chín mềm.", "Nêm nước mắm, rắc hành lá."],
        "ingredients": [("Bí đao", 0.3, "kg"), ("Tỏi", 0.01, "kg"), ("Hành lá", 0.1, "bó"), ("Dầu ăn", 0.01, "lít"), ("Nước mắm", 0.005, "lít")],
    },
    {
        "name": "Khoai lang luộc",
        "description": "Khoai lang luộc thay cơm, ít calo, no lâu.",
        "meal_type": "dinner",
        "cook_minutes": 20,
        "servings": 2,
        "calories": 180,
        "tags": ["lành mạnh", "món chay"],
        "instructions": ["Rửa sạch khoai lang.", "Luộc khoai trong 15-20 phút đến khi chín mềm.", "Bóc vỏ, dùng nóng."],
        "ingredients": [("Khoai lang", 0.3, "kg")],
    },
    {
        "name": "Cơm thịt heo nạc kho trứng",
        "description": "Thịt heo kho trứng đậm đà, đưa cơm, phù hợp bữa tối.",
        "meal_type": "dinner",
        "cook_minutes": 40,
        "servings": 2,
        "calories": 600,
        "tags": ["giàu đạm"],
        "instructions": ["Thịt heo thái khối, ướp nước mắm và đường.", "Kho thịt với nước trong 20 phút.", "Thêm trứng luộc vào kho cùng 10 phút nữa.", "Dọn với cơm."],
        "ingredients": [("Gạo trắng", 0.2, "kg"), ("Thịt heo nạc", 0.2, "kg"), ("Trứng gà", 2, "quả"), ("Nước mắm", 0.02, "lít"), ("Đường", 0.01, "kg")],
    },
]


def seed_products_and_recipes(db) -> None:
    if db.execute(select(func.count(FoodProduct.id))).scalar_one() > 0:
        print("· Thực phẩm đã có, bỏ qua seed thực phẩm/món ăn")
        return
    products: dict[str, FoodProduct] = {}
    for name, unit, category, cal, protein, fat, carbs, price, desc in FOOD_PRODUCTS:
        p = FoodProduct(
            name=name,
            unit=unit,
            category=category,
            calories=cal,
            protein=protein,
            fat=fat,
            carbs=carbs,
            description=desc,
        )
        db.add(p)
        db.flush()
        products[name] = p
        db.add(
            FoodPrice(
                product_id=p.id,
                price=Decimal(str(price)),
                source="Dữ liệu mẫu tham khảo (nhập tay)",
                is_estimated=True,
            )
        )
    for r in RECIPES:
        recipe = Recipe(
            name=r["name"],
            description=r["description"],
            meal_type=r["meal_type"],
            cook_minutes=r["cook_minutes"],
            servings=r["servings"],
            instructions=json.dumps(r["instructions"], ensure_ascii=False),
            calories=r["calories"],
            tags=json.dumps(r["tags"], ensure_ascii=False),
            image_url="",
        )
        db.add(recipe)
        db.flush()
        for ing_name, qty, unit in r["ingredients"]:
            p = products.get(ing_name)
            db.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    product_id=p.id if p else None,
                    name=ing_name,
                    quantity=Decimal(str(qty)),
                    unit=unit,
                )
            )
    db.commit()
    print(f"· Đã seed {len(FOOD_PRODUCTS)} thực phẩm và {len(RECIPES)} món ăn")


def seed_demo_user(db) -> User:
    user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalars().first()
    if user is None:
        user = User(
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            full_name="Người dùng Demo",
        )
        db.add(user)
        db.flush()
        db.add(
            UserSettings(
                user_id=user.id,
                monthly_income=Decimal("8000000"),
                savings_target=Decimal("1500000"),
                savings_rate=Decimal("20"),
                ai_persona="gentle",
                daily_food_budget=Decimal("70000"),
                weekly_food_budget=Decimal("450000"),
                people_count=1,
                dietary_goal="Ăn uống tiết kiệm, đủ chất",
                max_cook_minutes=30,
                preferred_foods=json.dumps(["trứng", "rau", "cá"], ensure_ascii=False),
                disliked_foods=json.dumps(["hải sản"], ensure_ascii=False),
            )
        )
        seed_default_categories(db, user.id)
        seed_default_wallets(db, user.id)
        db.commit()
        db.refresh(user)
        print("· Đã tạo tài khoản demo")
    else:
        print("· Tài khoản demo đã tồn tại")
        if db.execute(select(UserSettings).where(UserSettings.user_id == user.id)).scalars().first() is None:
            db.add(UserSettings(user_id=user.id))
            db.commit()
        ensure_default_wallet(db, user)
        # Bổ sung các ví mặc định còn thiếu (nâng cấp từ bản 1 ví lên multi-wallet)
        existing_names = {
            w.name for w in db.execute(select(Wallet).where(Wallet.user_id == user.id)).scalars().all()
        }
        for wname, wtype in [("Tiền mặt", "cash"), ("Tài khoản ngân hàng", "bank"), ("Ví điện tử", "ewallet"), ("Ví tiết kiệm", "savings")]:
            if wname not in existing_names:
                db.add(Wallet(user_id=user.id, name=wname, wallet_type=wtype, initial_balance=Decimal("0")))
        db.commit()
    return user


def seed_finance(db, user: User) -> None:
    has_txns = db.execute(select(func.count(Transaction.id)).where(Transaction.user_id == user.id)).scalar_one()
    cats = {
        c.name: c
        for c in db.execute(select(Category).where(Category.user_id == user.id)).scalars().all()
    }
    ensure_default_wallet(db, user)
    wallets = {
        w.name: w
        for w in db.execute(select(Wallet).where(Wallet.user_id == user.id)).scalars().all()
    }
    main_wallet = wallets.get("Tiền mặt") or next(iter(wallets.values()), None)
    if has_txns == 0:
        today = date.today()
        cur_start, _ = month_bounds(today)
        prev_start, prev_end = month_bounds((cur_start - timedelta(days=1)).replace(day=1))
        txns = [
            # Tháng trước
            ("Lương tháng trước", 8000000, "income", "Thu nhập", prev_start + timedelta(days=4)),
            ("Tiền nhà", 2000000, "expense", "Nhà ở", prev_start + timedelta(days=5)),
            ("Tiền điện nước", 350000, "expense", "Hóa đơn", prev_start + timedelta(days=6)),
            ("Đi chợ thực phẩm", 280000, "expense", "Ăn uống", prev_start + timedelta(days=8)),
            ("Cà phê", 45000, "expense", "Ăn uống", prev_start + timedelta(days=10)),
            ("Mua giáo trình", 180000, "expense", "Học tập", prev_start + timedelta(days=12)),
            ("Xem phim cuối tuần", 120000, "expense", "Giải trí", prev_start + timedelta(days=15)),
            ("Đi chợ thực phẩm", 260000, "expense", "Ăn uống", prev_start + timedelta(days=20)),
            ("Gửi xe bus", 100000, "expense", "Di chuyển", prev_start + timedelta(days=22)),
            ("Bán đồ cũ", 300000, "income", "Thu nhập", prev_start + timedelta(days=25)),
            # Tháng hiện tại (các ngày <= hôm nay)
            ("Lương tháng này", 8000000, "income", "Thu nhập", cur_start + timedelta(days=min(4, today.day - 1))),
            ("Tiền nhà", 2000000, "expense", "Nhà ở", cur_start + timedelta(days=min(5, today.day - 1))),
            ("Tiền điện nước", 320000, "expense", "Hóa đơn", cur_start + timedelta(days=min(6, today.day - 1))),
            ("Đi chợ thực phẩm", 240000, "expense", "Ăn uống", cur_start + timedelta(days=min(7, today.day - 1))),
            ("Trà sữa", 55000, "expense", "Ăn uống", cur_start + timedelta(days=min(8, today.day - 1))),
            ("Cơm trưa", 60000, "expense", "Ăn uống", cur_start + timedelta(days=min(9, today.day - 1))),
            ("Đi chợ thực phẩm", 310000, "expense", "Ăn uống", cur_start + timedelta(days=min(10, today.day - 1))),
            ("Mua quần áo", 450000, "expense", "Mua sắm", cur_start + timedelta(days=min(11, today.day - 1))),
            ("Học phí tiếng Anh", 600000, "expense", "Học tập", cur_start + timedelta(days=min(12, today.day - 1))),
            ("Cà phê", 40000, "expense", "Ăn uống", cur_start + timedelta(days=min(13, today.day - 1))),
            ("Vé xe buýt", 150000, "expense", "Di chuyển", cur_start + timedelta(days=min(14, today.day - 1))),
            ("Mua thuốc", 90000, "expense", "Sức khỏe", cur_start + timedelta(days=min(15, today.day - 1))),
            ("Đi chợ thực phẩm", 180000, "expense", "Ăn uống", cur_start + timedelta(days=min(16, today.day - 1))),
            ("Cơm tối ngoài", 120000, "expense", "Ăn uống", cur_start + timedelta(days=min(17, today.day - 1))),
        ]
        for name, amount, ttype, cat_name, d in txns:
            cat = cats.get(cat_name)
            if cat is None:
                continue
            # Chia giao dịch cho nhiều ví để minh họa multi-wallet
            wallet = main_wallet
            if ttype == "expense":
                if "Đi chợ" in name or "Cơm" in name or "Cà phê" in name or "Trà sữa" in name:
                    wallet = wallets.get("Ví điện tử") or main_wallet
                elif "nhà" in name.lower() or "điện" in name.lower() or "Học phí" in name:
                    wallet = wallets.get("Tài khoản ngân hàng") or main_wallet
            db.add(
                Transaction(
                    user_id=user.id,
                    wallet_id=wallet.id if wallet else None,
                    category_id=cat.id,
                    name=name,
                    amount=Decimal(str(amount)),
                    type=ttype,
                    transaction_date=min(d, today),
                    note="Dữ liệu demo",
                    source="manual",
                )
            )
        db.commit()
        print(f"· Đã tạo {len(txns)} giao dịch demo (tháng trước + tháng này)")
    else:
        print("· Giao dịch demo đã tồn tại, bỏ qua")

    # Ngân sách tháng hiện tại + tháng trước
    today = date.today()
    cur_start, _ = month_bounds(today)
    prev_start, _ = month_bounds((cur_start - timedelta(days=1)).replace(day=1))
    budget_plan = [
        (cur_start, "Ăn uống", 2000000),
        (cur_start, "Di chuyển", 300000),
        (cur_start, "Học tập", 700000),
        (cur_start, "Mua sắm", 500000),
        (cur_start, "Giải trí", 300000),
        (cur_start, "Nhà ở", 2200000),
        (cur_start, "Hóa đơn", 400000),
        (cur_start, "Sức khỏe", 300000),
        (prev_start, "Ăn uống", 2000000),
        (prev_start, "Nhà ở", 2200000),
        (prev_start, "Hóa đơn", 400000),
        (prev_start, "Học tập", 300000),
    ]
    added = 0
    for month_date, cat_name, amount in budget_plan:
        cat = cats.get(cat_name)
        if cat is None:
            continue
        exists = db.execute(
            select(Budget).where(
                Budget.user_id == user.id, Budget.month == month_date, Budget.category_id == cat.id
            )
        ).scalars().first()
        if exists is None:
            db.add(Budget(user_id=user.id, category_id=cat.id, month=month_date, amount=Decimal(str(amount))))
            added += 1
    # Ngân sách tổng (category_id = None)
    if (
        db.execute(
            select(Budget).where(
                Budget.user_id == user.id, Budget.month == cur_start, Budget.category_id.is_(None)
            )
        )
        .scalars()
        .first()
        is None
    ):
        db.add(Budget(user_id=user.id, category_id=None, month=cur_start, amount=Decimal("6000000")))
        added += 1
    db.commit()
    print(f"· Đã tạo {added} ngân sách demo")

    # Chuyển tiền demo giữa các ví (không tính thu/chi)
    if (
        wallets.get("Tài khoản ngân hàng")
        and wallets.get("Ví điện tử")
        and db.execute(select(func.count(Transfer.id)).where(Transfer.user_id == user.id)).scalar_one() == 0
    ):
        db.add(
            Transfer(
                user_id=user.id,
                source_wallet_id=wallets["Tài khoản ngân hàng"].id,
                destination_wallet_id=wallets["Ví điện tử"].id,
                amount=Decimal("500000"),
                transfer_date=today,
                note="Nạp tiền vào ví điện tử (demo)",
                status="completed",
            )
        )
        db.commit()
        print("· Đã tạo 1 giao dịch chuyển ví demo (500.000 đ)")

    # Mục tiêu tiết kiệm
    if db.execute(select(func.count(SavingsGoal.id)).where(SavingsGoal.user_id == user.id)).scalar_one() == 0:
        db.add_all(
            [
                SavingsGoal(
                    user_id=user.id,
                    name="Mua laptop",
                    target_amount=Decimal("15000000"),
                    current_amount=Decimal("3000000"),
                    deadline=today + timedelta(days=300),
                    note="Laptop phục vụ học tập",
                ),
                SavingsGoal(
                    user_id=user.id,
                    name="Quỹ dự phòng",
                    target_amount=Decimal("5000000"),
                    current_amount=Decimal("1200000"),
                    deadline=today + timedelta(days=180),
                    note="3 tháng chi tiêu thiết yếu",
                ),
            ]
        )
        db.commit()
        print("· Đã tạo 2 mục tiêu tiết kiệm demo")


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_products_and_recipes(db)
        user = seed_demo_user(db)
        seed_finance(db, user)
        from app.services.finance import generate_alerts

        created = generate_alerts(db, user)
        print(f"· Đã sinh {len(created)} cảnh báo demo")
        print("\n✅ Seed hoàn tất.")
        print(f"   Tài khoản demo: {DEMO_EMAIL} / {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
