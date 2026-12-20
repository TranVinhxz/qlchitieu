"""OCR engine: ưu tiên PaddleOCR (qua rapidocr_onnxruntime) → Tesseract → thất bại rõ ràng.

- OCR_ENGINE=auto: thử PaddleOCR trước, nếu chưa cài thì thử Tesseract.
- Trả về danh sách dòng văn bản kèm độ tin cậy trung bình.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class OcrUnavailable(Exception):
    """Không có engine OCR nào khả dụng."""


@dataclass
class OcrResult:
    engine: str
    lines: list[str]
    confidence: float
    raw_text: str = ""
    warnings: list[str] = field(default_factory=list)


_paddle = None
_paddle_error: str | None = None
_paddle_tried = False


def _get_paddle():
    """Khởi tạo PaddleOCR (thực chất là RapidOCR/PaddleOCR ONNX) một lần."""
    global _paddle, _paddle_error, _paddle_tried
    if _paddle_tried:
        if _paddle is None:
            raise OcrUnavailable(_paddle_error or "PaddleOCR chưa sẵn sàng")
        return _paddle
    _paddle_tried = True
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        _paddle = RapidOCR()
        return _paddle
    except Exception as exc:  # noqa: BLE001
        # Thử PaddleOCR chính thức nếu có
        try:
            from paddleocr import PaddleOCR  # type: ignore

            _paddle = PaddleOCR(use_angle_cls=True, lang="vi", show_log=False)
            return _paddle
        except Exception as exc2:  # noqa: BLE001
            _paddle_error = (
                f"Chưa cài PaddleOCR/RapidOCR ({exc}); cũng không khởi tạo được PaddleOCR ({exc2})"
            )
            raise OcrUnavailable(_paddle_error) from exc2


def _paddle_ocr(image: np.ndarray) -> OcrResult:
    engine = _get_paddle()
    if engine.__class__.__name__ == "RapidOCR":
        result, _elapse = engine(image)
        lines: list[str] = []
        confs: list[float] = []
        for item in result or []:
            # item = [box, text, score]
            if len(item) >= 3:
                lines.append(str(item[1]))
                try:
                    confs.append(float(item[2]))
                except (TypeError, ValueError):
                    pass
        if not lines:
            raise OcrUnavailable("PaddleOCR không nhận dạng được chữ nào trong ảnh")
        return OcrResult(
            engine="paddleocr",
            lines=lines,
            confidence=round(sum(confs) / len(confs), 3) if confs else 0.0,
            raw_text="\n".join(lines),
        )
    # PaddleOCR chính thức
    result = engine.ocr(image, cls=True)
    lines = []
    confs = []
    for page in result or []:
        for line in page or []:
            try:
                text, score = line[1][0], line[1][1]
                lines.append(str(text))
                confs.append(float(score))
            except (IndexError, TypeError):
                continue
    if not lines:
        raise OcrUnavailable("PaddleOCR không nhận dạng được chữ nào trong ảnh")
    return OcrResult(
        engine="paddleocr",
        lines=lines,
        confidence=round(sum(confs) / len(confs), 3) if confs else 0.0,
        raw_text="\n".join(lines),
    )


def _tesseract_ocr(image: np.ndarray) -> OcrResult:
    import cv2

    exe = shutil.which("tesseract")
    if not exe:
        raise OcrUnavailable("Chưa cài Tesseract OCR trên máy")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "receipt.png"
        cv2.imwrite(str(path), image)
        proc = subprocess.run(
            [exe, str(path), "stdout", "-l", "vie+eng", "--psm", "6"],
            capture_output=True,
            timeout=60,
        )
    if proc.returncode != 0:
        raise OcrUnavailable("Tesseract chạy lỗi: " + proc.stderr.decode("utf-8", "ignore")[:200])
    text = proc.stdout.decode("utf-8", "ignore")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise OcrUnavailable("Tesseract không đọc được chữ nào trong ảnh")
    return OcrResult(engine="tesseract", lines=lines, confidence=0.0, raw_text="\n".join(lines))


def run_ocr(image: np.ndarray, engine: str | None = None) -> OcrResult:
    """Chạy OCR theo engine cấu hình, tự fallback nếu cần."""
    chosen = (engine or settings.OCR_ENGINE).lower()
    errors: list[str] = []
    order = [chosen] if chosen in {"paddle", "tesseract"} else ["paddle", "tesseract"]
    for eng in order:
        try:
            if eng == "paddle":
                return _paddle_ocr(image)
            return _tesseract_ocr(image)
        except OcrUnavailable as exc:
            errors.append(str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("OCR engine %s lỗi", eng)
            errors.append(f"{eng}: {exc}")
    raise OcrUnavailable("Không có engine OCR khả dụng. " + " | ".join(errors))


def ocr_available() -> dict[str, bool | str]:
    info: dict[str, bool | str] = {"paddle": False, "tesseract": bool(shutil.which("tesseract"))}
    try:
        _get_paddle()
        info["paddle"] = True
    except OcrUnavailable as exc:
        info["paddle_error"] = str(exc)[:200]
    return info
