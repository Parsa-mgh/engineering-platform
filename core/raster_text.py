"""Tiled PDF raster text harvesting for measurement-only diagnostics."""
from __future__ import annotations

import csv
import io
import subprocess
import warnings
from pathlib import Path
from typing import Any

import fitz
from PIL import Image

from core.config import RASTER_TEXT


def tile_page_rects(width: float, height: float, settings: dict[str, Any] | None = None) -> list[tuple[float, float, float, float]]:
    """Partition a page into a row-major grid of non-overlapping rectangles."""
    cfg = RASTER_TEXT if settings is None else settings
    rows = int(cfg["TILE_GRID_ROWS"])
    columns = int(cfg["TILE_GRID_COLUMNS"])
    maximum = int(cfg["MAX_TILES"])
    if rows <= 0 or columns <= 0 or rows * columns > maximum:
        raise ValueError("Configured raster tile grid exceeds MAX_TILES")
    rects = []
    for row in range(rows):
        y0 = height * row / rows
        y1 = height * (row + 1) / rows
        for column in range(columns):
            x0 = width * column / columns
            x1 = width * (column + 1) / columns
            rects.append((x0, y0, x1, y1))
    return rects


def _render_tile(page: fitz.Page, rect: tuple[float, float, float, float]) -> bytes:
    scale = int(RASTER_TEXT["DPI"]) / float(RASTER_TEXT["POINTS_PER_INCH"])
    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=fitz.Rect(*rect), alpha=False)
    png = pixmap.tobytes("png")
    maximum_pixels = int(RASTER_TEXT["MAX_IMAGE_PIXELS"])
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(png)) as image:
            pixels = image.width * image.height
            if pixels > maximum_pixels:
                raise ValueError(
                    f"Rendered tile exceeds MAX_IMAGE_PIXELS ({pixels} > {maximum_pixels})"
                )
            image.verify()
    return png


def _ocr_tsv(png: bytes) -> tuple[str, str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Return all TSV words and line groupings, including low-confidence OCR."""
    command = [
        str(RASTER_TEXT["TESSERACT_COMMAND"]), "stdin", "stdout",
        "--psm", str(RASTER_TEXT["PSM"]), "tsv",
    ]
    completed = subprocess.run(command, input=png, capture_output=True, check=True)
    decoded = completed.stdout.decode("utf-8", errors="replace")
    records = list(csv.DictReader(io.StringIO(decoded), delimiter="\t"))
    grouped: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    words: list[dict[str, Any]] = []
    minimum = float(RASTER_TEXT["MIN_CONFIDENCE"])
    for record in records:
        token = (record.get("text") or "").strip()
        if not token:
            continue
        try:
            confidence = float(record.get("conf") or "-1")
        except ValueError:
            confidence = -1.0
        key = tuple(record.get(name, "") for name in ("page_num", "block_num", "par_num", "line_num"))
        word = {
            "text": token,
            "confidence": confidence,
            "left": int(float(record.get("left") or 0)),
            "top": int(float(record.get("top") or 0)),
            "width": int(float(record.get("width") or 0)),
            "height": int(float(record.get("height") or 0)),
            "line_key": list(key),
        }
        grouped.setdefault(key, []).append(word)
        words.append(word)

    lines: list[dict[str, Any]] = []
    filtered_lines: list[str] = []
    for key, line_words in grouped.items():
        raw_line = " ".join(word["text"] for word in line_words)
        lines.append({"line_key": list(key), "raw_text": raw_line, "words": line_words})
        accepted = [word["text"] for word in line_words if word["confidence"] >= minimum]
        if accepted:
            filtered_lines.append(" ".join(accepted))
    raw_text = "\n".join(line["raw_text"] for line in lines)
    filtered_text = "\n".join(filtered_lines)
    return raw_text, filtered_text, words, lines


def harvest_page(page: fitz.Page, page_index: int) -> list[dict[str, Any]]:
    """Render every tile on a zero-based PDF page index and retain OCR geometry."""
    rects = tile_page_rects(float(page.rect.width), float(page.rect.height))
    columns = int(RASTER_TEXT["TILE_GRID_COLUMNS"])
    dpi_factor = float(RASTER_TEXT["POINTS_PER_INCH"]) / float(RASTER_TEXT["DPI"])
    tiles = []
    for tile_number, rect in enumerate(rects):
        png = _render_tile(page, rect)
        raw_text, filtered_text, words, lines = _ocr_tsv(png)
        tiles.append({
            "page_index": page_index,
            "tile": tile_number + 1,
            "tile_row": tile_number // columns,
            "tile_col": tile_number % columns,
            "rect": {"x0": rect[0], "y0": rect[1], "x1": rect[2], "y1": rect[3]},
            "pixel_to_page_factor": dpi_factor,
            "raw_text": raw_text,
            "filtered_text": filtered_text,
            "words": words,
            "lines": lines,
        })
    return tiles


def harvest_pdf(pdf_path: str | Path) -> dict[str, Any]:
    """Harvest all PDF pages without writing files or changing extraction behavior."""
    source = Path(pdf_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    tiles = []
    with fitz.open(str(source)) as document:
        page_count = document.page_count
        for page_index in range(page_count):
            tiles.extend(harvest_page(document[page_index], page_index))
    return {
        "source_document": source.name,
        "page_count": page_count,
        "tiles": tiles,
    }
