"""P&ID-only vector bubble extraction. No OCR or external instrument-list access."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.config import P2ID
from core.vector_tags import TAG_RE, decode_bubble, detect_bubbles, glyphs_in, split_rows


def _bubble_record(
    bubble: dict[str, Any],
    bubble_index: int,
    drawings: list[dict[str, Any]],
    page_index: int,
) -> dict[str, Any]:
    glyphs = glyphs_in(bubble, drawings, settings=P2ID)
    rows = split_rows(glyphs, y_tol=P2ID["row_y_tolerance_pt"])
    decoded = decode_bubble(rows, settings=P2ID) if len(rows) >= P2ID["min_glyph_rows"] else None
    tag = decoded.get("tag") if decoded else None
    valid = bool(tag and TAG_RE.fullmatch(tag))
    confidence = (
        float(decoded.get("confidence", P2ID["empty_confidence"]))
        if decoded else P2ID["empty_confidence"]
    )
    review: list[str] = []
    if decoded is None:
        review.append("undecoded_bubble")
    else:
        symbols = str(decoded.get("prefix", "")) + str(decoded.get("body", ""))
        if "?" in symbols:
            review.append("unclassified_glyph")
        if not valid:
            review.append("invalid_tag_format")
        if confidence < P2ID["review_confidence_below"]:
            review.append("low_confidence")
    observation = {
        "source": "vector_path",
        "bubble_index": bubble_index,
        "glyph_count": len(glyphs),
        "row_count": len(rows),
        "decoded_prefix": decoded.get("prefix") if decoded else None,
        "decoded_body": decoded.get("body") if decoded else None,
        "confidence": confidence,
    }
    return {
        "tag": tag,
        "bubble_index": bubble_index,
        "valid": valid,
        "confidence": confidence,
        "page_index": page_index,
        "bubble_bbox": {
            "x0": float(bubble["x0"]),
            "y0": float(bubble["y0"]),
            "x1": float(bubble["x1"]),
            "y1": float(bubble["y1"]),
        },
        "observations": [observation],
        "needs_review": review,
    }


def extract_pid(pdf_path: str | Path) -> dict[str, Any]:
    """Extract one PDF; every geometrically detected bubble becomes one record."""
    source = Path(pdf_path)
    if source.suffix.lower() != ".pdf":
        raise ValueError("P&ID-only generation accepts PDF files only")
    if not source.is_file():
        raise FileNotFoundError(source)

    pages: list[dict[str, Any]] = []
    all_bubbles: list[dict[str, Any]] = []
    with fitz.open(str(source)) as document:
        page_count = document.page_count
        for page_index in range(page_count):
            page = document[page_index]
            drawings = page.get_drawings()
            detected = detect_bubbles(page, settings=P2ID)
            records = [
                _bubble_record(bubble, index, drawings, page_index)
                for index, bubble in enumerate(detected)
            ]
            all_bubbles.extend(records)
            pages.append({
                "page_index": page_index,
                "bubble_count": len(detected),
                "decoded_count": sum(bool(item["tag"]) for item in records),
                "pattern_match_count": sum(item["valid"] for item in records),
                "flagged_count": sum(bool(item["needs_review"]) for item in records),
                "bubbles": records,
            })
    return {
        "status": "extracted",
        "source_document": source.name,
        "page_count": page_count,
        "bubble_count": len(all_bubbles),
        "decoded_count": sum(bool(item["tag"]) for item in all_bubbles),
        "pattern_match_count": sum(item["valid"] for item in all_bubbles),
        "flagged_count": sum(bool(item["needs_review"]) for item in all_bubbles),
        "pages": pages,
        "bubbles": all_bubbles,
        "validation_semantics": "valid means TAG_RE pattern match only; it is not tag confirmation",
    }


def extract_pid_many(paths: list[str | Path] | tuple[str | Path, ...]) -> list[dict[str, Any]]:
    """Extract each supplied PDF independently, preserving document/page provenance."""
    return [extract_pid(path) for path in paths]
