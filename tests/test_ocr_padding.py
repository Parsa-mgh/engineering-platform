"""Regression tests for proportional OCR crop padding."""
from __future__ import annotations

import numpy as np

from core.config import DEFAULT
from core.ocr import OcrEngine


def test_tag_crop_is_padded_before_dpi_scaled_upscale():
    cfg = DEFAULT.__class__(dpi=150)
    engine = OcrEngine("tesseract", cfg=cfg)
    crop = np.zeros((24, 84), dtype=np.uint8)

    variants, factor = engine.prepare_tag_crop(crop)

    # 0.5 * native crop height = 12px on every side.
    # The original 24px crop still controls the 40px (150-DPI) upscale.
    assert factor == 40 / 24
    raw = variants[0][1]
    assert raw.shape == (80, 180)
    assert np.all(raw[0, :] == 255)
    assert np.all(raw[-1, :] == 255)
    assert np.all(raw[:, 0] == 255)
    assert np.all(raw[:, -1] == 255)

    # Native-resolution fallback carries the same white border.
    fallback = variants[-1][1]
    assert fallback.shape == (48, 108)
    assert np.all(fallback[0, :] == 255)
