"""Tests for DPI-scaled bubble OCR crop preparation and variant selection."""
from __future__ import annotations

import numpy as np

from core.config import Config
from core.ocr import OcrEngine


def test_tag_crop_is_upscaled_to_dpi_scaled_minimum_height():
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(dpi=150, ocr_min_crop_height_px=80.0)
    crop = np.full((20, 70), 255, dtype=np.uint8)

    variants, factor = engine.prepare_tag_crop(crop)

    assert factor == 2.0
    assert variants[0][0] == "upscaled_raw"
    assert variants[0][1].shape == (80, 180)
    assert variants[1][0] == "upscaled_otsu"
    assert variants[1][1].shape == (80, 180)


def test_read_tag_accepts_first_variant_that_parses(monkeypatch):
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(dpi=300, ocr_min_crop_height_px=80.0)
    seen = []

    def fake_read(crop, psm=None, whitelist=None, preserve_spaces=False, add_padding=True):
        seen.append((crop.shape, psm))
        if len(seen) == 1:
            return "not-a-tag", 0.5
        return "PT1001", 0.8

    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8), psm=8
    )

    assert text == "PT1001"
    assert confidence == 0.8
    assert parsed["tag"] == "PT1001"
    assert variant == "upscaled_otsu"
    assert seen == [((160, 347), 8), ((160, 347), 8), ((48, 104), 8)]


def test_read_tag_does_not_upscale_above_minimum():
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(dpi=300, ocr_min_crop_height_px=80.0)
    crop = np.full((100, 120), 255, dtype=np.uint8)

    variants, factor = engine.prepare_tag_crop(crop)

    assert factor == 1.0
    assert variants[0][1].shape == (200, 220)

def test_read_tag_uses_original_crop_only_after_enlarged_variants_fail(monkeypatch):
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(dpi=300, ocr_min_crop_height_px=80.0)
    seen_shapes = []

    def fake_read(crop, psm=None, whitelist=None, preserve_spaces=False, add_padding=True):
        seen_shapes.append(crop.shape)
        if len(seen_shapes) == 3:
            return "FT2005", 0.9
        return "unreadable", 0.2

    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert text == "FT2005"
    assert confidence == 0.9
    assert parsed["tag"] == "FT2005"
    assert variant == "original_fallback"
    assert seen_shapes == [(160, 347), (160, 347), (48, 104)]

def test_original_crop_wins_when_upscaled_valid_tag_disagrees(monkeypatch):
    engine = OcrEngine.__new__(OcrEngine)
    engine.cfg = Config(dpi=300, ocr_min_crop_height_px=80.0)
    seen_shapes = []

    def fake_read(crop, psm=None, whitelist=None, preserve_spaces=False, add_padding=True):
        seen_shapes.append(crop.shape)
        if len(seen_shapes) == 1:
            return "PT1001", 0.8
        if len(seen_shapes) == 2:
            return "FT2005", 0.9
        return "", 0.0

    monkeypatch.setattr(engine, "read", fake_read)
    text, confidence, parsed, variant = engine.read_tag(
        np.full((24, 80), 255, dtype=np.uint8)
    )

    assert text == "FT2005"
    assert confidence == 0.9
    assert parsed["tag"] == "FT2005"
    assert variant == "original_fallback"
    assert seen_shapes == [(80, 347), (48, 104)]
