"""Generate deterministic, asset-free raster P&ID fixtures for integration tests."""
from __future__ import annotations

from pathlib import Path
import json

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
        scale, thickness = 0.7, 1
        (text_w, text_h), baseline = cv2.getTextSize(tag, font, scale, thickness)
        # A white text knockout prevents the bubble outline crossing the glyphs.
        text_patch = np.full((text_h + baseline + 2, text_w + 2, 3), 255, dtype=np.uint8)
        cv2.putText(text_patch, tag, (1, text_h + 1), font, scale,
                    (0, 0, 0), thickness, cv2.LINE_AA)
        y0 = cy - text_patch.shape[0] // 2
        x0 = cx - text_patch.shape[1] // 2
        canvas[y0:y0 + text_patch.shape[0], x0:x0 + text_patch.shape[1]] = text_patch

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



def make_hard_pid(path: str, tags: list[str] | None = None, dpi: int = 150) -> str:
    """Create the hard-baseline P&ID at 150, 300, or 340 DPI.

    It includes rotated labels, dashed signal lines, two overlapping bubbles,
    small 2-inch pipe-size text, and a dense process/instrument arrangement.
    """
    tags = tags or ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    if dpi not in (150, 300, 340):
        raise ValueError("Hard baseline supports 150, 300, or 340 DPI")
    base_dpi = 150
    width, height = round(297 / 25.4 * base_dpi), round(210 / 25.4 * base_dpi)
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)

    # Main equipment and process piping.
    cv2.rectangle(canvas, (90, 500), (470, 850), (0, 0, 0), 2)
    cv2.putText(canvas, "V-101", (205, 680), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                (0, 0, 0), 1, cv2.LINE_AA)
    cv2.circle(canvas, (760, 690), 55, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(canvas, "P-201", (730, 695), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (0, 0, 0), 1, cv2.LINE_AA)
    cv2.line(canvas, (470, 620), (705, 620), (0, 0, 0), 2)
    cv2.line(canvas, (815, 690), (1600, 690), (0, 0, 0), 2)

    # Dashed instrument signals with short dash/gap periods.
    for y in (190, 260, 330):
        for x in range(120, 1570, 18):
            cv2.line(canvas, (x, y), (min(x + 8, 1570), y), (0, 0, 0), 1)

    # Two intentionally overlapping bubbles (centres 42 px apart, r=28).
    bubble_centres = [(260, 420), (302, 420)] + [
        (560, 420), (850, 420), (1140, 420), (1430, 420)
    ]
    for index, (cx, cy) in enumerate(bubble_centres):
        cv2.circle(canvas, (cx, cy), 28, (0, 0, 0), 2, cv2.LINE_AA)
        if index < len(tags):
            label = tags[index]
            (tw, th), base = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.38, 1)
            patch = np.full((th + base + 8, tw + 8, 3), 255, dtype=np.uint8)
            cv2.putText(patch, label, (4, th + 2), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                        (0, 0, 0), 1, cv2.LINE_AA)
            matrix = cv2.getRotationMatrix2D((patch.shape[1] / 2, patch.shape[0] / 2),
                                             12 if index % 2 == 0 else -9, 1.0)
            rotated = cv2.warpAffine(patch, matrix, (patch.shape[1], patch.shape[0]),
                                     flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
            x0, y0 = cx - rotated.shape[1] // 2, cy - rotated.shape[0] // 2
            x1, y1 = min(width, x0 + rotated.shape[1]), min(height, y0 + rotated.shape[0])
            canvas[max(0, y0):y1, max(0, x0):x1] = rotated[
                max(0, -y0):max(0, -y0) + y1 - max(0, y0),
                max(0, -x0):max(0, -x0) + x1 - max(0, x0)
            ]

    # Small pipe-size annotation and a rotated line-number callout.
    cv2.putText(canvas, '2"', (920, 735), cv2.FONT_HERSHEY_SIMPLEX, 0.32,
                (0, 0, 0), 1, cv2.LINE_AA)
    label = "100-P-1201-A1B"
    patch = np.full((45, 250, 3), 255, dtype=np.uint8)
    cv2.putText(patch, label, (4, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (0, 0, 0), 1, cv2.LINE_AA)
    matrix = cv2.getRotationMatrix2D((125, 22), -13, 1.0)
    rotated = cv2.warpAffine(patch, matrix, (250, 45), borderValue=(255, 255, 255))
    canvas[900:945, 100:350] = rotated

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if dpi != base_dpi:
        scale = dpi / base_dpi
        canvas = cv2.resize(
            canvas, (round(width * scale), round(height * scale)),
            interpolation=cv2.INTER_CUBIC,
        )
    page_width, page_height = 297 / 25.4 * 72, 210 / 25.4 * 72
    doc = fitz.open()
    page = doc.new_page(width=page_width, height=page_height)
    ok, encoded = cv2.imencode(".png", canvas)
    if not ok:
        raise RuntimeError("Could not encode hard synthetic P&ID")
    page.insert_image(page.rect, stream=encoded.tobytes())
    doc.save(str(out), deflate=True)
    doc.close()
    truth_path = out.with_name(f"{out.stem}_truth.json")
    truth_path.write_text(
        json.dumps({"expected_tags": tags}, indent=2), encoding="utf-8"
    )
    return str(out)
