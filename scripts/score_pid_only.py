"""External scoring oracle for P&ID-only extraction; never imported by generation."""
from __future__ import annotations

import argparse
import json
import sys
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from typing import Any

from openpyxl import load_workbook

from core.config import P2ID


def _header_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").strip().lower()).strip()


def _find_column(headers: list[Any], aliases: tuple[str, ...]) -> int:
    lookup = {_header_key(value): index for index, value in enumerate(headers)}
    for alias in aliases:
        key = _header_key(alias)
        if key in lookup:
            return lookup[key]
    raise ValueError(f"Instrument list is missing required column; accepted headers: {aliases}")


def _pid_references(value: Any) -> list[tuple[str, int | None]]:
    text = str(value or "").strip().upper()
    if not text:
        return []
    document_pattern = re.compile(P2ID["pid_document_id_pattern"])
    page_pattern = re.compile(P2ID["pid_page_suffix_pattern"])
    page_match = page_pattern.search(text)
    page_number = None
    if page_match:
        page_number = int(page_match.group("page") or page_match.group("page_suffix"))
        page_number -= int(P2ID["page_number_base"])
    references = []
    for match in document_pattern.finditer(text):
        references.append((match.group("drawing"), page_number))
    return references


def _score_sets(expected: set[str], decoded: set[str]) -> dict[str, Any]:
    both = expected & decoded
    list_only = expected - decoded
    pid_only = decoded - expected
    return {
        "expected": len(expected),
        "decoded": len(decoded),
        "matched": len(both),
        "recall": len(both) / len(expected) if expected else None,
        "precision": len(both) / len(decoded) if decoded else None,
        "three_state_counts": {
            "in_both": len(both),
            "list_only": len(list_only),
            "pid_only": len(pid_only),
        },
        "in_both": sorted(both),
        "list_only": sorted(list_only),
        "pid_only": sorted(pid_only),
    }


def _drawing_id(source_document: str) -> str:
    match = re.search(P2ID["pid_document_id_pattern"], source_document.upper())
    return match.group("drawing") if match else Path(source_document).stem


def score_pid_only(extraction_path: str | Path, instrument_list_path: str | Path) -> dict[str, Any]:
    """Compare P&ID pattern-matched decoded tags against the separate XLSX oracle."""
    extraction_file = Path(extraction_path)
    oracle_file = Path(instrument_list_path)
    if oracle_file.suffix.lower() != ".xlsx":
        raise ValueError("The scoring oracle must be an .xlsx instrument list")
    extraction = json.loads(extraction_file.read_text(encoding="utf-8"))

    expected_by_document: dict[str, set[str]] = defaultdict(set)
    expected_by_page: dict[tuple[str, int], set[str]] = defaultdict(set)
    unassigned_by_document: dict[str, set[str]] = defaultdict(set)
    workbook = load_workbook(oracle_file, read_only=True, data_only=True)
    try:
        worksheet = workbook.active
        rows = worksheet.iter_rows(values_only=True)
        headers = list(next(rows, ()))
        tag_column = _find_column(headers, P2ID["instrument_tag_headers"])
        pid_column = _find_column(headers, P2ID["pid_number_headers"])
        for row in rows:
            if max(tag_column, pid_column) >= len(row):
                continue
            tag = str(row[tag_column] or "").strip().upper()
            if not tag:
                continue
            for drawing_id, page_index in _pid_references(row[pid_column]):
                expected_by_document[drawing_id].add(tag)
                if page_index is None:
                    unassigned_by_document[drawing_id].add(tag)
                else:
                    expected_by_page[(drawing_id, page_index)].add(tag)
    finally:
        workbook.close()

    decoded_by_document: dict[str, set[str]] = defaultdict(set)
    decoded_by_page: dict[tuple[str, int], set[str]] = defaultdict(set)
    page_records: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for document in extraction.get("documents", []):
        if not isinstance(document, dict):
            continue
        drawing_id = _drawing_id(str(document.get("source_document") or ""))
        for page in document.get("pages", []):
            page_index = int(page.get("page_index", 0))
            key = (drawing_id, page_index)
            for bubble in page.get("bubbles", []):
                tag = str(bubble.get("tag") or "").strip().upper()
                # valid is strictly the frozen TAG_RE pattern-match flag, not confirmation.
                if tag and bubble.get("valid") is True:
                    decoded_by_document[drawing_id].add(tag)
                    decoded_by_page[key].add(tag)
            page_records[key].append(page)

    per_page = []
    for (drawing_id, page_index), pages in sorted(page_records.items()):
        decoded = decoded_by_page[(drawing_id, page_index)]
        expected = expected_by_page.get((drawing_id, page_index))
        if expected is not None:
            result = _score_sets(expected, decoded)
            score_status = "scored"
        elif unassigned_by_document.get(drawing_id):
            result = {
                "expected": None,
                "decoded": len(decoded),
                "matched": None,
                "recall": None,
                "precision": None,
                "three_state_counts": None,
                "decoded_tags": sorted(decoded),
            }
            score_status = "not_scored_page_mapping_missing"
        else:
            result = {
                "expected": None,
                "decoded": len(decoded),
                "matched": None,
                "recall": None,
                "precision": None,
                "three_state_counts": None,
                "decoded_tags": sorted(decoded),
            }
            score_status = "not_scored_no_oracle_rows"
        per_page.append({
            "drawing_id": drawing_id,
            "page_index": page_index,
            "score_status": score_status,
            **result,
        })

    per_document = []
    for drawing_id in sorted(set(expected_by_document) | set(decoded_by_document)):
        expected = expected_by_document.get(drawing_id, set())
        decoded = decoded_by_document.get(drawing_id, set())
        per_document.append({"drawing_id": drawing_id, **_score_sets(expected, decoded)})

    all_expected = set().union(*expected_by_document.values()) if expected_by_document else set()
    all_decoded = set().union(*decoded_by_document.values()) if decoded_by_document else set()
    return {
        "status": "scored" if expected_by_document else "no_oracle_matches",
        "oracle_source": oracle_file.name,
        "generation_input": "PDF extraction JSON only; oracle is read only in this scoring script",
        "per_page": per_page,
        "per_document": per_document,
        "aggregate": _score_sets(all_expected, all_decoded),
        "page_mapping_note": (
            "Page-level scores require a page suffix in the P&ID No. cell (for example PAGE 2 or /P02). "
            "Rows with drawing references only are scored at document level and are not allocated to pages."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score P&ID-only extraction against an external instrument-list oracle.")
    parser.add_argument("--extraction", required=True, help="pid_extraction.json produced by the PDF-only pipeline.")
    parser.add_argument("--instrument-list", required=True, help="External XLSX scoring oracle; never a generation input.")
    parser.add_argument("--out", default="out/pid_only/score.json", help="Score report JSON path.")
    args = parser.parse_args(argv)
    report = score_pid_only(args.extraction, args.instrument_list)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "expected": report["aggregate"]["expected"],
        "decoded": report["aggregate"]["decoded"],
        "matched": report["aggregate"]["matched"],
        "recall": report["aggregate"]["recall"],
        "precision": report["aggregate"]["precision"],
        "out": str(output),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
