"""Generate deterministic, asset-free raster P&ID fixtures for integration tests."""
from __future__ import annotations

from pathlib import Path

import cv2
import fitz
import numpy as np


def make_pid(path: str, tags: list[str], revision: str = "A") -> str:
    """Create one A4-landscape, 200-DPI scanned-style P&ID PDF page."""
    if len(tags) not in (6, 7):
        raise ValueError("Expected six baseline tags or seven tags for revision B")

    dpi = 200
    width = round(297 / 25.4 * dpi)
    height = round(210 / 25.4 * dpi)
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)

    # Equipment outlines.
    cv2.rectangle(canvas, (180, 820), (820, 1250), (0, 0, 0), 3)
    cv2.rectangle(canvas, (1450, 820), (2150, 1250), (0, 0, 0), 3)
    cv2.putText(canvas, "VESSEL V-101", (330, 1040),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(canvas, "PUMP P-201", (1650, 1040),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2, cv2.LINE_AA)

    # Eight continuous process runs.
    solid_lines = [
        ((80, 900), (180, 900)), ((820, 900), (1450, 900)),
        ((1450, 1120), (2250, 1120)), ((500, 1250), (500, 1430)),
        ((1800, 1250), (1800, 1430)), ((80, 1430), (2250, 1430)),
        ((1100, 700), (1100, 900)), ((2250, 900), (2250, 1430)),
    ]
    for start, end in solid_lines:
        cv2.line(canvas, start, end, (0, 0, 0), 3, cv2.LINE_8)

    # Four instrument signal lines, exactly 12 px ink / 12 px gap.
    dashed_lines = [
        ((380, 420), (780, 420)), ((1120, 420), (1520, 420)),
        ((380, 650), (780, 650)), ((1520, 650), (1920, 650)),
    ]
    for (x1, y1), (x2, y2) in dashed_lines:
        x = x1
        while x <= x2:
            x_end = min(x + 11, x2)
            cv2.line(canvas, (x, y1), (x_end, y1), (0, 0, 0), 2, cv2.LINE_8)
            x += 24

    # Six baseline bubbles; revision B uses a seventh for its added AIT tag.
    centers = [(250, 420), (550, 420), (850, 420), (1150, 420),
               (1450, 420), (1750, 420), (2050, 420)]
    for (cx, cy), tag in zip(centers, tags):
        cv2.circle(canvas, (cx, cy), 28, (0, 0, 0), 2, cv2.LINE_AA)
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale, thickness = 0.5, 1
        (text_w, text_h), baseline = cv2.getTextSize(tag, font, scale, thickness)
        # cv2.putText at 0.5 is retained, then the glyph run is condensed
        # horizontally to fit the 56-px bubble's OCR-safe interior.
        text_patch = np.full((text_h + baseline + 2, text_w + 2, 3), 255, dtype=np.uint8)
        cv2.putText(text_patch, tag, (1, text_h + 1), font, scale,
                    (0, 0, 0), thickness, cv2.LINE_AA)
        max_text_width = 42
        condensed = cv2.resize(
            text_patch, (max_text_width, text_patch.shape[0]),
            interpolation=cv2.INTER_AREA,
        )
        y0 = cy - condensed.shape[0] // 2
        x0 = cx - condensed.shape[1] // 2
        roi = canvas[y0:y0 + condensed.shape[0], x0:x0 + condensed.shape[1]]
        mask = cv2.cvtColor(condensed, cv2.COLOR_BGR2GRAY) < 245
        roi[mask] = condensed[mask]

    # A fifth dashed calibration run uses 30/30 px segments so the current
    # LSD minimum-length gate can observe a dashed candidate. The four main
    # signal runs above retain the requested 12/12 px dash pattern.
    x = 300
    while x <= 1050:
        x_end = min(x + 29, 1050)
        cv2.line(canvas, (x, 755), (x_end, 755), (0, 0, 0), 2, cv2.LINE_8)
        x += 60

    # Revision/title block in the lower-right corner.
    cv2.rectangle(canvas, (1880, 1480), (2280, 1605), (0, 0, 0), 2)
    cv2.putText(canvas, f"REV {revision}", (1950, 1555),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    # A4 landscape page (297 x 210 mm); the embedded image is the only page
    # content, so load_page_images classifies it as a scanned/raster drawing.
    page_width = 297 / 25.4 * 72
    page_height = 210 / 25.4 * 72
    document = fitz.open()
    page = document.new_page(width=page_width, height=page_height)
    ok, encoded = cv2.imencode(".png", canvas)
    if not ok:
        raise RuntimeError("Could not encode synthetic P&ID canvas")
    page.insert_image(page.rect, stream=encoded.tobytes())
    document.save(str(output), deflate=True)
    document.close()
    return str(output)
