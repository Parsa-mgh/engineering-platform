"""Create an explicitly synthetic demo workbook and JSON using the production generator."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import DOC_CATALOGUE
from core.deliverable_generator import generate, supported_families
from core.templates_engine.excel_renderer import render_workbook

OUT_DIR = ROOT / "out"
DEMO_MARKER = "DEMO — SYNTHETIC DATA, NOT PROJECT DATA"


def build_demo_extracted() -> dict[str, Any]:
    """Return small, deliberately incomplete synthetic source records."""
    return {
        "source_document": "SYNTHETIC_DEMO_ONLY_NOT_A_PROJECT_DRAWING",
        "extraction_method": "synthetic",
        "tags": [
            {"tag": "PT-101", "type": "PT", "unit": "bar", "service": "water pressure", "signal_kind": "AI", "from_tag": "PT-101", "to_tag": "PLC-01"},
            {"tag": "TT-102", "type": "TT", "unit": "degC", "service": "process temperature", "signal_kind": "AI", "from_tag": "TT-102", "to_tag": "PLC-01"},
            {"tag": "FT-103", "type": "FT", "unit": "m3/h", "service": "flow measurement", "signal_kind": "AI", "from_tag": "FT-103", "to_tag": "PLC-01"},
            {"tag": "LT-104", "type": "LT", "unit": "%", "service": "tank level", "signal_kind": "AI", "from_tag": "LT-104", "to_tag": "PLC-01"},
            {"tag": "PSH-105", "type": "PSH", "unit": "bar", "signal_kind": "DI", "from_tag": "PSH-105", "to_tag": "ESD-01"},
            {"tag": "XV-106", "type": "XV", "unit": "", "service": "isolation valve", "from_tag": "XV-106", "to_tag": "ESD-01"},
        ],
        "equipment": [
            {"tag": "P-201", "type": "PUMP", "service": "water transfer", "power_kw": 5.5, "voltage": "400 V", "load": 5.5, "unit": "kW", "description": "Synthetic transfer pump"},
            {"tag": "V-202", "type": "VESSEL", "service": "water storage", "description": "Synthetic storage vessel"},
        ],
        "lines": [
            {"tag": "6-PW-101", "service": "water", "size": "DN50", "from_equipment": "P-201", "to_equipment": "V-202", "material": "CS"},
            {"tag": "4-PW-102", "service": "water", "size": "DN25", "from_equipment": "V-202", "to_equipment": "P-201", "material": "CS"},
        ],
    }


def _family_titles() -> dict[str, str]:
    return {
        item["code"]: item.get("family_en") or item.get("title") or item["code"]
        for item in DOC_CATALOGUE["FAMILIES"]
    }


def main(output_dir: str | Path = OUT_DIR) -> dict[str, Any]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    extracted = build_demo_extracted()
    titles = _family_titles()
    results = []
    workbook_sheets = []
    total_rows = 0
    total_review = 0

    for family_code in supported_families():
        result = generate(family_code, extracted)
        if result is None:
            raise RuntimeError(f"Supported family unexpectedly returned None: {family_code}")
        result["demo_marker"] = DEMO_MARKER
        results.append(result)
        total_rows += len(result["rows"])
        total_review += int(result["needs_review"])
        columns = ["DEMO — SYNTHETIC DATA, NOT PROJECT DATA", *result["columns"]]
        rows = [{"DEMO — SYNTHETIC DATA, NOT PROJECT DATA": "", **row} for row in result["rows"]]
        workbook_sheets.append({
            "title": titles.get(family_code, family_code),
            "columns": columns,
            "rows": rows,
        })

    payload = {
        "demo": True,
        "classification": DEMO_MARKER,
        "warning": "Synthetic demonstration only. NOT project data and NOT evidence about any real drawing.",
        "extracted": extracted,
        "families": results,
        "summary": {
            "families": len(results),
            "rows": total_rows,
            "needs_review": total_review,
        },
    }
    (output / "demo_deliverables.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    render_workbook(
        model={},
        out_path=str(output / "demo_workbook.xlsx"),
        sheets=[],
        generated_sheets=workbook_sheets,
    )
    print(
        f"DEMO ONLY: families={len(results)}, rows={total_rows}, "
        f"needs_review={total_review} ({DEMO_MARKER})"
    )
    return payload


if __name__ == "__main__":
    main()
