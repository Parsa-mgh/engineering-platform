from __future__ import annotations

import ast
import json
from pathlib import Path

import fitz
from openpyxl import Workbook

from core import store
from core.config import GENERATION, P2ID, VECTOR
from core.deliverable_generator import generate
from core.pid_deliverables import build_extracted
from core.pid_extract import extract_pid
from scripts.run_pid_only_pipeline import _write_outputs, main, run_pid_only_pipeline


def _pdf(path: Path) -> Path:
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()
    return path


def _synthetic_document():
    return {
        "status": "extracted",
        "source_document": "1902-05-ED-PR-PID-0110-B0.pdf",
        "page_count": 1,
        "bubble_count": 2,
        "decoded_count": 1,
        "pattern_match_count": 1,
        "flagged_count": 1,
        "pages": [{
            "page_index": 0,
            "bubbles": [
                {
                    "tag": "PT-1001",
                    "valid": True,
                    "confidence": 1.0,
                    "page_index": 0,
                    "bubble_bbox": {"x0": 1, "y0": 1, "x1": 2, "y1": 2},
                    "observations": [{"source": "vector_path"}],
                    "needs_review": [],
                },
                {
                    "tag": None,
                    "valid": False,
                    "confidence": 0.0,
                    "page_index": 0,
                    "bubble_bbox": {"x0": 3, "y0": 3, "x1": 4, "y1": 4},
                    "observations": [{"source": "vector_path"}],
                    "needs_review": ["undecoded_bubble"],
                },
            ],
        }],
        "bubbles": [],
    }


def test_extract_pid_emits_one_record_for_every_detected_bubble(tmp_path, monkeypatch):
    from core import pid_extract

    pdf_path = _pdf(tmp_path / "synthetic.pdf")
    bubbles = [
        {"x0": 0.0, "y0": 0.0, "x1": 32.0, "y1": 32.0},
        {"x0": 40.0, "y0": 0.0, "x1": 72.0, "y1": 32.0},
    ]
    monkeypatch.setattr(pid_extract, "detect_bubbles", lambda page, settings=None: bubbles)
    monkeypatch.setattr(
        pid_extract,
        "glyphs_in",
        lambda bubble, drawings, settings=None: [{}] if bubble["x0"] == 0 else [],
    )
    monkeypatch.setattr(
        pid_extract,
        "split_rows",
        lambda glyphs, y_tol=None: [[{}], [{}]] if glyphs else [],
    )
    monkeypatch.setattr(
        pid_extract,
        "decode_bubble",
        lambda rows, settings=None: {
            "tag": "PT-1001", "prefix": "PT", "body": "1001", "confidence": 1.0
        },
    )

    result = extract_pid(pdf_path)
    assert result["bubble_count"] == 2
    assert len(result["bubbles"]) == 2
    assert result["bubbles"][0]["valid"] is True
    assert result["bubbles"][1]["tag"] is None
    assert result["bubbles"][1]["needs_review"] == ["undecoded_bubble"]


def test_build_extracted_contains_only_tag_and_provenance_fields():
    extracted = build_extracted(_synthetic_document())
    assert len(extracted["tags"]) == 2
    assert extracted["tags"][0]["tag"] == "PT-1001"
    assert extracted["tags"][0]["page_index"] == 0
    forbidden = {"type", "instrument_type", "service", "signal_kind", "variable", "setpoint"}
    assert all(not (forbidden & set(record)) for record in extracted["tags"])
    assert extracted["lines"] == []
    assert extracted["equipment"] == []


def test_missing_pid_fields_become_needs_review_not_guesses():
    extracted = build_extracted(_synthetic_document())
    instrument_index = generate(P2ID["instrument_index_family_code"], extracted)
    assert instrument_index["rows"][0]["tag"] == "PT-1001"
    assert instrument_index["rows"][0]["type"] == GENERATION["UNKNOWN_MARKER"]
    assert instrument_index["rows"][0]["service"] == GENERATION["UNKNOWN_MARKER"]
    assert instrument_index["rows"][0]["needs_review"] is True

    io_list = generate(P2ID["io_list_family_code"], extracted)
    assert io_list["rows"][0]["signal_kind"] == GENERATION["UNKNOWN_MARKER"]
    assert io_list["rows"][0]["needs_review"] is True


def test_t1_t2_t3_do_not_import_openpyxl_or_the_scoring_script():
    root = Path(__file__).resolve().parents[1]
    paths = [
        root / "core" / "pid_extract.py",
        root / "core" / "pid_deliverables.py",
        root / "scripts" / "run_pid_only_pipeline.py",
    ]
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = {alias.name for alias in node.names}
                assert "openpyxl" not in imported
                assert "pandas" not in imported
                assert "scripts.score_pid_only" not in imported
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("openpyxl")
                assert not module.startswith("pandas")
                assert module not in {"scripts.score_pid_only", "score_pid_only"}


def test_synthetic_pipeline_output_does_not_create_revisions_or_changes(tmp_path):
    store.init_db(tmp_path / "pid-only.db")
    project_id = store.create_project("P&ID only test")
    revision_id = store.add_revision(
        project_id, "A", "pid-only-test-sha",
        [{"tag": "PT-1001", "change_type": "added", "field": "tag"}],
        status="approved",
    )
    before_revisions = store.list_revisions(project_id)
    before_changes = store.get_changes(revision_id)

    _write_outputs([_synthetic_document()], tmp_path / "out")

    assert store.list_revisions(project_id) == before_revisions
    assert store.get_changes(revision_id) == before_changes


def test_no_pdf_input_writes_explicit_no_input_report_and_exits_zero(tmp_path):
    result = run_pid_only_pipeline([], tmp_path / "no-input")
    assert result["status"] == "no_input"
    extraction = json.loads((tmp_path / "no-input" / "pid_extraction.json").read_text())
    deliverables = json.loads((tmp_path / "no-input" / "pid_deliverables.json").read_text())
    assert extraction["status"] == "no_input"
    assert deliverables["status"] == "no_input"
    assert main(["--out", str(tmp_path / "cli-no-input")]) == 0


def test_generation_cli_rejects_non_pdf_inputs(tmp_path):
    csv_path = tmp_path / "tags.csv"
    csv_path.write_text("tag\\nPT-1001\\n", encoding="utf-8")
    try:
        run_pid_only_pipeline([csv_path], tmp_path / "reject")
    except ValueError as error:
        assert "PDF files only" in str(error)
    else:
        raise AssertionError("Non-PDF generation input was accepted")


def test_scoring_script_reads_oracle_separately_and_scores_page_sets(tmp_path):
    from scripts.score_pid_only import score_pid_only

    oracle_path = tmp_path / "oracle.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Instrument Tag", "P&ID No."])
    sheet.append(["PT-1001", "1902-05-ED-PR-PID-0110-B0/P01"])
    workbook.save(oracle_path)
    workbook.close()

    extraction_path = tmp_path / "pid_extraction.json"
    extraction_path.write_text(json.dumps({
        "documents": [{
            "source_document": "1902-05-ED-PR-PID-0110-B0.pdf",
            "pages": [{
                "page_index": 0,
                "bubbles": [{"tag": "PT-1001", "valid": True}],
            }],
        }],
    }), encoding="utf-8")

    result = score_pid_only(extraction_path, oracle_path)
    page = result["per_page"][0]
    assert page["score_status"] == "scored"
    assert page["expected"] == 1
    assert page["decoded"] == 1
    assert page["matched"] == 1
    assert page["recall"] == 1.0
    assert page["precision"] == 1.0


def test_pid_only_geometry_settings_match_the_frozen_vector_decoder():
    keys = (
        "bubble_min_pt", "bubble_max_pt", "bubble_square_delta_pt",
        "merge_tolerance_pt", "glyph_height_min_pt", "glyph_height_max_pt",
        "glyph_width_min_pt", "glyph_width_max_pt", "row_y_tolerance_pt",
        "feature_tolerance", "feature_bar_min",
    )
    assert {key: P2ID[key] for key in keys} == {key: VECTOR[key] for key in keys}
