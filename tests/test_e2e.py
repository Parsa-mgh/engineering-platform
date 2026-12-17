"""End-to-end tests for scanned P&ID extraction and revision comparison."""
from __future__ import annotations

import json

import ezdxf
import pytest

from scan2cad import run, run_diff
from tests.make_synthetic_pid import make_pid


@pytest.mark.slow
def test_scanned_pid_extract_and_revision_diff(tmp_path):
    tags_a = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    tags_b = [
        "PT-1001", "FT-2005", "LSHH-401", "FCV-121",
        "TT-3002", "PDT-900", "AIT-777",
    ]

    pdf_a = make_pid(str(tmp_path / "revision_a.pdf"), tags_a, revision="A")
    pdf_b = make_pid(str(tmp_path / "revision_b.pdf"), tags_b, revision="B")

    out_a = tmp_path / "extract_a"
    _, records_a = run(pdf_a, str(out_a), dpi=400, ocr_mode="tesseract")
    found_a = {record.tag for record in records_a}
    assert len(found_a) >= 4
    assert "PT-1001" in found_a

    out_b = tmp_path / "extract_b"
    _, records_b = run(pdf_b, str(out_b), dpi=400, ocr_mode="tesseract")
    found_b = {record.tag for record in records_b}
    assert "AIT-777" in found_b

    dxf_path = out_a / "output_layered.dxf"
    assert dxf_path.is_file()
    drawing = ezdxf.readfile(str(dxf_path))
    required_layers = {
        "PIPING_PROCESS", "INSTRUMENT_SIGNALS",
        "INSTRUMENT_BUBBLES", "TAG_TEXT",
    }
    assert required_layers.issubset({layer.dxf.name for layer in drawing.layers})
    signal_entities = [
        entity for entity in drawing.modelspace()
        if entity.dxf.layer == "INSTRUMENT_SIGNALS"
    ]
    assert signal_entities, "Expected at least one detected dashed signal line"

    diff_dir = tmp_path / "revision_diff"
    report = run_diff(pdf_a, pdf_b, str(diff_dir), dpi=400, ocr_mode="tesseract")
    added = {item["tag"] for item in report["added"]}
    removed = {item["tag"] for item in report["removed"]}
    modified = {item["tag"] for item in report["modified"]}

    assert "AIT-777" in added
    assert "FCV-120" in removed
    # Current tag-identity diff treats FCV renumbering as remove + add.
    assert "FCV-121" in added or "FCV-120" in modified
    persisted = json.loads((diff_dir / "diff.json").read_text(encoding="utf-8"))
    assert persisted["summary"]["total_changes"] >= 2
