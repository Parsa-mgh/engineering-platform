"""Instrument bubble and rectangular contour detection."""
from __future__ import annotations
from typing import List, Tuple
import cv2
import numpy as np
from .lines import BASE_DPI

def detect_bubbles(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int]]:
    """Detect circular instrument bubbles in a binary image."""
    scale = dpi / BASE_DPI
    blur = cv2.GaussianBlur(bw, (5, 5), 1.2)
    circles = cv2.HoughCircles(
        blur, cv2.HOUGH_GRADIENT, dp=1.2,
        minDist=int(28 * scale),
        param1=120, param2=int(26 * scale),
        minRadius=int(11 * scale), maxRadius=int(45 * scale),
    )
    out = []
    if circles is not None:
        for x, y, r in np.round(circles[0]).astype(int):
            out.append((int(x), int(y), int(r)))
    return out


def detect_rects(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int, int]]:
    """کادرهای تجهیزات و جدول‌ها (title block)."""
    scale = dpi / BASE_DPI
    cnts, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rects = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 * scale or h < 25 * scale:
            continue
        area = w * h
        if area > 0.6 * bw.shape[0] * bw.shape[1]:
            continue  # کادر کل برگه
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4 and cv2.contourArea(c) / area > 0.85:
            rects.append((x, y, x + w, y + h))
    return rects
