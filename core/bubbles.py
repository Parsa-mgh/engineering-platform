"""Instrument bubble and rectangular contour detection."""
from __future__ import annotations

from typing import List, Tuple

import cv2
import numpy as np

from .config import DEFAULT, Config, scaled


def detect_bubbles(img: np.ndarray, cfg: Config = DEFAULT) -> List[Tuple[int, int, int]]:
    """Detect circular instrument bubbles in a binary image."""
    blur = cv2.GaussianBlur(img, (5, 5), cfg.hough_blur_sigma)
    circles = cv2.HoughCircles(
        blur, cv2.HOUGH_GRADIENT, dp=cfg.hough_dp,
        minDist=int(scaled(cfg, cfg.hough_min_dist)),
        param1=cfg.hough_param1,
        param2=int(scaled(cfg, cfg.hough_param2)),
        minRadius=int(scaled(cfg, cfg.bubble_r_min)),
        maxRadius=int(scaled(cfg, cfg.bubble_r_max)),
    )
    out = []
    if circles is not None:
        for x, y, radius in np.round(circles[0]).astype(int):
            out.append((int(x), int(y), int(radius)))
    return out


def detect_rects(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int, int]]:
    """Detect equipment and title-block rectangles."""
    scale = dpi / 300.0
    cnts, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rects = []
    for contour in cnts:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 40 * scale or h < 25 * scale:
            continue
        area = w * h
        if area > 0.6 * bw.shape[0] * bw.shape[1]:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4 and cv2.contourArea(contour) / area > 0.85:
            rects.append((x, y, x + w, y + h))
    return rects
