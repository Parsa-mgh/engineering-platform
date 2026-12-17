"""Tests for native PDF text-layer extraction and OCR fallback."""
from __future__ import annotations
import json
import fitz
from scan2cad import run
from tests.make_synthetic_pid import make_pid
from core.vector_text import extract_vector_text


def _make_vector_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    entries = [
        ("101-PT-203", (60, 100)), ("PUMP DISCHARGE PRESSURE", (60, 150)),
        ("LINE 101-P-200", (60, 200)), ("DESIGN PRESSURE 10 BAR", (60, 250)),
        ("REVISION A", (60, 300)), ("SHEET 01", (60, 350)),
    ]
    for text, point in entries:
        page.insert_text(point, text, fontsize=12)
    doc.save(str(path))
    doc.close()
    return str(path)


def test_vector_text_extracts_tags_and_free_text(tmp_path):
    result = extract_vector_text(_make_vector_pdf(tmp_path / "vector.pdf"), dpi=300)
    assert result is not None
    assert any(item["tag"] == "101-PT-203" for item in result["tags"])
    assert any(item["text"] == "PUMP DISCHARGE PRESSURE" for item in result["free_text"])
    x0, y0, x1, y1 = result["spans"][0]["bbox"]
    assert x1 > x0 and y1 > y0


def test_run_uses_vector_source_and_raster_falls_back_to_ocr(tmp_path):
    vector_pdf = _make_vector_pdf(tmp_path / "vector.pdf")
    vector_out = tmp_path / "vector_out"
    _pages, tags = run(vector_pdf, str(vector_out), dpi=300, ocr_mode="tesseract")
    summary = json.loads((vector_out / "summary.json").read_text(encoding="utf-8"))
    assert summary["source"] == "vector"
    assert summary["pages"] == [{"page": 1, "source": "vector"}]
    assert any(tag.tag == "101-PT-203" for tag in tags)

    raster_pdf = make_pid(str(tmp_path / "raster.pdf"),
        ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"], revision="A")
    raster_out = tmp_path / "raster_out"
    run(raster_pdf, str(raster_out), dpi=400, ocr_mode="tesseract")
    raster_summary = json.loads((raster_out / "summary.json").read_text(encoding="utf-8"))
    assert raster_summary["source"] == "ocr"


def _make_split_vector_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # Real P&ID exports may store the alpha prefix and loop number as
    # separate native spans on adjacent baselines.
    page.insert_text((80, 120), "PT", fontsize=12)
    page.insert_text((80, 132), "1001", fontsize=12)
    for index, value in enumerate(("PUMP", "DISCHARGE", "PRESSURE", "SHEET", "01")):
        page.insert_text((240, 120 + index * 35), value, fontsize=12)
    doc.save(str(path))
    doc.close()
    return str(path)


def test_vector_text_joins_nearby_split_tag_spans(tmp_path):
    result = extract_vector_text(_make_split_vector_pdf(tmp_path / "split.pdf"), dpi=300)
    assert result is not None
    assert any(item["tag"] == "PT-1001" for item in result["tags"])
    assert not any(item["text"] in {"PT", "1001"} for item in result["free_text"])


def test_split_vector_tag_must_be_inside_a_bubble_when_boxes_are_supplied(tmp_path):
    pdf = _make_split_vector_pdf(tmp_path / "split_with_bubble.pdf")
    unfiltered = extract_vector_text(pdf, dpi=300)
    candidate = next(item for item in unfiltered["tags"] if item["tag"] == "PT-1001")

    inside = extract_vector_text(
        pdf, dpi=300,
        bubble_boxes=[(candidate["cx"], candidate["cy"], candidate["size"] * 3)],
    )
    outside = extract_vector_text(
        pdf, dpi=300,
        bubble_boxes=[(candidate["cx"] + 500, candidate["cy"] + 500, candidate["size"] * 3)],
    )
    assert any(item["tag"] == "PT-1001" for item in inside["tags"])
    assert not any(item["tag"] == "PT-1001" for item in outside["tags"])


def _make_temperature_context_pdf(path, include_unit, split_unit=False):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((80, 120), "DT 650", fontsize=12)
    if include_unit and split_unit:
        page.insert_text((124, 120), "o", fontsize=12, fontname="tiro")
        page.insert_text((130, 120), "F top, 710", fontsize=12)
    elif include_unit:
        page.insert_text((124, 120), "oF", fontsize=12)
    for index, value in enumerate(("DESIGN", "CONDITION", "PRESSURE", "SHEET", "01")):
        page.insert_text((240, 120 + index * 35), value, fontsize=12)
    doc.save(str(path))
    doc.close()
    return str(path)


def test_vector_parser_rejects_temperature_unit_adjacent_dt650(tmp_path):
    with_unit = extract_vector_text(
        _make_temperature_context_pdf(tmp_path / "dt650_of.pdf", True), dpi=300
    )
    split_unit = extract_vector_text(
        _make_temperature_context_pdf(tmp_path / "dt650_split_of.pdf", True, True), dpi=300
    )
    without_unit = extract_vector_text(
        _make_temperature_context_pdf(tmp_path / "dt650_only.pdf", False), dpi=300
    )
    assert with_unit is not None and split_unit is not None and without_unit is not None
    assert not any(item["tag"] == "DT650" for item in with_unit["tags"])
    assert not any(item["tag"] == "DT650" for item in split_unit["tags"])
    assert any(item["tag"] == "DT650" for item in without_unit["tags"])
