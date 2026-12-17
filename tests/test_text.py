"""Synthetic tests for free-text detection and classification."""
from __future__ import annotations

import cv2
import numpy as np

from core.config import DEFAULT
from core.ocr import OcrEngine
from core.text import classify_free_text, detect_text_regions, extract_free_text


def test_synthetic_line_number_and_pipe_size_are_extracted():
    image = np.full((120, 800), 255, dtype=np.uint8)
    cv2.putText(image, "100-P-1201-A1B", (12, 55),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, 0, 2, cv2.LINE_AA)
    cv2.putText(image, '2"', (560, 55),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, 0, 2, cv2.LINE_AA)

    engine = OcrEngine(mode="tesseract", cfg=DEFAULT)
    found = extract_free_text(image, engine, [], DEFAULT)

    assert any(item["kind"] == "line_number" for item in found), found
    assert any(item["kind"] == "pipe_size" for item in found), found


def test_text_inside_bubble_is_excluded():
    image = np.full((180, 240), 255, dtype=np.uint8)
    cv2.circle(image, (120, 90), 48, 0, 2)
    cv2.putText(image, "PT-1001", (76, 98),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, 0, 2, cv2.LINE_AA)

    regions = detect_text_regions(image)
    assert regions, "Expected to detect glyph contours inside the bubble"
    engine = OcrEngine(mode="tesseract", cfg=DEFAULT)
    found = extract_free_text(image, engine, [(120, 90, 48)], DEFAULT)
    assert found == []


def test_free_text_regex_classification():
    assert classify_free_text("100-P-1201-A1B") == "line_number"
    assert classify_free_text('2"') == "pipe_size"
    assert classify_free_text('3/4"') == "pipe_size"
    assert classify_free_text("DN50") == "pipe_size"
    assert classify_free_text("6 IN") == "pipe_size"
    assert classify_free_text("A1B") == "piping_class"
    assert classify_free_text("150#") == "piping_class"
    assert classify_free_text("CL300") == "piping_class"
    assert classify_free_text("ABC") == "note"
