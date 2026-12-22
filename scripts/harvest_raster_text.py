"""Auditable, measurement-only raster OCR report; never feeds engineering extraction."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import EXTRACTION, RASTER_TEXT
from core.raster_text import harvest_pdf

FIXTURE = ROOT / "samples" / "1902-05-ED-PR-PID-0110-B0.pdf"
OUTPUT = ROOT / "out" / "raster_harvest.json"
OCR_PASS = 1

# Discovery is deliberately broader than validation so rejected OCR candidates remain auditable.
CANDIDATE_PATTERNS = {
    "tags": r"(?<![A-Z0-9])[A-Z]{1,5}\s*[-_ ]?\s*\d{1,6}[A-Z]?(?![A-Z0-9])",
    "line_numbers": r"(?<![A-Z0-9])(?:\d{1,3}-\d{1,3}[A-Z]-\d{1,5}(?:-[A-Z0-9]+){0,3}|\d{1,3}\s*\"?-?[A-Z]{1,5}-\d{1,5}(?:-[A-Z0-9]+){0,4})(?![A-Z0-9])",
    "sizes": r"(?<![A-Z0-9])\d+(?:/\d*)?\s*\"",
    "setpoints": r"(?<![A-Z0-9])\d+(?:\.\d+)?\s*(?:bar|PSIG)\b",
    "equipment": r"(?<![A-Z0-9])[A-Z]{1,3}-\d{1,5}[A-Z]?(?![A-Z0-9])",
    "from_to_links": r"\b(?:FROM|TO)\s+[^\n;]+|\bLOCATE\s+NEAR\s+[^\n;]+",
}
VALIDATION_PATTERNS = {
    "tags": EXTRACTION["TAG_PATTERN"],
    "line_numbers": RASTER_TEXT["LINE_NUMBER_PATTERN"],
    "sizes": RASTER_TEXT["SIZE_PATTERN"],
    "setpoints": RASTER_TEXT["SETPOINT_PATTERN"],
    "equipment": RASTER_TEXT["EQUIPMENT_PATTERN"],
    "from_to_links": RASTER_TEXT["LINK_PATTERN"],
}
# These categories contain numeric identifiers/values. Matching text alone is not confirmation.
REQUIRES_INDEPENDENT_CONFIRMATION = {
    "tags", "line_numbers", "sizes", "setpoints", "equipment",
}
CATEGORIES = tuple(CANDIDATE_PATTERNS)


def _normalise(value: str) -> str:
    """Case-fold and collapse whitespace without rounding or altering numeric precision."""
    return re.sub(r"\s+", " ", value.strip()).upper()


def _counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "all": len(items),
        "valid": sum(item["status"] == "valid" for item in items),
        "rejected": sum(item["status"] == "rejected" for item in items),
        "needs_review": sum(item["status"] == "needs_review" for item in items),
    }


def _noise_rate(counts: dict[str, int]) -> dict[str, int | float]:
    numerator = counts["rejected"]
    denominator = counts["all"]
    return {
        "numerator": numerator,
        "denominator": denominator,
        "percentage": round((numerator / denominator * 100.0) if denominator else 0.0, 2),
    }


def _candidate_bbox(match: re.Match[str], line: dict[str, Any], tile: dict[str, Any]) -> dict[str, float] | None:
    """Map matching TSV word boxes from tile pixels into PDF page-point coordinates."""
    words = line.get("words", [])
    cursor = 0
    selected: list[dict[str, Any]] = []
    for word in words:
        token = word["text"]
        start, end = cursor, cursor + len(token)
        if start < match.end() and end > match.start():
            selected.append(word)
        cursor = end + 1
    if not selected:
        return None
    factor = float(tile["pixel_to_page_factor"])
    rect = tile["rect"]
    x0 = rect["x0"] + min(word["left"] for word in selected) * factor
    y0 = rect["y0"] + min(word["top"] for word in selected) * factor
    x1 = rect["x0"] + max(word["left"] + word["width"] for word in selected) * factor
    y1 = rect["y0"] + max(word["top"] + word["height"] for word in selected) * factor
    return {"x0": round(x0, 3), "y0": round(y0, 3), "x1": round(x1, 3), "y1": round(y1, 3)}


def _independent_observation_count(observations: list[dict[str, Any]]) -> int:
    # Same tile AND same OCR pass is one evidence source, however many repeats it contains.
    return len({(item["tile"], item["ocr_pass"]) for item in observations})


def classify_candidates(harvest: dict[str, Any]) -> dict[int, dict[str, list[dict[str, Any]]]]:
    """Capture every broad raw-line match, retain each occurrence, then classify by authoritative patterns."""
    discovery = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in CANDIDATE_PATTERNS.items()}
    validators = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in VALIDATION_PATTERNS.items()}
    grouped: dict[tuple[int, str, str], dict[str, Any]] = {}

    for tile in harvest.get("tiles", []):
        page_index = int(tile["page_index"])
        for line in tile.get("lines", []):
            raw_line = line.get("raw_text", "")
            for category in CATEGORIES:
                for match in discovery[category].finditer(raw_line):
                    raw = match.group(0)
                    normalised = _normalise(raw)
                    key = (page_index, category, normalised)
                    candidate = grouped.setdefault(key, {
                        "category": category,
                        "normalised_text": normalised,
                        "raw_strings": [],
                        "observations": [],
                    })
                    if raw not in candidate["raw_strings"]:
                        candidate["raw_strings"].append(raw)
                    candidate["observations"].append({
                        "document": harvest["source_document"],
                        "page_index": page_index,
                        "tile": tile["tile"],
                        "tile_row": tile["tile_row"],
                        "tile_col": tile["tile_col"],
                        "ocr_pass": OCR_PASS,
                        "raw": raw,
                        "raw_ocr_line": raw_line,
                        "bbox_page": _candidate_bbox(match, line, tile),
                    })

    pages: dict[int, dict[str, list[dict[str, Any]]]] = {}
    for (page_index, category, _), candidate in grouped.items():
        pattern = validators[category]
        passes_validation = pattern.fullmatch(candidate["normalised_text"]) is not None
        independent_count = _independent_observation_count(candidate["observations"])
        confirmed = independent_count >= 2
        if not passes_validation:
            status = "rejected"
        elif category in REQUIRES_INDEPENDENT_CONFIRMATION and not confirmed:
            status = "needs_review"
        else:
            status = "valid"
        candidate.update({
            "status": status,
            "validation": "pattern_match" if passes_validation else "pattern_mismatch",
            "validation_pattern": VALIDATION_PATTERNS[category],
            "independent_observation_count": independent_count,
            "independently_confirmed": confirmed,
        })
        pages.setdefault(page_index, {name: [] for name in CATEGORIES})[category].append(candidate)

    return pages


def _category_report(items: list[dict[str, Any]]) -> dict[str, Any]:
    counts = _counts(items)
    return {
        "counts": counts,
        "noise_rate": _noise_rate(counts),
        "candidates": items,
    }


def build_report(pdf_paths: Iterable[str | Path] | str | Path) -> dict[str, Any]:
    """Build complete per-document/per-page coverage, including pages with no candidates."""
    if isinstance(pdf_paths, (str, Path)):
        pdf_paths = [pdf_paths]
    """Build complete per-document/per-page coverage, including pages with no candidates."""
    documents = []
    for pdf_path in pdf_paths:
        source = Path(pdf_path)
        if not source.is_file():
            documents.append({
                "document": source.name,
                "status": "input_missing",
                "page_count": 0,
                "pages": [],
                "error": f"Input PDF not found: {source}",
            })
            continue
        harvest = harvest_pdf(source)
        found = classify_candidates(harvest)
        pages = []
        for page_index in range(harvest["page_count"]):
            page_categories = {}
            for category in CATEGORIES:
                page_categories[category] = _category_report(found.get(page_index, {}).get(category, []))
            pages.append({
                "page_index": page_index,
                "page_count": harvest["page_count"],
                "categories": page_categories,
            })
        document_items = [
            item
            for page in pages
            for category in CATEGORIES
            for item in page["categories"][category]["candidates"]
        ]
        category_totals = {}
        for category in CATEGORIES:
            items = [
                item for page in pages
                for item in page["categories"][category]["candidates"]
            ]
            counts = _counts(items)
            category_totals[category] = {"counts": counts, "noise_rate": _noise_rate(counts)}
        documents.append({
            "document": source.name,
            "status": "measured",
            "page_count": harvest["page_count"],
            "tile_count": len(harvest["tiles"]),
            "categories": category_totals,
            "pages": pages,
            "candidate_total": len(document_items),
        })

    all_items = [
        item for document in documents
        for page in document.get("pages", [])
        for category in CATEGORIES
        for item in page["categories"][category]["candidates"]
    ]
    overall = {}
    for category in CATEGORIES:
        items = [item for item in all_items if item["category"] == category]
        counts = _counts(items)
        overall[category] = {"counts": counts, "noise_rate": _noise_rate(counts)}
    return {
        "schema": "raster-harvest/v1",
        "status": "measured" if any(doc["status"] == "measured" for doc in documents) else "fixture_absent",
        "measurement_only": True,
        "semantic_warning": (
            "valid means only that the candidate matches its configured pattern; "
            "it does not establish that the text is an instrument tag or engineering truth. "
            "For example, PID-0110 matches the authoritative TAG_PATTERN."
        ),
        "noise_rate_definition": "NoiseRate = RejectedCandidates / AllCandidates * 100.",
        "normalisation": "Uppercase and collapse whitespace only; numeric precision and punctuation are preserved.",
        "independence_definition": (
            "Two observations are independent only when they come from different tiles OR "
            "different OCR passes. Repeated matches within the same tile and OCR pass are not independent."
        ),
        "confirmation_required_categories": sorted(REQUIRES_INDEPENDENT_CONFIRMATION),
        "candidate_detection_patterns": CANDIDATE_PATTERNS,
        "validation_patterns": VALIDATION_PATTERNS,
        "categories": overall,
        "documents": documents,
    }


def _expand_inputs(values: list[Path]) -> list[Path]:
    if not values:
        values = [FIXTURE]
    expanded: list[Path] = []
    for value in values:
        if value.is_dir():
            expanded.extend(sorted(value.rglob("*.pdf")))
        else:
            expanded.append(value)
    if not expanded:
        expanded.append(FIXTURE)
    # Stable de-duplication preserves caller order.
    result = []
    seen = set()
    for path in expanded:
        resolved = str(path.resolve())
        if resolved not in seen:
            seen.add(resolved)
            result.append(path)
    return result


def main(pdf_paths: list[Path] | None = None) -> int:
    inputs = _expand_inputs(pdf_paths or [])
    try:
        report = build_report(inputs)
    except Exception as exc:
        report = {
            "schema": "raster-harvest/v1",
            "status": "measurement_error",
            "measurement_only": True,
            "error": f"{type(exc).__name__}: {exc}",
            "documents": [],
        }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("RASTER_HARVEST_SUMMARY document page category all valid rejected needs_review noise_rate")
    for document in report.get("documents", []):
        for page in document.get("pages", []):
            for category, data in page["categories"].items():
                counts = data["counts"]
                rate = data["noise_rate"]
                print(
                    f"{document['document']} {page['page_index']} {category} "
                    f"{counts['all']} {counts['valid']} {counts['rejected']} "
                    f"{counts['needs_review']} {rate['numerator']}/{rate['denominator']}="
                    f"{rate['percentage']:.2f}%"
                )
    if report["status"] != "measured":
        print(f"RASTER_HARVEST_STATUS: {report['status']}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdfs", nargs="*", type=Path, help="PDF files or directories; defaults to the reference fixture")
    raise SystemExit(main(parser.parse_args().pdfs))
