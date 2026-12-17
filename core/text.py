"""Detection and OCR extraction of non-bubble P&ID annotations."""
from __future__ import annotations

import re

import cv2
import numpy as np

from .config import DEFAULT, Config, scaled


_LINE_NUMBER_RE = re.compile(r"^\d+-[A-Z]+-\d+(?:-[A-Z0-9]+)*$", re.IGNORECASE)
_PIPE_SIZE_RE = re.compile(
    r"^(?:\d+(?:/\d+)?\s*(?:\"|IN(?:CH(?:ES)?)?)|DN\s*\d+)$",
    re.IGNORECASE,
)
_PIPING_CLASS_RE = re.compile(r"^(?:[A-Z]\d+[A-Z0-9]*|\d{2,4}#|CL\s*\d+)$", re.IGNORECASE)


def classify_free_text(value: str) -> str:
    """Classify a recognized annotation without changing its displayed text."""
    text = " ".join(value.strip().upper().split())
    if _LINE_NUMBER_RE.fullmatch(text):
        return "line_number"
    if _PIPE_SIZE_RE.fullmatch(text):
        return "pipe_size"
    if _PIPING_CLASS_RE.fullmatch(text):
        return "piping_class"
    return "note"


def _gray_image(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def detect_text_regions(img: np.ndarray, cfg: Config = DEFAULT) -> list[dict]:
    """Find text-like horizontal regions and merge adjacent glyph components."""
    gray = _gray_image(img)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    min_h = scaled(cfg, cfg.text_height_min_px)
    max_h = scaled(cfg, cfg.text_height_max_px)
    min_area = scaled(cfg, cfg.text_area_min_px)
    components = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = float(cv2.contourArea(contour))
        if min_h <= h <= max_h and area >= min_area:
            components.append({"x1": x, "y1": y, "x2": x + w, "y2": y + h, "area": area})

    components.sort(key=lambda item: (item["x1"], item["y1"]))
    groups: list[dict] = []
    for component in components:
        placed = False
        for group in reversed(groups):
            gh = group["y2"] - group["y1"]
            ch = component["y2"] - component["y1"]
            baseline_delta = abs(group["y2"] - component["y2"])
            gap = component["x1"] - group["x2"]
            if (
                baseline_delta <= max(gh, ch) * cfg.text_baseline_tolerance_factor
                and gap < max(gh, ch) * cfg.text_merge_gap_factor
                and component["x1"] >= group["x1"]
            ):
                group["x1"] = min(group["x1"], component["x1"])
                group["y1"] = min(group["y1"], component["y1"])
                group["x2"] = max(group["x2"], component["x2"])
                group["y2"] = max(group["y2"], component["y2"])
                group["area"] += component["area"]
                placed = True
                break
        if not placed:
            groups.append(dict(component))

    regions = []
    for group in groups:
        x1, y1, x2, y2 = group["x1"], group["y1"], group["x2"], group["y2"]
        width, raw_height = x2 - x1, y2 - y1
        if raw_height <= 0:
            continue
        raw_aspect = width / raw_height
        if raw_aspect > cfg.text_aspect_max:
            vertical_pad = int(raw_height * cfg.text_ocr_padding_factor)
            y1 = max(0, y1 - vertical_pad)
            y2 = min(gray.shape[0], y2 + vertical_pad)
        elif raw_aspect < cfg.text_aspect_min:
            horizontal_pad = int(raw_height * cfg.text_region_horizontal_padding_factor)
            x1 = max(0, x1 - horizontal_pad)
            x2 = min(gray.shape[1], x2 + horizontal_pad)
        width = x2 - x1
        height = y2 - y1
        if height < min_h or height > max_h:
            continue
        aspect = width / height
        occupancy = group["area"] / max(1, width * height)
        if cfg.text_aspect_min <= aspect <= cfg.text_aspect_max and occupancy <= cfg.text_area_max_ratio:
            regions.append({"bbox": [int(x1), int(y1), int(x2), int(y2)], "kind": "text"})
    return sorted(regions, key=lambda item: (item["bbox"][1], item["bbox"][0]))


def _bubble_bbox(box) -> tuple[float, float, float, float]:
    if isinstance(box, dict):
        if "bbox" in box:
            return tuple(map(float, box["bbox"]))
        if all(key in box for key in ("x1", "y1", "x2", "y2")):
            return tuple(float(box[key]) for key in ("x1", "y1", "x2", "y2"))
    if len(box) == 3:
        x, y, radius = map(float, box)
        return x - radius, y - radius, x + radius, y + radius
    return tuple(map(float, box[:4]))


def extract_free_text(
    img: np.ndarray,
    ocr_engine,
    bubble_boxes,
    cfg: Config = DEFAULT,
) -> list[dict]:
    """OCR text regions that are not located inside an instrument bubble."""
    gray = _gray_image(img)
    height, width = gray.shape[:2]
    exclusions = [_bubble_bbox(box) for box in (bubble_boxes or [])]
    output = []
    for region in detect_text_regions(gray, cfg):
        x1, y1, x2, y2 = region["bbox"]
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        if any(bx1 <= cx <= bx2 and by1 <= cy <= by2
               for bx1, by1, bx2, by2 in exclusions):
            continue
        pad_x = int((x2 - x1) * cfg.text_ocr_padding_factor)
        pad_y = int((y2 - y1) * cfg.text_ocr_padding_factor)
        crop = gray[max(0, y1 - pad_y):min(height, y2 + pad_y),
                    max(0, x1 - pad_x):min(width, x2 + pad_x)]
        try:
            text, _confidence = ocr_engine.read(
                crop, psm=cfg.text_ocr_psm,
                whitelist=cfg.text_ocr_whitelist, preserve_spaces=True,
            )
        except TypeError:
            text, _confidence = ocr_engine.read(crop)
        text = " ".join(str(text).strip().split())
        if not text:
            continue
        output.append({
            "text": text,
            "kind": classify_free_text(text),
            "bbox": [x1, y1, x2, y2],
        })
    return output
