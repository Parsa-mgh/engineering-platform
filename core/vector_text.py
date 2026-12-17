"""Extract text from a PDF's native text layer without OCR."""
from __future__ import annotations

import math
import re

import fitz

from .ocr import parse_tag
from .text import classify_free_text


_LETTERS_ONLY = re.compile(r"^[A-Z]{2,5}$", re.IGNORECASE)
_LOOP_ONLY = re.compile(r"^\d{2,5}[A-Z]?$", re.IGNORECASE)
_TEMPERATURE_UNIT = re.compile(r"^(?:o|°)\s*[FC]$|^deg(?:ree)?s?\s*[FC]$", re.IGNORECASE)


def _bbox_gap(first: list[float], second: list[float]) -> float:
    """Euclidean gap between two axis-aligned span boxes."""
    ax0, ay0, ax1, ay1 = first
    bx0, by0, bx1, by1 = second
    dx = max(0.0, ax0 - bx1, bx0 - ax1)
    dy = max(0.0, ay0 - by1, by0 - ay1)
    return math.hypot(dx, dy)


def _inside_bubble(cx: float, cy: float, font_size: float, bubble_boxes) -> bool:
    if bubble_boxes is None:
        return True
    for x, y, radius in bubble_boxes:
        # Instrument glyphs are much smaller than the surrounding bubble.
        if radius < max(1.0, font_size) * 2.0:
            continue
        if math.hypot(cx - x, cy - y) <= radius:
            return True
    return False


def _boxes_adjacent_on_line(first: list[float], second: list[float]) -> bool:
    ax0, ay0, ax1, ay1 = first
    bx0, by0, bx1, by1 = second
    first_height = max(1.0, ay1 - ay0)
    second_height = max(1.0, by1 - by0)
    overlap = max(0.0, min(ay1, by1) - max(ay0, by0))
    vertical_match = overlap / min(first_height, second_height) >= 0.35
    gap = bx0 - ax1
    return vertical_match and -0.2 * first_height <= gap <= 2.0 * max(first_height, second_height)


def _temperature_unit_adjacent(bbox: list[float], spans: list[dict]) -> bool:
    """Reject number-like tags followed by °C/°F, including split PDF spans."""
    for index, span in enumerate(spans):
        unit_text = span["text"].strip()
        if _TEMPERATURE_UNIT.fullmatch(unit_text):
            if _boxes_adjacent_on_line(bbox, span["bbox"]):
                return True
        # Some PDFs split "oF" into separate native spans ("o" and "F").
        if unit_text.lower() not in {"o", "°"}:
            continue
        if not _boxes_adjacent_on_line(bbox, span["bbox"]):
            continue
        for following in spans[index + 1:]:
            next_text = following["text"].strip()
            if re.match(r"^[FC](?:\\b|$)", next_text, re.IGNORECASE):
                if _boxes_adjacent_on_line(span["bbox"], following["bbox"]):
                    return True
            # The next span is on another line or too far to form the unit.
            if following["bbox"][0] - span["bbox"][2] > max(
                span["bbox"][3] - span["bbox"][1], 1.0
            ) * 2.0:
                break
    return False


def _joined_tag_spans(spans: list[dict], bubble_boxes=None) -> tuple[list[dict], set[int]]:
    """Join nearby alphabetic and loop-number spans split by PDF text layout."""
    candidates = []
    for left_index, left in enumerate(spans):
        if not _LETTERS_ONLY.fullmatch(left["text"]):
            continue
        for right_index, right in enumerate(spans):
            if left_index == right_index or not _LOOP_ONLY.fullmatch(right["text"]):
                continue
            gap = _bbox_gap(left["bbox"], right["bbox"])
            max_size = max(left["size"], right["size"], 1.0)
            if gap <= max_size * 2.5:
                x0 = min(left["bbox"][0], right["bbox"][0])
                y0 = min(left["bbox"][1], right["bbox"][1])
                x1 = max(left["bbox"][2], right["bbox"][2])
                y1 = max(left["bbox"][3], right["bbox"][3])
                if _inside_bubble((x0 + x1) / 2, (y0 + y1) / 2, max_size, bubble_boxes):
                    candidates.append((gap, left_index, right_index))

    joined = []
    used: set[int] = set()
    for _gap, left_index, right_index in sorted(candidates):
        if left_index in used or right_index in used:
            continue
        left, right = spans[left_index], spans[right_index]
        parsed = parse_tag(f"{left['text']}-{right['text']}")
        if not parsed:
            continue
        x0 = min(left["bbox"][0], right["bbox"][0])
        y0 = min(left["bbox"][1], right["bbox"][1])
        x1 = max(left["bbox"][2], right["bbox"][2])
        y1 = max(left["bbox"][3], right["bbox"][3])
        joined.append({
            **parsed,
            "bbox": [x0, y0, x1, y1],
            "size": max(left["size"], right["size"]),
            "cx": (x0 + x1) / 2,
            "cy": (y0 + y1) / 2,
            "radius": max(1.0, min(x1 - x0, y1 - y0) / 2),
        })
        used.update((left_index, right_index))
    return joined, used


def extract_vector_text(
    pdf_path: str, page_index: int = 0, dpi: int = 300, bubble_boxes=None
) -> dict | None:
    """Return vector spans, parsed tags and free text in raster pixel coordinates.

    Some drawing PDFs store an instrument tag's alphabetic prefix and numeric
    loop as separate native text spans. Nearby pairs are joined geometrically
    before falling back to OCR.
    """
    with fitz.open(pdf_path) as document:
        if page_index < 0 or page_index >= len(document):
            raise IndexError(f"PDF page index out of range: {page_index}")
        page = document[page_index]
        scale = dpi / 72.0
        spans = []
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = str(span.get("text", "")).strip()
                    if not text:
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    spans.append({
                        "text": text,
                        "bbox": [x0*scale, y0*scale, x1*scale, y1*scale],
                        "size": float(span.get("size", 0.0))*scale,
                    })
    if len(spans) < 5:
        return None

    tags, free_text = [], []
    consumed: set[int] = set()
    for index, span in enumerate(spans):
        parsed = parse_tag(span["text"])
        x0, y0, x1, y1 = span["bbox"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # A complete native tag span is unambiguous enough to keep even
        # when the drawing has no detectable bubble geometry. Only reconstructed
        # multi-span tags require bubble association.
        if parsed and not _temperature_unit_adjacent(span["bbox"], spans):
            tags.append({
                **parsed, "bbox": span["bbox"], "size": span["size"],
                "cx": (x0+x1)/2, "cy": (y0+y1)/2,
                "radius": max(1.0, min(x1-x0, y1-y0)/2),
            })
            consumed.add(index)

    joined, joined_indices = _joined_tag_spans(spans, bubble_boxes)
    existing = {item["tag"] for item in tags}
    for item in joined:
        if (item["tag"] not in existing
                and not _temperature_unit_adjacent(item["bbox"], spans)):
            tags.append(item)
            existing.add(item["tag"])
    consumed.update(joined_indices)

    for index, span in enumerate(spans):
        if index in consumed:
            continue
        free_text.append({
            "text": span["text"], "kind": classify_free_text(span["text"]),
            "bbox": span["bbox"], "size": span["size"],
        })
    return {"spans": spans, "tags": tags, "free_text": free_text}
