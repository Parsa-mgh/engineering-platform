"""Run the real reference P&ID through extraction and every supported generator."""
from __future__ import annotations

import json
from pathlib import Path

from core.deliverable_generator import generate, supported_families
from core.extraction_bridge import extract_from_pdf

SOURCE = Path("samples/1902-05-ED-PR-PID-0110-B0.pdf")
OUTPUT = Path("out")


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    extracted = extract_from_pdf(str(SOURCE))
    deliverables = {}
    summaries = []
    for family_code in supported_families():
        result = generate(family_code, extracted)
        if result is None:
            continue
        deliverables[family_code] = result
        summaries.append(
            f"{family_code}: rows={len(result['rows'])} needs_review={result['needs_review']}"
        )
    (OUTPUT / "real_extraction.json").write_text(
        json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUTPUT / "real_deliverables.json").write_text(
        json.dumps(deliverables, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"REAL PIPELINE: method={extracted['extraction_method']} "
        f"tags={len(extracted['tags'])} lines={len(extracted['lines'])} "
        f"equipment={len(extracted['equipment'])}"
    )
    for summary in summaries:
        print(summary)
    for note in extracted.get("notes", []):
        print(f"NOTE: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
