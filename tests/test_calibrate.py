"""Regression test for the calibration CLI output."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from tests.make_synthetic_pid import make_pid


@pytest.mark.slow
def test_calibrate_report_contains_expected_metrics(tmp_path):
    tags = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    pdf = make_pid(str(tmp_path / "synthetic.pdf"), tags, revision="A")
    output = tmp_path / "calib"
    subprocess.run(
        [sys.executable, "scripts/calibrate.py", str(pdf), "--dpi", "400", "--out", str(output)],
        check=True, capture_output=True, text=True, timeout=120,
    )
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert {"page_count", "dpi", "raster_vs_vector", "bubbles", "free_text", "lines"}.issubset(report)
    assert report["bubbles"]["detected"] >= 1
    assert report["bubbles"]["parsed_tags"] >= 1
    assert (output / "report.md").is_file()
    assert (output / "overlay.png").is_file()
