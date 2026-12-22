from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import io

import fitz
from PIL import Image

from core import raster_text
from core.config import RASTER_TEXT
from scripts import harvest_raster_text


def _blank_pdf(path: Path, page_count: int = 1) -> None:
    document = fitz.open()
    for _ in range(page_count):
        document.new_page(width=120, height=80)
    document.save(path)
    document.close()


def _tsv(rows: tuple[tuple[str, str], ...] = ()) -> bytes:
    header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    body = "".join(
        f"5\t1\t1\t1\t1\t{index}\t0\t0\t10\t10\t{confidence}\t{text}\n"
        for index, (text, confidence) in enumerate(rows, start=1)
    )
    return (header + body).encode()


def test_tile_grid_covers_page_once_without_overlap():
    rects = raster_text.tile_page_rects(120, 80)
    area = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in rects)
    assert area == 120 * 80
    for index, first in enumerate(rects):
        for second in rects[index + 1:]:
            overlap_width = max(0, min(first[2], second[2]) - max(first[0], second[0]))
            overlap_height = max(0, min(first[3], second[3]) - max(first[1], second[1]))
            assert overlap_width * overlap_height == 0


def test_empty_synthetic_pdf_yields_zero_candidates(tmp_path, monkeypatch):
    pdf = tmp_path / "empty.pdf"
    _blank_pdf(pdf)
    monkeypatch.setattr(
        raster_text.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=_tsv(), stderr=b"", returncode=0),
    )
    report = harvest_raster_text.build_report(pdf)
    assert report["status"] == "measured"
    assert report["documents"][0]["page_count"] == 1
    assert all(
        data["counts"]["all"] == 0
        for data in report["documents"][0]["pages"][0]["categories"].values()
    )


def test_config_values_drive_grid_render_psm_and_confidence(tmp_path, monkeypatch):
    pdf = tmp_path / "config.pdf"
    _blank_pdf(pdf)
    settings = dict(RASTER_TEXT)
    settings.update({
        "TILE_GRID_ROWS": 2,
        "TILE_GRID_COLUMNS": 3,
        "DPI": 72,
        "POINTS_PER_INCH": 72.0,
        "PSM": 6,
        "MIN_CONFIDENCE": 60.0,
        "MAX_TILES": 6,
        "MAX_IMAGE_PIXELS": 1000000,
        "TESSERACT_COMMAND": "test-tesseract",
    })
    monkeypatch.setattr(raster_text, "RASTER_TEXT", settings)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        with Image.open(io.BytesIO(kwargs["input"])) as image:
            assert image.size == (40, 40)
        return SimpleNamespace(
            stdout=_tsv((("HIGH", "75"), ("LOW", "25"))),
            stderr=b"",
            returncode=0,
        )

    monkeypatch.setattr(raster_text.subprocess, "run", fake_run)
    with fitz.open(pdf) as document:
        tiles = raster_text.harvest_page(document[0], 1)
    assert len(tiles) == settings["TILE_GRID_ROWS"] * settings["TILE_GRID_COLUMNS"]
    assert all(call[0][0] == settings["TESSERACT_COMMAND"] for call in calls)
    assert all(call[0][call[0].index("--psm") + 1] == str(settings["PSM"]) for call in calls)
    assert all(tile["filtered_text"] == "HIGH" for tile in tiles)
    assert all(tile["raw_text"] == "HIGH LOW" for tile in tiles)



def _tile(tile_number: int, line_text: str, words: list[dict]) -> dict:
    return {
        "page_index": 0,
        "tile": tile_number,
        "tile_row": 0,
        "tile_col": tile_number - 1,
        "rect": {"x0": 10.0, "y0": 20.0, "x1": 100.0, "y1": 80.0},
        "pixel_to_page_factor": 0.24,
        "lines": [{"raw_text": line_text, "words": words}],
    }


def _word(text: str, left: int = 100) -> dict:
    return {"text": text, "left": left, "top": 200, "width": 50, "height": 20}


def test_pid_document_identifier_is_pattern_match_not_semantic_tag():
    harvest = {
        "source_document": "0110-B0.pdf",
        "tiles": [_tile(1, "PID-0110", [_word("PID-0110")])],
    }
    candidate = harvest_raster_text.classify_candidates(harvest)[0]["tags"][0]
    assert candidate["validation"] == "pattern_match"
    assert candidate["status"] == "needs_review"
    assert candidate["normalised_text"] == "PID-0110"


def test_repeated_match_in_same_tile_is_not_independent():
    harvest = {
        "source_document": "drawing.pdf",
        "tiles": [_tile(
            1, "17.4 bar 17.4 bar",
            [
                _word("17.4", 100), _word("bar", 155),
                _word("17.4", 220), _word("bar", 275),
            ],
        )],
    }
    candidate = harvest_raster_text.classify_candidates(harvest)[0]["setpoints"][0]
    assert len(candidate["observations"]) == 2
    assert candidate["independent_observation_count"] == 1
    assert candidate["status"] == "needs_review"


def test_different_tiles_confirm_identical_numeric_candidate_and_preserve_bbox():
    harvest = {
        "source_document": "drawing.pdf",
        "tiles": [
            _tile(1, "17.4 bar", [_word("17.4"), _word("bar", 155)]),
            _tile(2, "17.4 bar", [_word("17.4"), _word("bar", 155)]),
        ],
    }
    candidate = harvest_raster_text.classify_candidates(harvest)[0]["setpoints"][0]
    assert candidate["independent_observation_count"] == 2
    assert candidate["status"] == "valid"
    assert candidate["observations"][0]["raw_ocr_line"] == "17.4 bar"
    assert candidate["observations"][0]["tile_row"] == 0
    assert candidate["observations"][0]["tile_col"] == 0
    assert candidate["observations"][0]["bbox_page"] == {
        "x0": 34.0, "y0": 68.0, "x1": 59.2, "y1": 72.8,
    }


def test_close_but_different_setpoints_are_not_merged_and_bad_size_is_rejected():
    harvest = {
        "source_document": "drawing.pdf",
        "tiles": [_tile(
            1, '17.4 bar 17.45 bar 3/"',
            [
                _word("17.4"), _word("bar", 155),
                _word("17.45", 220), _word("bar", 280),
                _word('3/"', 340),
            ],
        )],
    }
    found = harvest_raster_text.classify_candidates(harvest)[0]
    assert {item["normalised_text"] for item in found["setpoints"]} == {
        "17.4 BAR", "17.45 BAR",
    }
    assert len(found["setpoints"]) == 2
    assert found["sizes"][0]["status"] == "rejected"



def test_harvest_pdf_visits_every_page_with_zero_based_indices(tmp_path, monkeypatch):
    pdf = tmp_path / "two-pages.pdf"
    _blank_pdf(pdf, page_count=2)
    monkeypatch.setattr(
        raster_text.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=_tsv(), stderr=b"", returncode=0),
    )
    harvest = raster_text.harvest_pdf(pdf)
    assert harvest["page_count"] == 2
    assert {tile["page_index"] for tile in harvest["tiles"]} == {0, 1}
    assert len(harvest["tiles"]) == 2 * RASTER_TEXT["TILE_GRID_ROWS"] * RASTER_TEXT["TILE_GRID_COLUMNS"]



def test_different_ocr_passes_are_independent_within_same_tile():
    first = _tile(1, "17.4 bar", [_word("17.4"), _word("bar", 155)])
    second = _tile(1, "17.4 bar", [_word("17.4"), _word("bar", 155)])
    first["ocr_pass"] = 1
    second["ocr_pass"] = 2
    harvest = {"source_document": "drawing.pdf", "tiles": [first, second]}
    candidate = harvest_raster_text.classify_candidates(harvest)[0]["setpoints"][0]
    assert candidate["independent_observation_count"] == 2
    assert {item["ocr_pass"] for item in candidate["observations"]} == {1, 2}
    assert candidate["status"] == "valid"
