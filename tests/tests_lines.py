"""Synthetic tests for solid and dashed line classification."""

import cv2
import numpy as np

from core.lines import classify_lines


def test_classifies_solid_and_dashed_lines():
    image = np.full((200, 400), 255, dtype=np.uint8)
    cv2.line(image, (20, 40), (220, 40), 0, 1)
    for start_x in range(20, 220, 20):
        cv2.line(image, (start_x, 100), (start_x + 9, 100), 0, 1)

    # The classifier expects a binary ink mask where 255 means ink.
    bw = cv2.bitwise_not(image)

    classified = classify_lines(
        bw,
        [(20, 40, 220, 40), (20, 100, 220, 100)],
        dpi=300,
    )

    assert classified[0]["kind"] == "solid"
    assert classified[1]["kind"] == "dashed"
