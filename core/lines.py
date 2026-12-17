"""Line detection and collinear segment merging."""
from __future__ import annotations
import math
from typing import List, Tuple
import cv2
import numpy as np

BASE_DPI = 300.0

def detect_lines(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int, int]]:
    """Detect sufficiently long line segments and merge collinear ones."""
    scale = dpi / BASE_DPI
    min_len = int(35 * scale)
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    lines = lsd.detect(bw)[0]
    result = []
    if lines is None:
        return result
    for l in lines:
        x1, y1, x2, y2 = map(int, l[0])
        length = math.hypot(x2 - x1, y2 - y1)
        if length >= min_len:
            result.append((x1, y1, x2, y2))
    return merge_collinear(result, tol=4 * scale)


def merge_collinear(lines: List[Tuple[int, int, int, int]], tol: float = 4.0) -> List[Tuple[int, int, int, int]]:
    """Merge nearby, similarly oriented line segments."""
    """ادغام خطوط هم‌راستا برای جلوگیری از انفجار موجودیت‌های DXF."""
    merged = []
    used = [False] * len(lines)
    for i, a in enumerate(lines):
        if used[i]:
            continue
        x1, y1, x2, y2 = a
        used[i] = True
        changed = True
        while changed:
            changed = False
            for j, b in enumerate(lines):
                if used[j]:
                    continue
                if _collinear((x1, y1, x2, y2), b, tol):
                    pts = [(x1, y1), (x2, y2), (b[0], b[1]), (b[2], b[3])]
                    pts.sort()
                    x1, y1 = pts[0]
                    x2, y2 = pts[-1]
                    used[j] = True
                    changed = True
        merged.append((x1, y1, x2, y2))
    return merged


def _collinear(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int], tol: float) -> bool:
    """Return whether two segments are aligned and close enough to merge."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ang_a = math.atan2(ay2 - ay1, ax2 - ax1) % math.pi
    ang_b = math.atan2(by2 - by1, bx2 - bx1) % math.pi
    if abs(ang_a - ang_b) > 0.03:
        return False
    # فاصله عمودی نقطه b از خط a
    denom = math.hypot(ax2 - ax1, ay2 - ay1) or 1
    d1 = abs((ay2 - ay1) * bx1 - (ax2 - ax1) * by1 + ax2 * ay1 - ay2 * ax1) / denom
    d2 = abs((ay2 - ay1) * bx2 - (ax2 - ax1) * by2 + ax2 * ay1 - ay2 * ax1) / denom
    if max(d1, d2) > tol:
        return False
    # هم‌پوشانی یا نزدیکی طولی
    return _gap_along(a, b) < tol * 12


def _gap_along(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    """Measure the longitudinal gap between two segments."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ux, uy = ax2 - ax1, ay2 - ay1
    L = math.hypot(ux, uy) or 1
    ux, uy = ux / L, uy / L
    t1 = (bx1 - ax1) * ux + (by1 - ay1) * uy
    t2 = (bx2 - ax1) * ux + (by2 - ay1) * uy
    lo, hi = min(t1, t2), max(t1, t2)
    return max(0, lo - L, -hi)



def classify_lines(bw: np.ndarray, lines, dpi: int) -> list[dict]:
    """Classify detected line segments as solid or dashed from local ink coverage."""
    height, width = bw.shape[:2]
    min_length = 25 * dpi / BASE_DPI
    classified = []

    for line in lines:
        x1, y1, x2, y2 = line
        length = math.hypot(x2 - x1, y2 - y1)
        kind = "solid"

        if length >= min_length:
            xs = np.linspace(x1, x2, 200)
            ys = np.linspace(y1, y2, 200)
            on = np.zeros(200, dtype=bool)

            for i, (x, y) in enumerate(zip(xs, ys)):
                cx, cy = int(round(x)), int(round(y))
                x0, x_end = max(0, cx - 1), min(width, cx + 2)
                y0, y_end = max(0, cy - 1), min(height, cy + 2)
                on[i] = bool(np.any(bw[y0:y_end, x0:x_end] == 255))

            duty = float(on.mean())
            runs = int(np.count_nonzero((~on[:-1]) & on[1:]))
            if 0.15 <= duty <= 0.75 and runs >= 3:
                kind = "dashed"

        classified.append({
            "x1": int(x1), "y1": int(y1),
            "x2": int(x2), "y2": int(y2),
            "kind": kind,
        })

    return classified
