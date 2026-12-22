"""Report raw raster OCR candidates; never feeds the production extractor."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import RASTER_TEXT
from core.raster_text import harvest_pdf

FIXTURE = ROOT / "samples" / "1902-05-ED-PR-PID-0110-B0.pdf"
OUTPUT = ROOT / "out" / "raster_text.json"
CATEGORY_PATTERNS = {
    "tags": "TAG_PATTERN",
    "line_numbers": "LINE_NUMBER_PATTERN",
    "sizes": "SIZE_PATTERN",
    "setpoints": "SETPOINT_PATTERN",
    "equipment": "EQUIPMENT_PATTERN",
    "from_to_links": "LINK_PATTERN",
}


def classify_candidates(harvest: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Extract candidate strings only; retain exact OCR text and tile provenance."""
    patterns = {
        category: re.compile(str(RASTER_TEXT[key]), re.IGNORECASE)
        for category, key in CATEGORY_PATTERNS.items()
    }
    candidates = {category: [] for category in CATEGORY_PATTERNS}
    for tile in harvest.get("tiles", []):
        text = tile.get("filtered_text") or ""
        for category, pattern in patterns.items():
            for match in pattern.finditer(text):
                candidates[category].append({
                    "raw": match.group(0),
                    "page": tile["page"],
                    "tile": tile["tile"],
                })
    return candidates


def build_report(pdf_path: str | Path) -> dict[str, Any]:
    source = Path(pdf_path)
    if not source.is_file():
        return {
            "status": "fixture_absent",
            "source_document": source.name,
            "page_count": 0,
            "tile_count": 0,
            "candidates": {category: [] for category in CATEGORY_PATTERNS},
            "counts": {category: 0 for category in CATEGORY_PATTERNS},
        }
    harvest = harvest_pdf(source)
    candidates = classify_candidates(harvest)
    return {
        "status": "measured",
        "source_document": source.name,
        "page_count": harvest["page_count"],
        "tile_count": len(harvest["tiles"]),
        "tiles": harvest["tiles"],
        "candidates": candidates,
        "counts": {category: len(items) for category, items in candidates.items()},
    }


def main(pdf_path: str | Path = FIXTURE) -> int:
    """Write under out/ and always return zero, including absent fixture or OCR errors."""
    try:
        report = build_report(pdf_path)
    except Exception as exc:
        report = {
            "status": "measurement_error",
            "source_document": Path(pdf_path).name,
            "error": f"{type(exc).__name__}: {exc}",
            "page_count": 0,
            "tile_count": 0,
            "candidates": {category: [] for category in CATEGORY_PATTERNS},
            "counts": {category: 0 for category in CATEGORY_PATTERNS},
        }
    try:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"RASTER TEXT REPORT WRITE ERROR: {type(exc).__name__}: {exc}")
        return 0
    print(f"RASTER TEXT STATUS: {report['status']}")
    for category, count in report["counts"].items():
        examples = [item["raw"] for item in report["candidates"][category][:3]]
        print(f"{category}: {count}; examples={examples}")
    if report["status"] == "fixture_absent":
        print("Fixture absent; zero candidates measured.")
    if report["status"] == "measurement_error":
        print(f"Measurement error: {report['error']}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", nargs="?", type=Path, default=FIXTURE)
    args = parser.parse_args()
    raise SystemExit(main(args.pdf))
