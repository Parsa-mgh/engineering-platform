"""PDF-only P&ID extraction to Instrument Index and IO List deliverables."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from typing import Any

from core.config import P2ID
from core.deliverable_generator import generate
from core.pid_deliverables import build_extracted
from core.pid_extract import extract_pid_many
from core.templates_engine.excel_renderer import render_workbook


def _write_outputs(
    pid_documents: list[dict[str, Any]],
    output_dir: str | Path,
    status: str = "generated",
) -> dict[str, Any]:
    """Write pipeline outputs from T1 records; this helper has no external data input."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    extraction_payload = {
        "status": status,
        "documents": pid_documents,
        "bubble_count": sum(item.get("bubble_count", 0) for item in pid_documents),
        "decoded_count": sum(item.get("decoded_count", 0) for item in pid_documents),
        "pattern_match_count": sum(item.get("pattern_match_count", 0) for item in pid_documents),
        "flagged_count": sum(item.get("flagged_count", 0) for item in pid_documents),
    }
    extracted = build_extracted(pid_documents)
    family_codes = (
        P2ID["instrument_index_family_code"],
        P2ID["io_list_family_code"],
    )
    deliverables: dict[str, Any] = {}
    generated_sheets: list[dict[str, Any]] = []
    for family_code in family_codes:
        result = generate(family_code, extracted)
        if result is None:
            raise RuntimeError(f"Configured P&ID deliverable family is not generator-backed: {family_code}")
        deliverables[family_code] = result
        generated_sheets.append({
            "title": "Instrument Index" if family_code == P2ID["instrument_index_family_code"] else "IO List",
            "columns": result["columns"],
            "rows": result["rows"],
        })

    deliverable_payload = {
        "status": status,
        "source_documents": [item.get("source_document") for item in pid_documents],
        "input_policy": "PDF files only; instrument list is not a generation input",
        "deliverables": deliverables,
    }
    if status == "no_input":
        generated_sheets = [{
            "title": "Status",
            "columns": ["status", "message"],
            "rows": [{"status": "no_input", "message": "No PDF input was supplied."}],
        }]

    (destination / "pid_extraction.json").write_text(
        json.dumps(extraction_payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    (destination / "pid_deliverables.json").write_text(
        json.dumps(deliverable_payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    render_workbook(
        model={},
        out_path=str(destination / "pid_only_workbook.xlsx"),
        sheets=[],
        generated_sheets=generated_sheets,
    )
    return {
        "status": status,
        "extraction": extraction_payload,
        "deliverables": deliverable_payload,
        "output_dir": str(destination),
    }


def run_pid_only_pipeline(
    pdf_paths: list[str | Path] | tuple[str | Path, ...] | None = None,
    output_dir: str | Path = "out/pid_only",
) -> dict[str, Any]:
    """Run the production path using PDF paths only; no revision/store writes occur."""
    paths = list(pdf_paths or [])
    if not paths:
        return _write_outputs([], output_dir, status="no_input")
    for path in paths:
        if Path(path).suffix.lower() != ".pdf":
            raise ValueError("P&ID-only generation accepts PDF files only")
    pid_documents = extract_pid_many(paths)
    return _write_outputs(pid_documents, output_dir, status="generated")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate P&ID-only Instrument Index and IO List.")
    parser.add_argument("--pdf", action="append", dest="pdfs", default=[], help="Input PDF; repeat for multiple drawings.")
    parser.add_argument("--out", default="out/pid_only", help="Output directory (default: out/pid_only).")
    args = parser.parse_args(argv)
    result = run_pid_only_pipeline(args.pdfs, args.out)
    print(json.dumps({
        "status": result["status"],
        "bubble_count": result["extraction"]["bubble_count"],
        "decoded_count": result["extraction"]["decoded_count"],
        "pattern_match_count": result["extraction"]["pattern_match_count"],
        "flagged_count": result["extraction"]["flagged_count"],
        "output_dir": result["output_dir"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
