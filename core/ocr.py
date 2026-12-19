"""OCR backends and ISA tag extraction."""
from __future__ import annotations

from typing import List, Optional, Tuple
import shlex

import cv2
import numpy as np

from .config import DEFAULT, Config, scaled
from .isa import ISA_FIRST, ISA_TYPE, TAG_RE, TagRecord


class OcrEngine:
    def __init__(self, mode: str = "auto", cfg: Config = DEFAULT) -> None:
        """Initialize the first available requested OCR backend."""
        self.mode = mode
        self.cfg = cfg
        self.backend = None
        self.diagnostic_reads = []
        self.last_read_input = None
        self.last_read_details = None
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

    def read(self, crop: np.ndarray, psm: Optional[int] = None, whitelist: Optional[str] = None, preserve_spaces: bool = False, add_padding: bool = True) -> Tuple[str, float]:
        """Return recognized text and a backend confidence estimate."""
        if crop.size == 0:
            return "", 0.0
        if add_padding:
            pad = max(1, int(round(crop.shape[0] * self.cfg.ocr_padding_factor)))
            crop = cv2.copyMakeBorder(
                crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255
            )
        from PIL import Image
        pil_image = Image.fromarray(crop)
        height, width = crop.shape[:2]
        gray = crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        details = {
            "ocr_input_size": [int(width), int(height)],
            "ocr_input_mode": pil_image.mode,
            "ocr_input_mean": float(np.mean(gray)),
            "ocr_input_min": int(np.min(gray)),
            "ocr_input_max": int(np.max(gray)),
            "ocr_input_nonwhite_ratio": float(np.mean(gray < 127.5)),
            "ocr_psm": self.cfg.ocr_psm if psm is None and self.backend == "tesseract" else psm,
            "ocr_lang": "eng" if self.backend == "tesseract" else "engine-default",
            "ocr_returned_empty": False,
            "ocr_error": None,
        }
        self.last_read_input = crop.copy()
        try:
            if self.backend == "tesseract":
                import pytesseract
                selected_psm = self.cfg.ocr_psm if psm is None else psm
                selected_whitelist = self.cfg.ocr_whitelist if whitelist is None else whitelist
                config = f"--psm {selected_psm} -c {shlex.quote('tessedit_char_whitelist=' + selected_whitelist)}"
                txt = pytesseract.image_to_string(crop, lang="eng", config=config).strip()
                output = (txt if preserve_spaces else txt.replace(" ", "")), 0.75 if txt else 0.0
            else:
                res, _ = self._rapid(crop)
                if not res:
                    output = ("", 0.0)
                else:
                    best = max(res, key=lambda r: r[2])
                    recognized = best[1].upper()
                    output = (recognized if preserve_spaces else recognized.replace(" ", "")), float(best[2])
            details["ocr_returned_empty"] = not bool(output[0].strip())
            return output
        except Exception as exc:
            stderr = getattr(exc, "stderr", None)
            details["ocr_error"] = stderr.decode(errors="replace") if isinstance(stderr, bytes) else (stderr if stderr is not None else f"{type(exc).__name__}: {exc}")
            raise
        finally:
            self.last_read_details = details
            self.diagnostic_reads.append(dict(details))

    def prepare_tag_crop(self, crop: np.ndarray) -> tuple[list[tuple[str, np.ndarray]], float]:
        """Upscale a tag crop to a DPI-scaled minimum height and add Otsu variant."""
        if crop.size == 0:
            return [], 1.0
        # Add whitespace at native resolution first, then upscale the complete
        # padded crop. The scale factor is based on glyph/crop height, not the
        # padded height, so padding does not suppress the existing enlargement.
        pad = max(1, int(round(crop.shape[0] * self.cfg.ocr_padding_factor)))
        padded = cv2.copyMakeBorder(
            crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255
        )
        target_height = max(1, int(round(scaled(self.cfg, self.cfg.ocr_min_crop_height_px))))
        factor = max(1.0, target_height / float(crop.shape[0]))
        if factor > 1.0:
            enlarged = cv2.resize(
                padded, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC
            )
        else:
            enlarged = padded
        variants = [("upscaled_raw", enlarged)]
        if self.cfg.ocr_try_otsu_variant:
            gray = enlarged if enlarged.ndim == 2 else cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
            _threshold, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
            )
            variants.append(("upscaled_otsu", binary))
        if factor > 1.0 and self.cfg.ocr_try_original_fallback:
            variants.append(("original_fallback", padded))
        return variants, factor

    @staticmethod
    def _rotate_upscaled(crop: np.ndarray, angle: int) -> np.ndarray:
        """Rotate an already padded/upscaled crop, preserving the full canvas."""
        from PIL import Image

        image = Image.fromarray(crop)
        rotated = image.rotate(
            angle,
            resample=Image.Resampling.BICUBIC,
            expand=True,
            fillcolor=255,
        )
        return np.asarray(rotated)

    def read_tag(
        self, crop: np.ndarray, psm: Optional[int] = None
    ) -> tuple[str, float, Optional[dict], str]:
        """Try raw upscaled rotations, Otsu, then native fallback in that order."""
        variants, _factor = self.prepare_tag_crop(crop)
        best_text, best_confidence, best_variant = "", 0.0, ""
        first_valid = None
        zero_degree_result = None

        for variant_name, variant in variants:
            if variant_name == "upscaled_raw":
                # Keep the original raw path first, but sweep only its padded,
                # upscaled image. The first parseable angle wins.
                angles = self.cfg.ocr_rotation_angles_deg
                if len(angles) > 11:
                    raise ValueError("OCR rotation sweep is bounded to 11 attempts")
                for angle in angles:
                    candidate_image = (
                        variant if angle == 0 else self._rotate_upscaled(variant, angle)
                    )
                    text, confidence = self.read(
                        candidate_image, psm=psm, add_padding=False
                    )
                    candidate_variant = f"upscaled_raw_rot_{angle:+d}deg"
                    if angle == 0:
                        zero_degree_result = (text, confidence, candidate_variant)
                    if text and (not best_text or len(text) > len(best_text)):
                        best_text, best_confidence, best_variant = (
                            text, confidence, candidate_variant
                        )
                    parsed = parse_tag(text)
                    if parsed is not None:
                        first_valid = (text, confidence, parsed, candidate_variant)
                        break
                # If no angle parsed, preserve the unrotated OCR result as the
                # raw-path candidate while allowing the existing Otsu path.
                if first_valid is None and zero_degree_result is not None:
                    best_text, best_confidence, best_variant = zero_degree_result
                continue

            # Preserve the old validation order: Otsu only after all raw
            # rotations fail, and native fallback after enlarged variants.
            if first_valid is not None and variant_name == "upscaled_otsu":
                continue
            text, confidence = self.read(variant, psm=psm, add_padding=False)
            if text and (not best_text or len(text) > len(best_text)):
                best_text, best_confidence, best_variant = text, confidence, variant_name
            parsed = parse_tag(text)
            if parsed is None:
                continue
            candidate = (text, confidence, parsed, variant_name)
            if variant_name == "original_fallback":
                if first_valid is not None and first_valid[2]["tag"] != parsed["tag"]:
                    return candidate
                return first_valid or candidate
            if first_valid is None:
                first_valid = candidate

        return first_valid or (best_text, best_confidence, None, best_variant)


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
        txt, confidence, parsed, _variant = ocr.read_tag(crop)
        if not parsed:
            continue
        records.append(TagRecord(
            page=page, cx=float(x), cy=float(y), radius=float(radius),
            confidence=confidence, **parsed,
        ))
    return records
