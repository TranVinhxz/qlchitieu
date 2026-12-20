"""RAG service: index tài liệu món ăn / thực phẩm / kiến thức dinh dưỡng vào Qdrant.

- Embedding: Ollama bge-m3 (đa ngôn ngữ, phù hợp tiếng Việt).
- Vector store: Qdrant REST; nếu không có → fallback LocalVectorStore trong bộ nhớ.
- Tài liệu được dựng từ PostgreSQL (recipes, food_products, food_prices).
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.ollama_client import OllamaUnavailable, ollama
from app.core.config import settings
from app.core.logging import get_logger
from app.models.food import FoodProduct, Recipe
from app.rag.qdrant_rest import local_store, qdrant
from app.services.food import latest_price, recipe_cost

logger = get_logger(__name__)

NUTRITION_KNOWLEDGE = [
    {
        "id": "knowledge-protein",
        "text": (
            "Kiến thức dinh dưỡng: Protein (đạm) giúp no lâu và duy trì cơ bắp. Nguồn đạm tiết kiệm "
            "cho sinh viên gồm trứng, đậu phụ, đậu đỗ, ức gà, cá rẻ, sữa chua. Nên phân bổ đạm trong "
            "cả 3 bữa để hạn chế ăn vặt."
        ),
    },
    {
        "id": "knowledge-budget",
        "text": (
            "Kiến thức quản lý chi tiêu: Quy tắc 50/30/20 — 50% thu nhập cho nhu cầu thiết yếu, "
            "30% cho mong muốn, 20% cho tiết kiệm. Khi thu nhập thấp, ưu tiên cắt giảm chi tiêu "
            "linh hoạt (ăn ngoài, trà sữa, giải trí) trước khi cắt khoản cố định."
        ),
    },
    {
        "id": "knowledge-mealprep",
        "text": (
            "Kiến thức bữa ăn tiết kiệm: Nấu theo mẻ và trữ đông giúp giảm chi phí; lên thực đơn "
            "tuần trước khi đi chợ tránh mua thừa; ưu tiên rau củ theo mùa, trứng và các loại đậu "
            "là nguồn dinh dưỡng giá thấp; mua thực phẩm gần cuối ngày để có giá tốt hơn nếu cửa "
            "hàng giảm giá."
        ),
    },
    {
        "id": "knowledge-savings",
        "text": (
            "Kiến thức tiết kiệm: Trả cho bản thân trước (pay yourself first) — trích một khoản cố "
            "định ngay khi nhận tiền; đặt mục tiêu có thời hạn và tính số tiền cần tiết kiệm mỗi "
            "tháng = (mục tiêu - hiện có) / số tháng còn lại; theo dõi tiến độ hằng tháng."
        ),
    },
]


def _doc_id(kind: str, ident: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"smartspend:{kind}:{ident}"))


def recipe_document(recipe: Recipe) -> str:
    try:
        instructions = json.loads(recipe.instructions or "[]")
    except ValueError:
        instructions = []
    lines = [
        f"Món ăn: {recipe.name}",
        f"Loại bữa: {recipe.meal_type}",
        f"Thời gian nấu: {recipe.cook_minutes} phút; khẩu phần: {recipe.servings} người",
        f"Mô tả: {recipe.description}",
        "Nguyên liệu: "
        + ", ".join(f"{i.name} {float(i.quantity):g} {i.unit}".strip() for i in recipe.ingredients),
        "Cách làm: " + " | ".join(str(s) for s in instructions),
    ]
    if recipe.calories:
        lines.append(f"Dinh dưỡng ước tính mỗi khẩu phần: {float(recipe.calories):g} kcal")
    return "\n".join(lines)


def build_documents(db: Session) -> list[dict[str, Any]]:
    """Dựng danh sách tài liệu (id, text, payload) từ database."""
    docs: list[dict[str, Any]] = []
    recipes = (
        db.execute(select(Recipe).options(selectinload(Recipe.ingredients)).where(Recipe.is_active.is_(True)))
        .scalars()
        .unique()
        .all()
    )
    for r in recipes:
        cost = recipe_cost(db, r)
        docs.append(
            {
                "id": _doc_id("recipe", r.id),
                "text": recipe_document(r),
                "payload": {
                    "kind": "recipe",
                    "recipe_id": r.id,
                    "name": r.name,
                    "meal_type": r.meal_type,
                    "estimated_cost": cost["estimated_cost"],
                    "cost_is_estimated": cost["cost_is_estimated"],
                    "cook_minutes": r.cook_minutes,
                },
            }
        )
    products = db.execute(select(FoodProduct)).scalars().all()
    for p in products:
        price = latest_price(db, p.id)
        price_text = (
            f"Giá tham khảo trong hệ thống: {float(price.price):,.0f} đ/{p.unit} "
            f"(nguồn: {price.source}, {'ước tính' if price.is_estimated else 'giá nhập'}, "
            f"cập nhật {price.updated_at:%d/%m/%Y})."
            if price
            else "Chưa có giá trong hệ thống — nếu cần giá thì coi là giá ước tính và để người dùng chỉnh sửa."
        )
        docs.append(
            {
                "id": _doc_id("product", p.id),
                "text": (
                    f"Thực phẩm: {p.name} ({p.category}, đơn vị {p.unit}). {p.description}. {price_text}"
                    + (
                        f" Dinh dưỡng/100g: {float(p.calories):g} kcal, đạm {p.protein}, béo {p.fat}, carb {p.carbs}."
                        if p.calories is not None
                        else ""
                    )
                ),
                "payload": {"kind": "product", "product_id": p.id, "name": p.name, "unit": p.unit},
            }
        )
    for k in NUTRITION_KNOWLEDGE:
        docs.append(
            {
                "id": _doc_id("knowledge", k["id"]),
                "text": k["text"],
                "payload": {"kind": "knowledge", "name": k["id"]},
            }
        )
    return docs


def rag_status() -> dict[str, Any]:
    qdrant_ok = False
    try:
        qdrant_ok = qdrant.healthy()
    except Exception:  # noqa: BLE001
        qdrant_ok = False
    return {
        "qdrant_available": qdrant_ok,
        "qdrant_url": settings.QDRANT_URL,
        "collection": settings.QDRANT_COLLECTION,
        "local_vectors": len(local_store),
        "embed_model": settings.OLLAMA_EMBED_MODEL,
        "rag_enabled": settings.RAG_ENABLED,
    }


async def reindex(db: Session) -> dict[str, Any]:
    """Embedding toàn bộ tài liệu và lưu vào Qdrant (hoặc fallback local)."""
    docs = build_documents(db)
    if not docs:
        return {"indexed": 0, "backend": "none", "message": "Không có tài liệu để index"}
    if not settings.RAG_ENABLED:
        return {"indexed": 0, "backend": "disabled", "message": "RAG đang tắt"}
    try:
        vectors: list[list[float]] = []
        for i in range(0, len(docs), 16):
            batch = docs[i : i + 16]
            vectors.extend(await ollama.embed([d["text"] for d in batch]))
    except OllamaUnavailable as exc:
        return {"indexed": 0, "backend": "none", "message": f"Không tạo được embedding: {exc}"}

    import anyio

    def _store() -> str:
        try:
            if qdrant.healthy():
                vector_size = len(vectors[0])
                qdrant.ensure_collection(settings.QDRANT_COLLECTION, vector_size)
                points = [
                    {"id": doc["id"], "vector": vec, "payload": {**doc["payload"], "text": doc["text"]}}
                    for doc, vec in zip(docs, vectors)
                ]
                qdrant.upsert(settings.QDRANT_COLLECTION, points)
                return "qdrant"
        except Exception as exc:  # noqa: BLE001 - fallback cục bộ
            logger.warning("Qdrant không khả dụng (%s) → dùng vector store cục bộ", exc)
        local_store.clear()
        for doc, vec in zip(docs, vectors):
            local_store.upsert(doc["id"], vec, {**doc["payload"], "text": doc["text"]})
        local_store.save()
        return "local"

    backend = await anyio.to_thread.run_sync(_store)
    return {"indexed": len(docs), "backend": backend}


async def retrieve(query: str, limit: int = 4) -> tuple[list[dict[str, Any]], str]:
    """Tìm tài liệu liên quan nhất. Trả về (docs, backend_used)."""
    if not settings.RAG_ENABLED or not query.strip():
        return [], "disabled"
    try:
        vector = (await ollama.embed([query]))[0]
    except OllamaUnavailable as exc:
        logger.info("Không có embedding (%s) → bỏ qua RAG", exc)
        return [], "unavailable"

    import anyio

    def _search() -> tuple[list[dict[str, Any]], str]:
        try:
            if qdrant.healthy():
                return qdrant.search(settings.QDRANT_COLLECTION, vector, limit), "qdrant"
        except Exception as exc:  # noqa: BLE001
            logger.info("Qdrant search lỗi: %s", exc)
        return local_store.search(vector, limit), "local"

    results, backend = await anyio.to_thread.run_sync(_search)
    docs = []
    for r in results:
        payload = r.get("payload") or {}
        if payload.get("text"):
            docs.append({**payload, "score": r.get("score", 0)})
    return docs, backend


def knowledge_text(docs: list[dict[str, Any]]) -> str:
    if not docs:
        return ""
    return "\n".join(
        f"[{i}] ({d.get('kind', 'doc')}) {d.get('text', '')}" for i, d in enumerate(docs, 1)
    )
