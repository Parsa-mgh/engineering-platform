"""Regression coverage for the licensed real P&ID sample when locally available."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.vector_text import extract_vector_text


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "realistic_diagrams_pid_page.pdf"


@pytest.mark.skipif(not SAMPLE.is_file(), reason="licensed sample is downloaded by CI or supplied locally")
def test_ibiblio_pid_page_recovers_split_vector_instrument_tags():
    result = extract_vector_text(str(SAMPLE), page_index=0, dpi=300)
    assert result is not None
    tags = {item["tag"] for item in result["tags"]}
    assert "LT-38A" in tags
