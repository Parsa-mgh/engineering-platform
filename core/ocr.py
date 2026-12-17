"""OCR backends and ISA tag extraction."""
from __future__ import annotations

from typing import List, Optional, Tuple
import shlex

import cv2
import numpy as np

from .config import DEFAULT, Config
from .isa import ISA_FIRST, ISA_TYPE, TAG_RE, TagRecord


class OcrEngine:
    def __init__(self, mode: str = "auto", cfg: Config = DEFAULT) -> None:
        """Initialize the first available requested OCR backend."""
        self.mode = mode
        self.cfg = cfg
        self.backend = None
        if mode in ("auto", "tesseract"):
            try:
                import pytesseract  # noqa
                self.backend = "tesseract"
            except Exception:
                pass
        if self.backend is None and mode in ("auto", "rapid"):
            try:
                from rapidocr_onnxruntime import RapidOCR  # noqa
                self._rapid = RapidOCR()
                self.backend = "rapid"
            except Exception:
                pass
        if self.backend is None:
            raise RuntimeError("هیچ موتور OCR فعالی پیدا نشد. tesseract یا rapidocr را نصب کن.")

    def read(self, crop: np.ndarray, psm: Optional[int] = None, whitelist: Optional[str] = None, preserve_spaces: bool = False) -> Tuple[str, float]:
        """Return recognized text and a backend confidence estimate."""
        if crop.size == 0:
            return "", 0.0
        crop = cv2.copyMakeBorder(crop, 12, 12, 12, 12,
                                  cv2.BORDER_CONSTANT, value=255)
        if self.backend == "tesseract":
            import pytesseract
            selected_psm = self.cfg.ocr_psm if psm is None else psm
            selected_whitelist = self.cfg.ocr_whitelist if whitelist is None else whitelist
            config = f"--psm {selected_psm} -c {shlex.quote('tessedit_char_whitelist=' + selected_whitelist)}"
            txt = pytesseract.image_to_string(crop, config=config).strip()
            return (txt if preserve_spaces else txt.replace(" ", "")), 0.75 if txt else 0.0
        res, _ = self._rapid(crop)
        if not res:
            return "", 0.0
        best = max(res, key=lambda r: r[2])
        recognized = best[1].upper()
        return (recognized if preserve_spaces else recognized.replace(" ", "")), float(best[2])


def parse_tag(raw: str) -> Optional[dict]:
    """Parse an ISA-style instrument tag into normalized attributes."""
    tag = raw.upper().replace(" ", "").strip("-")
    match = TAG_RE.match(tag)
    if not match:
        return None
    letters = match.group("letters")
    first = letters[0]
    rest = letters[1:]
    instrument_type, io_type, signal = "Unknown", "Unknown", "-"
    if rest:
        key = rest[0] if rest[0] in ISA_TYPE else rest[-1]
        instrument_type, io_type, signal = ISA_TYPE.get(
            key, ("Instrument", "Unknown", "-")
        )
    return {
        "tag": tag,
        "variable": ISA_FIRST.get(first, "Unknown"),
        "instrument_type": instrument_type,
        "io_type": io_type,
        "signal": signal,
    }


def extract_tags(
    gray: np.ndarray,
    bubbles: List[Tuple[int, int, int]],
    ocr: OcrEngine,
    page: int,
    cfg: Config = DEFAULT,
) -> List[TagRecord]:
    """Read and parse tag text from configured windows around detected bubbles."""
    records = []
    height, width = gray.shape[:2]
    for x, y, radius in bubbles:
        half_w = int(radius * cfg.ocr_window_w_factor / 2)
        half_h = int(radius * cfg.ocr_window_h_factor / 2)
        crop = gray[
            max(0, y - half_h):min(height, y + half_h),
            max(0, x - half_w):min(width, x + half_w),
        ]
        txt, confidence = ocr.read(crop)
        parsed = parse_tag(txt)
        if not parsed:
            continue
        records.append(TagRecord(
            page=page, cx=float(x), cy=float(y), radius=float(radius),
            confidence=confidence, **parsed,
        ))
    return records
