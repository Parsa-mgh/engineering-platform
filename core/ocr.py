"""OCR backends and ISA tag extraction."""
from __future__ import annotations
from typing import List, Optional, Tuple
import cv2
import numpy as np
from .isa import ISA_FIRST, ISA_TYPE, TAG_RE, TagRecord

class OcrEngine:
    def __init__(self, mode: str = "auto") -> None:
        """Initialize the first available requested OCR backend."""
        self.mode = mode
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

    def read(self, crop: np.ndarray) -> Tuple[str, float]:
        """Return recognized text and a backend confidence estimate."""
        if crop.size == 0:
            return "", 0.0
        crop = cv2.copyMakeBorder(crop, 12, 12, 12, 12,
                                  cv2.BORDER_CONSTANT, value=255)
        if self.backend == "tesseract":
            import pytesseract
            txt = pytesseract.image_to_string(
                crop, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/"
            ).strip()
            return txt.replace(" ", ""), 0.75 if txt else 0.0
        res, _ = self._rapid(crop)
        if not res:
            return "", 0.0
        best = max(res, key=lambda r: r[2])
        return best[1].replace(" ", "").upper(), float(best[2])


def parse_tag(raw: str) -> Optional[dict]:
    """Parse an ISA-style instrument tag into normalized attributes."""
    t = raw.upper().replace(" ", "").strip("-")
    m = TAG_RE.match(t)
    if not m:
        return None
    letters = m.group("letters")
    first = letters[0]
    rest = letters[1:]
    itype, io, sig = "Unknown", "Unknown", "-"
    if rest:
        key = rest[0] if rest[0] in ISA_TYPE else rest[-1]
        itype, io, sig = ISA_TYPE.get(key, ("Instrument", "Unknown", "-"))
    return {
        "tag": t,
        "variable": ISA_FIRST.get(first, "Unknown"),
        "instrument_type": itype,
        "io_type": io,
        "signal": sig,
    }


def extract_tags(gray: np.ndarray, bubbles: List[Tuple[int, int, int]], ocr: OcrEngine, page: int) -> List[TagRecord]:
    """Read and parse tag text from detected instrument bubbles."""
    records = []
    for (x, y, r) in bubbles:
        pad = int(r * 0.15)
        crop = gray[max(0, y - r + pad): y + r - pad, max(0, x - r + pad): x + r - pad]
        txt, conf = ocr.read(crop)
        parsed = parse_tag(txt)
        if not parsed:
            continue
        records.append(TagRecord(
            page=page, cx=float(x), cy=float(y), radius=float(r),
            confidence=conf, **parsed,
        ))
    return records
