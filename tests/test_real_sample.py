"""Regression coverage for the licensed real P&ID sample when locally available."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from core.bubbles import detect_bubbles
from core.config import DEFAULT
from core.loader import load_page_images
from core.preprocess import preprocess
from core.vector_text import extract_vector_text


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "realistic_diagrams_pid_page.pdf"


@pytest.mark.skipif(not SAMPLE.is_file(), reason="licensed sample is downloaded by CI or supplied locally")
def test_ibiblio_pid_page_recovers_split_vector_instrument_tags():
    page = load_page_images(str(SAMPLE), dpi=300)[0]
    _gray, raw_bw, _angle = preprocess(page[1], 300, deskew_enabled=False)
    bubbles = detect_bubbles(raw_bw, replace(DEFAULT, dpi=300))
    result = extract_vector_text(str(SAMPLE), page_index=0, dpi=300, bubble_boxes=bubbles)
    assert result is not None
    tags = {item["tag"] for item in result["tags"]}
    assert "LT-38A" in tags
    assert "DT650" not in tags
