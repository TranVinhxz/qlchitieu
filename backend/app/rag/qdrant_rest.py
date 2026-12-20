"""Client Qdrant REST tối giản (không cần SDK) + fallback tìm kiếm cục bộ.

Thiết kế:
- Nếu Qdrant chạy (QDRANT_URL) → tạo collection, upsert vector, search.
- Nếu Qdrant không chạy / không cấu hình → dùng LocalVectorStore (cosine trong bộ nhớ,
  nạp từ DB) để chatbot vẫn hoạt động, kèm cờ nguồn "local".
"""
from __future__ import annotations

import json
import math
import uuid
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class QdrantError(Exception):
    pass


class QdrantRest:
    def __init__(self, url: str | None = None, api_key: str | None = None) -> None:
        self.url = (url or settings.QDRANT_URL).rstrip("/")
        self.api_key = api_key or settings.QDRANT_API_KEY
        self.timeout = httpx.Timeout(10.0, connect=3.0)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["api-key"] = self.api_key
        return headers

    def _request(self, method: str, path: str, json_body: Any = None) -> Any:
        try:
            with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
                resp = client.request(method, f"{self.url}{path}", json=json_body)
        except httpx.HTTPError as exc:
            raise QdrantError(f"Không kết nối được Qdrant tại {self.url}") from exc
        if resp.status_code >= 400:
            raise QdrantError(f"Qdrant HTTP {resp.status_code}: {resp.text[:200]}")
        if not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    def healthy(self) -> bool:
        try:
            self._request("GET", "/")
            return True
        except QdrantError:
            return False

    def ensure_collection(self, name: str, vector_size: int) -> None:
        payload = self._request("GET", f"/collections/{name}")
        exists = bool(payload and payload.get("result"))
        if not exists:
            self._request(
                "PUT",
                f"/collections/{name}",
                {"vectors": {"size": vector_size, "distance": "Cosine"}},
            )

    def upsert(self, collection: str, points: list[dict[str, Any]]) -> None:
        if not points:
            return
        self._request("PUT", f"/collections/{collection}/points?wait=true", {"points": points})

    def search(self, collection: str, vector: list[float], limit: int = 5) -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            f"/collections/{collection}/points/search",
            {"vector": vector, "limit": limit, "with_payload": True},
        )
        return (data or {}).get("result", []) or []

    def delete_collection(self, name: str) -> None:
        try:
            self._request("DELETE", f"/collections/{name}")
        except QdrantError:
            pass

    def count(self, collection: str) -> int:
        data = self._request("POST", f"/collections/{collection}/points/count", {"exact": True})
        return int(((data or {}).get("result") or {}).get("count", 0))


class LocalVectorStore:
    """Fallback RAG cục bộ: cosine similarity trên vector embedding, lưu bền ra file JSON."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self._path: str | None = None

    def attach_path(self, path: str) -> None:
        self._path = path
        self._load()

    def _load(self) -> None:
        if not self._path:
            return
        import os

        if not os.path.exists(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self.items = data
        except (OSError, ValueError):
            self.items = {}

    def _save(self) -> None:
        if not self._path:
            return
        try:
            with open(self._path, "w", encoding="utf-8") as fh:
                json.dump(self.items, fh, ensure_ascii=False)
        except OSError:
            pass

    def clear(self) -> None:
        self.items.clear()
        self._save()

    def upsert(self, doc_id: str, vector: list[float], payload: dict[str, Any]) -> None:
        self.items[doc_id] = {"vector": vector, "payload": payload}

    def save(self) -> None:
        self._save()

    def search(self, vector: list[float], limit: int = 5) -> list[dict[str, Any]]:
        scored = []
        for doc_id, item in self.items.items():
            sim = _cosine(vector, item["vector"])
            scored.append({"id": doc_id, "score": sim, "payload": item["payload"]})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:limit]

    def __len__(self) -> int:
        return len(self.items)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


qdrant = QdrantRest()
local_store = LocalVectorStore()
