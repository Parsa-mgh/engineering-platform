from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import io

import fitz
from PIL import Image

from core import raster_text
from core.config import RASTER_TEXT
from scripts import harvest_raster_text


def _blank_pdf(path: Path) -> None:
    document = fitz.open()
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
    assert all(count == 0 for count in report["counts"].values())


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
