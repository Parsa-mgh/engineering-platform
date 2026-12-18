"""Ground-truth precision/recall tests for calibration reports."""
from __future__ import annotations

import json
import subprocess
import sys

from tests.make_synthetic_pid import make_hard_pid, make_pid


def test_synthetic_drawing_has_full_ground_truth_recall(tmp_path):
    tags = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    pdf = make_pid(str(tmp_path / "synthetic_truth.pdf"), tags, revision="A")
    truth = tmp_path / "truth.json"
    truth.write_text(json.dumps({"expected_tags": tags}), encoding="utf-8")
    output = tmp_path / "calibration"

    subprocess.run(
        [
            sys.executable, "scripts/calibrate.py", str(pdf), "--dpi", "400",
            "--out", str(output), "--truth", str(truth),
        ],
        check=True, capture_output=True, text=True, timeout=120,
    )

    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    metrics = report["truth"]
    assert metrics["recall"] == 1.0, metrics
    assert metrics["missed"] == []
    assert metrics["matched"] == sorted(tags)
    assert metrics["precision"] == 1.0
    assert metrics["extra"] == []
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert "Ground-truth accuracy" in markdown
    assert "Recall: 1.000" in markdown



def test_hard_synthetic_fixture_writes_and_uses_its_own_ground_truth(tmp_path):
    tags = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    pdf = make_hard_pid(str(tmp_path / "hard_150dpi.pdf"), tags)
    truth = tmp_path / "hard_150dpi_truth.json"
    assert truth.exists()
    assert json.loads(truth.read_text(encoding="utf-8")) == {"expected_tags": tags}

    output = tmp_path / "hard-calibration"
    subprocess.run(
        [
            sys.executable, "scripts/calibrate.py", str(pdf), "--dpi", "150",
            "--out", str(output), "--truth", str(truth),
        ],
        check=True, capture_output=True, text=True, timeout=120,
    )
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["truth"]["expected"] == len(tags)
    assert report["truth"]["recall"] == 0.0
    assert report["truth"]["missed"] == sorted(tags)



def test_zu01_from_equipment_label_is_an_extra_not_a_truth_match():
    from scripts.calibrate import _truth_metrics

    # In synthetic-hard, OCR read "ZU01" from the tiny radius-8 detection
    # centered on the equipment label P-201 at [759, 691]. It is syntactically
    # tag-shaped, but none of the six instrument tags in the fixture is ZU01.
    expected = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    report = {
        "tags": {
            "items": [{
                "center": [759, 691],
                "radius": 8,
                "raw_text": "ZU01",
                "parsed_tag": "ZU01",
            }]
        }
    }

    metrics = _truth_metrics(report, {"expected_tags": expected})

    assert metrics["matched"] == []
    assert metrics["extra"] == ["ZU01"]
    assert metrics["recall"] == 0.0
