"""Revision overlay rendering for old and new P&ID page images."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def render_overlay(
    old_page_png: bytes,
    new_page_png: bytes,
    old_boxes: list[dict],
    new_boxes: list[dict],
    out_path: str,
) -> str:
    """Blend two page images and annotate added, removed, and modified tags."""
    old_data = np.frombuffer(old_page_png or b"", dtype=np.uint8)
    new_data = np.frombuffer(new_page_png or b"", dtype=np.uint8)
    old_gray = cv2.imdecode(old_data, cv2.IMREAD_GRAYSCALE)
    new_gray = cv2.imdecode(new_data, cv2.IMREAD_GRAYSCALE)

    if old_gray is None:
        raise ValueError("Old page image is missing or cannot be decoded as PNG.")
    if new_gray is None:
        raise ValueError("New page image is missing or cannot be decoded as PNG.")

    old_h, old_w = old_gray.shape[:2]
    new_h, new_w = new_gray.shape[:2]
    resize_x, resize_y = old_w / new_w, old_h / new_h
    if new_gray.shape[:2] != (old_h, old_w):
        new_gray = cv2.resize(new_gray, (old_w, old_h), interpolation=cv2.INTER_AREA)
        new_boxes = [
            {**box, "bbox": [
                box["bbox"][0] * resize_x, box["bbox"][1] * resize_y,
                box["bbox"][2] * resize_x, box["bbox"][3] * resize_y,
            ]}
            for box in new_boxes
        ]

    blended = cv2.addWeighted(old_gray, 0.5, new_gray, 0.5, 0)
    canvas = cv2.cvtColor(blended, cv2.COLOR_GRAY2BGR)

    old_by_tag = {str(box["tag"]): box for box in old_boxes}
    new_by_tag = {str(box["tag"]): box for box in new_boxes}

    def draw(box: dict, color: tuple[int, int, int]) -> None:
        x1, y1, x2, y2 = (int(round(value)) for value in box["bbox"])
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            canvas, str(box["tag"]), (x1, max(12, y1 - 5)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA,
        )

    for tag, box in old_by_tag.items():
        if tag not in new_by_tag:
            draw(box, (0, 0, 255))
        elif (
            box.get("status") == "modified"
            or new_by_tag[tag].get("status") == "modified"
            or box["bbox"] != new_by_tag[tag]["bbox"]
        ):
            draw(box, (0, 165, 255))
            draw(new_by_tag[tag], (0, 165, 255))

    for tag, box in new_by_tag.items():
        if tag not in old_by_tag:
            draw(box, (0, 200, 0))

    destination = str(out_path)
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(destination, canvas):
        raise OSError(f"Could not write overlay image to: {destination}")
    return destination
