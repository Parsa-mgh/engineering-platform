"""Image deskewing and preprocessing."""
from __future__ import annotations
from typing import Tuple
import cv2
import numpy as np

def deskew(gray: np.ndarray) -> Tuple[np.ndarray, float]:
    """Correct small image rotations and return the applied angle."""
    inv = cv2.bitwise_not(gray)
    _, th = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(th > 0))
    if coords.size == 0:
        return gray, 0.0
    angle = cv2.minAreaRect(coords)[-1]
    angle = -(90 + angle) if angle < -45 else -angle
    if abs(angle) < 0.15 or abs(angle) > 15:  # چرخش‌های عجیب را رد کن
        return gray, 0.0
    h, w = gray.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_REPLICATE)
    return rot, angle


def preprocess(
    img: np.ndarray, dpi: int, deskew_enabled: bool = True
) -> Tuple[np.ndarray, np.ndarray, float]:
    """Return grayscale, binary mask, and applied angle.

    Set deskew_enabled=False when coordinates must remain aligned with the
    original PDF text layer.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if deskew_enabled:
        gray, angle = deskew(gray)
    else:
        angle = 0.0
    # حذف نویز نمک‌وفلفل
    gray = cv2.medianBlur(gray, 3)
    # باینری‌سازی تطبیقی برای اسکن‌های ناهموار
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                               cv2.THRESH_BINARY_INV, 35, 15)
    # حذف لکه‌های کوچک
    k = max(1, int(dpi / 300))
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    return gray, bw, angle
