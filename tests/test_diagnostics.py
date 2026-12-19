from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from core.ocr import parse_tag
from scripts.diagnose_hard import diagnose_image


class _FakeOcr:
    def prepare_tag_crop(self, crop):
        return [("upscaled_raw", crop)], 1.0

    def read_tag(self, crop):
        text = "PT-1001"
        return text, 1.0, parse_tag(text), "test"


def test_hard_diagnostics_script_writes_expected_json(tmp_path):
    image = np.full((240, 320, 3), 255, dtype=np.uint8)
    cv2.circle(image, (160, 120), 28, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(image, "PT-1001", (128, 124), cv2.FONT_HERSHEY_SIMPLEX,
                0.35, (0, 0, 0), 1, cv2.LINE_AA)
    output = tmp_path / "hard-diagnostics"

    result = diagnose_image(image, 300, output, engine=_FakeOcr())
    payload = json.loads((output / "diagnostics.json").read_text(encoding="utf-8"))

    assert payload["candidate_count"] >= 1
    assert payload["upscale"]["scaled_target_height_px"] == 80.0
    assert "effective_height_histogram" in payload
    assert "radius_bucket_counts" in payload
    candidate = payload["candidates"][0]
    assert {
        "radius_px", "center", "glyph_height_px", "effective_height_px",
        "diagnostic_checks", "rejection_reason", "passed_pipeline",
    } <= candidate.keys()
    assert result["pipeline_thresholds_changed"] is False
