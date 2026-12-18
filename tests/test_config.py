"""Configuration defaults, immutability, scaling, and CLI de-duplication."""
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from core.config import DEFAULT, Config, scaled


def test_defaults_match_current_pipeline_values():
    assert DEFAULT.dpi == 300
    assert DEFAULT.px_per_mm == 0.0847
    assert DEFAULT.min_line_len_px == 15.0
    assert DEFAULT.classify_min_line_len_px == 25.0
    assert DEFAULT.dash_duty_min == 0.15
    assert DEFAULT.dash_duty_max == 0.75
    assert DEFAULT.dash_min_runs == 3
    assert DEFAULT.bubble_r_min == 11
    assert DEFAULT.bubble_r_max == 45
    assert DEFAULT.hough_dp == 1.2
    assert DEFAULT.hough_min_dist == 28
    assert DEFAULT.hough_param1 == 120
    assert DEFAULT.hough_param2 == 26
    assert DEFAULT.hough_blur_sigma == 1.2
    assert DEFAULT.ocr_window_w_factor == 4.0
    assert DEFAULT.ocr_window_h_factor == 1.2
    assert DEFAULT.ocr_psm == 7
    assert DEFAULT.ocr_whitelist == "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/"
    assert DEFAULT.ocr_rotation_angles_deg == tuple(range(-15, 16, 3))


def test_scaled_uses_configured_dpi():
    assert scaled(DEFAULT, 15.0) == 15.0
    assert scaled(Config(dpi=600), 15.0) == 30.0


def test_config_is_frozen():
    with pytest.raises(FrozenInstanceError):
        DEFAULT.dpi = 600


def test_scan2cad_has_no_copied_threshold_literals():
    source = (Path(__file__).resolve().parents[1] / "scan2cad.py").read_text(
        encoding="utf-8"
    )
    for literal in ('"0.15"', '"0.75"', '"4.0"', '"1.2"'):
        assert literal not in source
