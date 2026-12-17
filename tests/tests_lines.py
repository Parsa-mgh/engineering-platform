"""Synthetic tests for solid and dashed line classification."""

import cv2
import numpy as np

from core.lines import classify_lines


def test_classifies_solid_and_dashed_lines():
    bw = np.full((200, 400), 255, dtype=np.uint8)

    # OpenCV draws ink as zero in the white-background binary image.
    cv2.line(bw, (20, 40), (220, 40), 0, 1)
    for start_x in range(20, 220, 20):
        cv2.line(bw, (start_x, 100), (start_x + 9, 100), 0, 1)

    classified = classify_lines(
        bw,
        [(20, 40, 220, 40), (20, 100, 220, 100)],
        dpi=300,
    )

    assert classified[0]["kind"] == "solid"
    assert classified[1]["kind"] == "dashed"
