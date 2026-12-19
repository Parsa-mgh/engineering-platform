from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from core.ocr import parse_tag
from scripts.diagnose_hard import build_console_summary, diagnose_image, format_summary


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
    assert payload["input_image"]["width_px"] == 320
    assert payload["input_image"]["height_px"] == 240
    assert payload["input_image"]["dpi_if_known"] == 300
    assert payload["input_image"]["configured_minimum_dpi"] == 340
    assert {
        "raw_ocr_text", "ocr_confidence", "upscale_factor",
        "crop_saved", "parse_tag_reason",
    } <= candidate.keys()
    assert candidate["raw_ocr_text"] == "PT-1001"
    assert candidate["ocr_confidence"] == 1.0
    assert candidate["upscale_factor"] == candidate["effective_height_px"] / candidate["glyph_height_px"]
    assert (output / candidate["crop_saved"]).is_file()
    assert "crop_box" in candidate
    assert "crop_center_offset_px" in candidate
    assert len(candidate["image_size"]) == 2
    assert candidate["crop_padding_px"] >= 0
    assert "bubble_center" in candidate and "bubble_radius" in candidate
    assert "crop_clipped" in candidate
    assert "ocr_text_padded" in candidate
    assert {"ocr_input_size", "ocr_input_mode", "ocr_input_mean", "ocr_input_min", "ocr_input_max", "ocr_input_nonwhite_ratio", "ocr_psm", "ocr_lang", "ocr_returned_empty", "ocr_error"} <= candidate.keys()



def test_console_summary_has_expected_sections_for_tiny_synthetic_result():
    result = {
        "candidate_count": 2,
        "dpi": 150,
        "radius_bucket_counts": {"6-10px": 2},
        "upscale": {"scaled_target_height_px": 40.0},
        "candidates": [
            {
                "candidate_index": 1, "center": [260, 420], "radius_px": 8, "glyph_height_px": 5,
                "effective_height_px": 10.0, "ocr_text": "PT-1001",
                "parsed_tag": "PT-1001", "rejection_reason": None,
            },
            {
                "candidate_index": 2, "center": [302, 420], "radius_px": 9, "glyph_height_px": 3,
                "effective_height_px": 6.0, "ocr_text": "",
                "parsed_tag": None, "rejection_reason": "OCR returned no text",
            },
        ],
    }
    summary = build_console_summary(result, expected_tags=("PT-1001", "FT-2005"))

    assert {
        "candidate_count", "radius_bucket_counts", "effective_height_histogram",
        "upscale_cap_px", "tag_results", "valid_tag_count", "expected_tag_count",
        "lines",
    } <= summary.keys()
    assert summary["candidate_count"] == 2
    assert summary["radius_bucket_counts"] == {"6-10px": 2}
    assert summary["effective_height_histogram"] == [
        {"range_px": "5-9px", "count": 1},
        {"range_px": "10-14px", "count": 1},
    ]
    assert summary["upscale_cap_px"] == 40.0
    assert summary["valid_tag_count"] == 1
    assert "MAPPING: matched=2/2 unique_candidates=2 unmatched=none" in summary["lines"]
    assert "  BINDING: PT-1001 -> candidate 1" in summary["lines"]
    assert "  BINDING: FT-2005 -> candidate 2" in summary["lines"]
    assert "RECALL 1/2 (one-to-one exact parsed-tag matches only)" in summary["lines"]



def test_duplicate_ocr_text_summary_groups_synthetic_hard_tag_pair():
    result = {
        "candidate_count": 2,
        "dpi": 150,
        "radius_bucket_counts": {"11-15px": 2},
        "upscale": {"scaled_target_height_px": 40.0},
        "candidates": [
            {
                "candidate_index": 1, "center": [260, 420], "radius_px": 11, "glyph_height_px": 8,
                "effective_height_px": 40.0, "ocr_text": "same-text",
                "raw_ocr_text": "same-text", "parsed_tag": "PT-1001",
                "rejection_reason": None, "crop_center_offset_px": 0.0,
                "crop_clipped": False,
            },
            {
                "candidate_index": 2, "center": [302, 420], "radius_px": 12, "glyph_height_px": 8,
                "effective_height_px": 40.0, "ocr_text": "same-text",
                "raw_ocr_text": "same-text", "parsed_tag": "FT-2005",
                "rejection_reason": None, "crop_center_offset_px": 1.5,
                "crop_clipped": False,
            },
        ],
    }
    summary = build_console_summary(result, expected_tags=("PT-1001", "FT-2005"))
    assert "DUPLICATE_OCR_TEXT: same-text <- PT-1001, FT-2005" in summary["lines"]


def test_no_calibration_flag_is_accepted(monkeypatch, tmp_path):
    from scripts import diagnose_hard

    calls = []
    monkeypatch.setattr(
        diagnose_hard, "diagnose_input",
        lambda input_path, dpi, out_dir: calls.append((input_path, dpi, out_dir)),
    )

    diagnose_hard.main([
        "--no-calibration", "--input", "hard.pdf", "--dpi", "150",
        "--out", str(tmp_path),
    ])

    assert calls == [("hard.pdf", 150, str(tmp_path))]


def test_format_summary_returns_compact_plain_text():
    report = {
        "candidate_count": 1,
        "dpi": 150,
        "radius_bucket_counts": {"6-10px": 1},
        "upscale": {"scaled_target_height_px": 40.0},
        "candidates": [{
            "candidate_index": 1, "center": [260, 420], "radius_px": 8, "glyph_height_px": 4,
            "effective_height_px": 8.0, "ocr_text": "PT-1001",
            "parsed_tag": "PT-1001", "rejection_reason": None,
        }],
    }
    summary = format_summary(report)
    assert "HARD BASELINE DIAGNOSTICS" in summary
    assert "Radius buckets:" in summary
    assert "Effective glyph height (5 px buckets):" in summary
    assert "Upscale target/cap actually applied:" in summary
    assert "Expected hard-baseline tags:" in summary
    assert "RECALL 1/6" in summary
    assert "TAG: raw_ocr_text='PT-1001'" in summary
    assert len(summary.splitlines()) <= 60
    assert "\\x1b" not in summary


def test_one_to_one_mapping_reports_conflict_as_unmatched():
    result = {
        "dpi": 150, "radius_bucket_counts": {},
        "upscale": {"scaled_target_height_px": 40.0},
        "candidates": [{
            "candidate_index": 7, "center": [281, 420], "radius_px": 28,
            "glyph_height_px": 8, "effective_height_px": 40,
            "ocr_text": "PT-1001", "parsed_tag": "PT-1001",
            "rejection_reason": None, "crop_center_offset_px": 0,
            "crop_clipped": False,
        }],
    }
    summary = build_console_summary(result, expected_tags=("PT-1001", "FT-2005"))
    assert "MAPPING: matched=0/2 unique_candidates=0 unmatched=PT-1001,FT-2005" in summary["lines"]
    assert "MAPPING_CONFLICT: FT-2005,PT-1001 -> candidate 7" in summary["lines"]
    assert "RECALL 0/2 (one-to-one exact parsed-tag matches only)" in summary["lines"]


def test_hard_fixture_generator_exercises_150_and_340_dpi(tmp_path):
    import fitz
    from tests.make_synthetic_pid import make_hard_pid

    low = tmp_path / "hard_150dpi.pdf"
    valid = tmp_path / "hard_340dpi.pdf"
    make_hard_pid(str(low), dpi=150)
    make_hard_pid(str(valid), dpi=340)
    with fitz.open(low) as low_doc, fitz.open(valid) as valid_doc:
        low_pix = low_doc[0].get_pixmap(dpi=150)
        valid_pix = valid_doc[0].get_pixmap(dpi=340)
        assert low_pix.width == round(297 / 25.4 * 150)
        assert valid_pix.width == round(297 / 25.4 * 340)
        assert low_doc[0].rect == valid_doc[0].rect


def test_ocr_variant_lines_are_emitted_for_synthetic_crop(tmp_path):
    class DiagnosticFake(_FakeOcr):
        def read(self, crop, **kwargs):
            return ("", 0.0)
    image = np.full((240, 320, 3), 255, dtype=np.uint8)
    cv2.circle(image, (160, 120), 28, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(image, "PT-1001", (128, 124), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1, cv2.LINE_AA)
    report = diagnose_image(image, 300, tmp_path / "variant-diagnostics", engine=DiagnosticFake())
    lines = build_console_summary(report)["lines"]
    assert any("OCR_VARIANT:" in line and "variant=raw_crop" in line for line in lines)
    assert any("OCR_VARIANT:" in line and "variant=inverted_polarity" in line for line in lines)

def test_window_stage_and_wider_diagnostics_emit_for_synthetic_crop(tmp_path, monkeypatch):
    class StageFake(_FakeOcr):
        def read(self, crop, **kwargs):
            return ("PT-1001", 0.87)
        def read_tag(self, crop):
            return ("PT-1001", 0.87, parse_tag("PT-1001"), "synthetic")
    image = np.full((240, 320, 3), 255, dtype=np.uint8)
    cv2.circle(image, (160, 120), 28, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(image, "PT-1001", (128, 124), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                (0, 0, 0), 1, cv2.LINE_AA)
    from scripts import diagnose_hard\n    monkeypatch.setattr(diagnose_hard, "HARD_BASELINE_CENTERS_150DPI", ((160, 120),) * 6)\n    report = diagnose_image(image, 150, tmp_path / "window-stage", engine=StageFake())
    lines = build_console_summary(report)["lines"]
    assert any(line.startswith("WINDOW:") for line in lines)
    assert any(line.startswith("STAGE:") and "stage=raw" in line for line in lines)
    assert any(line.startswith("STAGE:") and "stage=after_rotation_best" in line for line in lines)
    assert any(line.startswith("WIDER:") for line in lines)
    assert report["window_measurements"]
    assert "ink_touches_border" in report["window_measurements"][0]
    assert "detector_breakdown" in report

