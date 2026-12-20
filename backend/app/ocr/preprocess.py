"""Tiền xử lý ảnh hóa đơn bằng OpenCV.

Mục tiêu: chuẩn hóa hướng ảnh, tăng tương phản, khử nhiễu, làm phẳng nền và
phát hiện ảnh mờ / ảnh bị xoay để cảnh báo cho người dùng.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
from PIL import Image


@dataclass
class PreprocessResult:
    image: np.ndarray
    width: int
    height: int
    blur_score: float
    rotation_detected: float
    rotated: bool
    is_blurry: bool
    warnings: list[str] = field(default_factory=list)


def _order_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _four_point_transform(image: np.ndarray, pts: np.ndarray) -> np.ndarray:
    rect = _order_points(pts)
    (tl, tr, br, bl) = rect
    width = max(int(np.linalg.norm(br - bl)), int(np.linalg.norm(tr - tl)))
    height = max(int(np.linalg.norm(tr - br)), int(np.linalg.norm(tl - bl)))
    if width < 100 or height < 100:
        return image
    dst = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32"
    )
    M = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, M, (width, height))


def _detect_document(bgr: np.ndarray) -> np.ndarray:
    """Tìm 4 góc tờ hóa đơn và cắt phẳng (nếu tìm thấy hợp lệ)."""
    ratio = bgr.shape[0] / 500.0 if bgr.shape[0] > 500 else 1.0
    small = cv2.resize(bgr, (int(bgr.shape[1] / ratio), int(bgr.shape[0] / ratio))) if ratio > 1 else bgr
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)
    edged = cv2.dilate(edged, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:8]
    screen_cnt = None
    for c in contours:
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4 and cv2.contourArea(c) > 0.2 * small.shape[0] * small.shape[1]:
            screen_cnt = approx.reshape(4, 2) * ratio
            break
    if screen_cnt is None:
        return bgr
    try:
        warped = _four_point_transform(bgr, screen_cnt.astype("float32"))
        if warped.shape[0] > 100 and warped.shape[1] > 100:
            return warped
    except cv2.error:
        pass
    return bgr


def _estimate_skew(gray: np.ndarray) -> float:
    """Ước lượng góc nghiêng (độ) bằng Hough lines; trả về góc nhỏ cần xoay."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=100, minLineLength=gray.shape[1] * 0.3, maxLineGap=20)
    if lines is None:
        return 0.0
    lines = np.asarray(lines).reshape(-1, 4)
    angles = []
    for x1, y1, x2, y2 in lines[:30]:
        angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if -15 < angle < 15:
            angles.append(angle)
    if not angles:
        return 0.0
    return float(np.median(angles))


def _rotate_bound(image: np.ndarray, angle: float) -> np.ndarray:
    (h, w) = image.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    M[0, 2] += nw / 2 - center[0]
    M[1, 2] += nh / 2 - center[1]
    return cv2.warpAffine(image, M, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_receipt(image_bytes: bytes) -> PreprocessResult:
    """Đọc ảnh từ bytes, tiền xử lý và trả về ảnh đã chuẩn hóa + cảnh báo chất lượng."""
    warnings: list[str] = []
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Không đọc được ảnh. Hãy kiểm tra định dạng (JPG/PNG/WEBP).")

    # EXIF orientation (nếu có)
    try:
        pil = Image.open(io.BytesIO(image_bytes))
        orientation = pil.getexif().get(274) if pil.getexif() else None
        if orientation and orientation != 1:
            from PIL import ImageOps

            pil = ImageOps.exif_transpose(pil)
            bgr = cv2.cvtColor(np.array(pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    except Exception:  # noqa: BLE001 - EXIF lỗi không chặn xử lý
        pass

    h0, w0 = bgr.shape[:2]
    if max(h0, w0) > 2200:
        scale = 2200 / max(h0, w0)
        bgr = cv2.resize(bgr, (int(w0 * scale), int(h0 * scale)), interpolation=cv2.INTER_AREA)

    bgr = _detect_document(bgr)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # Đánh giá độ mờ bằng phương sai Laplacian
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    is_blurry = blur_score < 60.0
    if is_blurry:
        warnings.append(
            "Ảnh hơi mờ (độ nét thấp). Nên chụp lại rõ hơn; kết quả OCR có thể sai."
        )

    # Phát hiện và sửa nghiêng nhẹ
    skew = _estimate_skew(gray)
    rotated = False
    rotation_detected = 0.0
    if abs(skew) > 0.8:
        bgr = _rotate_bound(bgr, skew)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        rotated = True
        rotation_detected = round(float(skew), 2)
        warnings.append(f"Ảnh bị nghiêng ~{abs(skew):.1f}° — đã tự xoay lại.")

    # Tăng tương phản (CLAHE) + khử nhiễu nhẹ
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    denoised = cv2.fastNlMeansDenoising(enhanced, None, h=7, templateWindowSize=7, searchWindowSize=21)
    # Nếu nền tối (chụp thiếu sáng) → đảo màu
    if float(np.mean(denoised)) < 90:
        denoised = cv2.bitwise_not(denoised)
        warnings.append("Ảnh khá tối — đã đảo màu để dễ đọc hơn.")

    # Làm phẳng nền bằng chia cho ước lượng nền
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
    background = cv2.morphologyEx(denoised, cv2.MORPH_DILATE, kernel, iterations=2)
    normalized = cv2.divide(denoised, background, scale=255)
    # Làm sắc nét nhẹ
    blur = cv2.GaussianBlur(normalized, (0, 0), 1.0)
    sharpened = cv2.addWeighted(normalized, 1.5, blur, -0.5, 0)
    out_bgr = cv2.cvtColor(sharpened, cv2.COLOR_GRAY2BGR)

    return PreprocessResult(
        image=out_bgr,
        width=out_bgr.shape[1],
        height=out_bgr.shape[0],
        blur_score=round(blur_score, 2),
        rotation_detected=rotation_detected,
        rotated=rotated,
        is_blurry=is_blurry,
        warnings=warnings,
    )


def image_to_png_bytes(image: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Không mã hóa được ảnh đã xử lý")
    return buf.tobytes()


def image_stats(image: np.ndarray) -> dict[str, Any]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return {
        "width": int(image.shape[1]),
        "height": int(image.shape[0]),
        "mean_brightness": round(float(np.mean(gray)), 2),
        "contrast_std": round(float(np.std(gray)), 2),
    }
