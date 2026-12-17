"""Evidence-oriented P&ID diagnostic report; does not alter detection thresholds."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import fitz
import numpy as np

from core.bubbles import detect_bubbles
from core.config import DEFAULT
from core.loader import load_page_images
from core.ocr import OcrEngine, parse_tag
from core.preprocess import preprocess
from core.vector_text import extract_vector_text


def _raw_spans(pdf_path: str, page_index: int, dpi: int) -> list[dict]:
    scale = dpi / 72.0
    rows = []
    with fitz.open(pdf_path) as document:
        page = document[page_index]
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = str(span.get("text", "")).strip()
                    if not text:
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    rows.append({
                        "text": text,
                        "bbox": [round(v * scale, 2) for v in (x0, y0, x1, y1)],
                        "font_size": round(float(span.get("size", 0.0)) * scale, 2),
                    })
    return rows


def _raw_ocr(engine: OcrEngine, crop: np.ndarray, psm: int) -> str:
    if crop.size == 0:
        return ""
    padded = cv2.copyMakeBorder(
        crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255
    )
    if engine.backend == "tesseract":
        import pytesseract
        # Deliberately omit tessedit_char_whitelist: this is pre-whitelist evidence.
        return pytesseract.image_to_string(
            padded, config=f"--psm {psm}"
        ).strip()
    results, _ = engine._rapid(padded)
    if not results:
        return ""
    return str(max(results, key=lambda row: row[2])[1]).strip()


def diagnose(pdf_path: str, page_number: int = 1, out_dir: str = "out/diag",
             dpi: int = 300, ocr_mode: str = "auto") -> dict:
    pages = load_page_images(pdf_path, dpi)
    selected = next((item for item in pages if item[0] == page_number), None)
    if selected is None:
        raise ValueError(f"Page {page_number} does not exist in {pdf_path}")

    page_no, image, is_raster = selected
    vector = extract_vector_text(pdf_path, page_index=page_no - 1, dpi=dpi)
    spans = _raw_spans(pdf_path, page_no - 1, dpi)
    span_count = len(spans)
    if vector is None:
        path, reason = "ocr", (
            f"extract_vector_text returned None; raw non-empty span count={span_count} "
            f"(requires at least 5)"
        )
    else:
        path, reason = "vector", (
            f"extract_vector_text returned {len(vector['spans'])} spans "
            f"(threshold is 5)"
        )

    gray, bw, angle = preprocess(image, dpi)
    bubbles = detect_bubbles(bw, DEFAULT.__class__(dpi=dpi))
    engine = OcrEngine(ocr_mode, cfg=DEFAULT.__class__(dpi=dpi))

    bubble_rows = []
    for x, y, radius in bubbles[:10]:
        half_w = int(radius * engine.cfg.ocr_window_w_factor / 2)
        half_h = int(radius * engine.cfg.ocr_window_h_factor / 2)
        x1, x2 = max(0, x - half_w), min(gray.shape[1], x + half_w)
        y1, y2 = max(0, y - half_h), min(gray.shape[0], y + half_h)
        crop = gray[y1:y2, x1:x2]
        raw_ocr = _raw_ocr(engine, crop, engine.cfg.ocr_psm)
        vector_hits = []
        for span in spans:
            sx1, sy1, sx2, sy2 = span["bbox"]
            cx, cy = (sx1 + sx2) / 2, (sy1 + sy2) / 2
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                vector_hits.append(span["text"])
        selected_text = " ".join(vector_hits).strip() if path == "vector" else raw_ocr
        parsed = parse_tag(selected_text) if selected_text else None
        bubble_rows.append({
            "center": [x, y], "radius": radius,
            "window": [x1, y1, x2, y2],
            "raw_ocr": raw_ocr,
            "vector_text": vector_hits,
            "selected_raw_text": selected_text,
            "regex_pass": parsed is not None,
        })

    # Also inspect all bubbles for text/regex totals, not only the first ten.
    all_rows = []
    for x, y, radius in bubbles:
        half_w = int(radius * engine.cfg.ocr_window_w_factor / 2)
        half_h = int(radius * engine.cfg.ocr_window_h_factor / 2)
        x1, x2 = max(0, x - half_w), min(gray.shape[1], x + half_w)
        y1, y2 = max(0, y - half_h), min(gray.shape[0], y + half_h)
        raw_ocr = _raw_ocr(engine, gray[y1:y2, x1:x2], engine.cfg.ocr_psm)
        vector_hits = []
        for span in spans:
            sx1, sy1, sx2, sy2 = span["bbox"]
            cx, cy = (sx1 + sx2) / 2, (sy1 + sy2) / 2
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                vector_hits.append(span["text"])
        selected_text = " ".join(vector_hits).strip() if path == "vector" else raw_ocr
        if selected_text:
            all_rows.append({
                "center": [x, y], "text": selected_text,
                "regex_pass": parse_tag(selected_text) is not None,
            })

    failures = [row["text"] for row in all_rows if not row["regex_pass"]]
    result = {
        "pdf": pdf_path, "page": page_no, "dpi": dpi, "is_raster": is_raster,
        "deskew_degrees": round(angle, 3), "chosen_path": path,
        "path_reason": reason, "extract_vector_text_span_count": (
            len(vector["spans"]) if vector is not None else None
        ), "raw_span_count": span_count, "raw_spans": spans[:30],
        "bubbles": [{"center": [x, y], "radius": radius} for x, y, radius in bubbles[:30]],
        "first_10_bubble_windows": bubble_rows,
        "bubble_count_with_any_text": len(all_rows),
        "bubble_count_failed_regex": len(failures),
        "regex_failure_examples": failures[:3],
    }

    lines = [
        f"PDF: {pdf_path}", f"Page: {page_no} | DPI: {dpi} | raster page: {is_raster}",
        f"Deskew: {angle:.3f} degrees",
        f"Chosen path: {path} | Why: {reason}",
        "", "FIRST 30 RAW SPANS (bbox and font size in rendered pixels):",
    ]
    for i, span in enumerate(result["raw_spans"], 1):
        lines.append(
            f"{i:02d}. text={span['text']!r} bbox={span['bbox']} "
            f"font_size={span['font_size']}"
        )
    lines += ["", "FIRST 30 DETECTED BUBBLES (center, radius):"]
    lines.extend(
        f"{i:02d}. center={row['center']} radius={row['radius']}"
        for i, row in enumerate(result["bubbles"], 1)
    )
    lines += ["", "RAW TEXT IN FIRST 10 BUBBLE OCR WINDOWS (before whitelist/regex):"]
    for i, row in enumerate(bubble_rows, 1):
        lines.append(
            f"{i:02d}. center={row['center']} radius={row['radius']} "
            f"raw_ocr={row['raw_ocr']!r} vector_text={row['vector_text']!r} "
            f"selected={row['selected_raw_text']!r} regex_pass={row['regex_pass']}"
        )
    lines += [
        "", f"Bubbles with any text: {len(all_rows)} / {len(bubbles)}",
        f"Bubbles failing tag regex: {len(failures)}",
        f"Three failing examples: {failures[:3]!r}",
    ]
    output = "\n".join(lines) + "\n"
    print(output, end="")
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "diagnose.txt").write_text(output, encoding="utf-8")
    (destination / "diagnose.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnose vector/OCR P&ID tag extraction")
    parser.add_argument("pdf")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--out", default="out/diag")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--ocr", choices=["auto", "tesseract", "rapid"], default="auto")
    args = parser.parse_args(argv)
    diagnose(args.pdf, args.page, args.out, args.dpi, args.ocr)


if __name__ == "__main__":
    main()
