"""Tests for DPI-scaled bubble OCR crop preparation and rotation selection."""
from __future__ import annotations

import numpy as np

from core.config import Config
from core.ocr import OcrEngine


def expected_padded_upscaled_shape(crop_shape, cfg):
    height, width = crop_shape
    pad = max(1, int(round(height * cfg.ocr_padding_factor)))
    target_height = max(1, int(round(cfg.ocr_min_crop_height_px * cfg.dpi / 300.0)))
    factor = max(1.0, target_height / float(height))
    return (
        int(round((height + 2 * pad) * factor)),
        int(round((width + 2 * pad) * factor)),
    )


def expected_native_padded_shape(crop_shape, cfg):
    height, width = crop_shape
    pad = max(1, int(round(height * cfg.ocr_padding_factor)))
    return height + 2 * pad, width + 2 * pad


def make_engine(**kwargs):
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(**kwargs)
    return engine


def test_tag_crop_is_upscaled_to_dpi_scaled_minimum_height():
    engine = make_engine(dpi=150, ocr_min_crop_height_px=80.0)
    crop = np.full((20, 70), 255, dtype=np.uint8)
    variants, factor = engine.prepare_tag_crop(crop)
    assert factor == 2.0
    assert variants[0][0] == "upscaled_raw"
    assert variants[0][1].shape == expected_padded_upscaled_shape(crop.shape, engine.cfg)
    assert variants[1][0] == "upscaled_otsu"
    assert variants[1][1].shape == expected_padded_upscaled_shape(crop.shape, engine.cfg)


def test_rotation_order_is_deterministic_and_first_parseable_angle_wins(monkeypatch):
    engine = make_engine(ocr_try_original_fallback=False)
    seen_pixels = []

    def fake_rotate(crop, angle):
        return np.full_like(crop, angle + 100)

    def fake_read(crop, **kwargs):
        pixel = int(crop[0, 0])
        seen_pixels.append(pixel)
        return ("PT1001", 0.9) if pixel == 103 else ("unreadable", 0.1)

    monkeypatch.setattr(engine, "_rotate_upscaled", fake_rotate)
    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert text == "PT1001"
    assert confidence == 0.9
    assert parsed["tag"] == "PT1001"
    assert variant == "upscaled_raw_rot_+3deg"
    assert seen_pixels == [85, 88, 91, 94, 97, 255, 103]


def test_rotation_sweep_is_bounded_to_eleven_and_keeps_zero_degree_result(monkeypatch):
    engine = make_engine(
        ocr_try_otsu_variant=False,
        ocr_try_original_fallback=False,
    )
    seen_pixels = []

    def fake_rotate(crop, angle):
        return np.full_like(crop, angle + 100)

    def fake_read(crop, **kwargs):
        seen_pixels.append(int(crop[0, 0]))
        return "zero-degree-text" if int(crop[0, 0]) == 255 else "rotated-text", 0.4

    monkeypatch.setattr(engine, "_rotate_upscaled", fake_rotate)
    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert len(seen_pixels) == 11
    assert text == "zero-degree-text"
    assert confidence == 0.4
    assert parsed is None
    assert variant == "upscaled_raw_rot_+0deg"


def test_read_tag_does_not_upscale_above_minimum():
    engine = make_engine(dpi=300, ocr_min_crop_height_px=80.0)
    crop = np.full((100, 120), 255, dtype=np.uint8)
    variants, factor = engine.prepare_tag_crop(crop)
    assert factor == 1.0
    assert variants[0][1].shape == expected_native_padded_shape(crop.shape, engine.cfg)


def test_otsu_and_original_fallback_remain_after_failed_rotation_sweep(monkeypatch):
    engine = make_engine()
    seen_shapes = []

    def fake_rotate(crop, angle):
        return crop

    def fake_read(crop, **kwargs):
        seen_shapes.append(crop.shape)
        if len(seen_shapes) == 12:
            return "FT2005", 0.9
        return "unreadable", 0.2

    monkeypatch.setattr(engine, "_rotate_upscaled", fake_rotate)
    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert text == "FT2005"
    assert confidence == 0.9
    assert parsed["tag"] == "FT2005"
    assert variant == "upscaled_otsu"
    assert len(seen_shapes) == 13
    assert seen_shapes[:11] == [expected_padded_upscaled_shape((24, 80), engine.cfg)] * 11
    assert seen_shapes[11] == expected_padded_upscaled_shape((24, 80), engine.cfg)
    assert seen_shapes[12] == expected_native_padded_shape((24, 80), engine.cfg)


def test_original_crop_still_overrides_conflicting_valid_upscaled_tag(monkeypatch):
    engine = make_engine()
    seen_shapes = []

    def fake_rotate(crop, angle):
        return crop

    def fake_read(crop, **kwargs):
        seen_shapes.append(crop.shape)
        if len(seen_shapes) == 1:
            return "PT1001", 0.8
        return "FT2005", 0.9

    monkeypatch.setattr(engine, "_rotate_upscaled", fake_rotate)
    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert text == "FT2005"
    assert confidence == 0.9
    assert parsed["tag"] == "FT2005"
    assert variant == "original_fallback"
    assert len(seen_shapes) == 2
    assert seen_shapes[0] == expected_padded_upscaled_shape((24, 80), engine.cfg)
    assert seen_shapes[1] == expected_native_padded_shape((24, 80), engine.cfg)
