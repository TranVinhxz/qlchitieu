"""Client gọi Ollama local (Qwen3:4B) qua HTTP API.

Không dùng SDK nặng để dễ chạy; mọi lỗi kết nối được chuyển thành OllamaUnavailable
để tầng nghiệp vụ có phương án fallback rõ ràng.
"""
from __future__ import annotations

import json
import re
from typing import Any, AsyncIterator

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class OllamaUnavailable(Exception):
    """Ollama không chạy / không phản hồi / model chưa được kéo."""


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL

    async def health(self) -> dict[str, Any]:
        """Trả về trạng thái Ollama và model có sẵn hay không."""
        result: dict[str, Any] = {
            "available": False,
            "base_url": self.base_url,
            "model": self.model,
            "model_available": False,
            "embed_model": settings.OLLAMA_EMBED_MODEL,
            "embed_model_available": False,
        }
        try:
            async with httpx.AsyncClient(timeout=settings.OLLAMA_HEALTH_TIMEOUT) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                result["available"] = True
                result["models"] = models
                result["model_available"] = _has_model(models, self.model)
                result["embed_model_available"] = _has_model(models, settings.OLLAMA_EMBED_MODEL)
        except Exception as exc:  # noqa: BLE001 - health luôn trả về trạng thái
            result["error"] = str(exc)[:200]
        return result

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
        num_predict: int = 600,
        format_json: bool = False,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            # Qwen3 mặc định bật "thinking" rất tốn thời gian; tắt để phản hồi nhanh,
            # phù hợp khi chạy local trên máy cấu hình thấp.
            "think": False,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
                "num_ctx": 6144,
            },
        }
        if format_json:
            payload["format"] = "json"
        try:
            async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise OllamaUnavailable("Ollama phản hồi quá lâu (timeout)") from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Không kết nối được Ollama tại {self.base_url}") from exc
        if resp.status_code == 404:
            raise OllamaUnavailable(
                f"Model '{self.model}' chưa có trong Ollama. Hãy chạy: ollama pull {self.model}"
            )
        if resp.status_code >= 400:
            raise OllamaUnavailable(f"Ollama trả lỗi HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise OllamaUnavailable("Ollama trả về dữ liệu không hợp lệ") from exc
        content = (data.get("message") or {}).get("content") or data.get("response") or ""
        return _strip_thinking(content).strip()

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "options": {"temperature": 0.4, "num_predict": 600, "num_ctx": 6144},
        }
        try:
            async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
                async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                    if resp.status_code >= 400:
                        raise OllamaUnavailable(f"Ollama trả lỗi HTTP {resp.status_code}")
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except ValueError:
                            continue
                        token = (chunk.get("message") or {}).get("content", "")
                        if token:
                            yield token
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Không kết nối được Ollama tại {self.base_url}") from exc

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        embed_model = model or settings.OLLAMA_EMBED_MODEL
        try:
            # Embedding dùng timeout ngắn hơn để RAG không làm chậm chat khi model embedding chưa tải
            async with httpx.AsyncClient(timeout=settings.OLLAMA_EMBED_TIMEOUT) as client:
                resp = await client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": embed_model, "input": texts},
                )
        except httpx.TimeoutException as exc:
            raise OllamaUnavailable(
                f"Embedding model '{embed_model}' phản hồi quá lâu (có thể chưa được tải lần đầu)"
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Không gọi được embedding model {embed_model}") from exc
        if resp.status_code >= 400:
            raise OllamaUnavailable(
                f"Không tạo được embedding với model '{embed_model}'. Chạy: ollama pull {embed_model}"
            )
        try:
            embeddings = resp.json().get("embeddings") or []
        except ValueError as exc:
            raise OllamaUnavailable("Embedding trả về dữ liệu không hợp lệ") from exc
        if len(embeddings) != len(texts):
            raise OllamaUnavailable("Số lượng embedding không khớp")
        return embeddings


_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _has_model(models: list[str], wanted: str) -> bool:
    """Ollama liệt kê model có thể không kèm tag :latest; so khớp linh hoạt."""
    if wanted in models:
        return True
    if ":" not in wanted:
        return f"{wanted}:latest" in models
    base, tag = wanted.rsplit(":", 1)
    if tag == "latest":
        return base in models
    return False


def _strip_thinking(text: str) -> str:
    """Qwen3 có thể trả về khối <think>...</think>; bỏ đi trước khi hiển thị."""
    return _THINK_RE.sub("", text).strip()


def extract_json(text: str) -> Any:
    """Bóc JSON từ phản hồi LLM (chấp nhận code fence hoặc văn bản bao quanh)."""
    cleaned = _strip_thinking(text).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except ValueError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except ValueError:
            pass
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except ValueError:
            pass
    raise ValueError("Không tìm thấy JSON hợp lệ trong phản hồi AI")


ollama = OllamaClient()
