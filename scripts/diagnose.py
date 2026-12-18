"""Evidence-oriented P&ID diagnostic report; does not alter detection thresholds."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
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


def _ink_height(crop: np.ndarray) -> int:
    """Height of the tallest contiguous row-run containing dark ink."""
    if crop.size == 0:
        return 0
    gray = crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _threshold, ink = cv2.threshold(
        gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU
    )
    rows = np.flatnonzero(np.any(ink > 0, axis=1))
    if rows.size == 0:
        return 0
    breaks = np.where(np.diff(rows) > 1)[0]
    starts = np.r_[0, breaks + 1]
    ends = np.r_[breaks, rows.size - 1]
    return int(max(rows[end] - rows[start] + 1 for start, end in zip(starts, ends)))


def _central_ink_crop(crop: np.ndarray, radius: int, crop_left: int, center_x: int) -> np.ndarray:
    """Keep only columns satisfying |x-center_x| < 0.6*r."""
    left = max(0, int(np.floor(center_x - 0.6 * radius)) - crop_left)
    right = min(crop.shape[1], int(np.ceil(center_x + 0.6 * radius)) - crop_left)
    return crop[:, left:right]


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


def _raw_ocr(engine: OcrEngine, padded_crop: np.ndarray, psm: int) -> str:
    """OCR the actual padded/upscaled grayscale input before whitelist."""
    if padded_crop.size == 0:
        return ""
    if engine.backend == "tesseract":
        import pytesseract
        return pytesseract.image_to_string(padded_crop, config=f"--psm {psm}").strip()
    results, _ = engine._rapid(padded_crop)
    if not results:
        return ""
    return str(max(results, key=lambda row: row[2])[1]).strip()


def _whitelist_ocr(engine: OcrEngine, crop: np.ndarray) -> str:
    if crop.size == 0:
        return ""
    text, _confidence = engine.read(crop)
    return text


def _whitelist_class(raw: str, whitelist_output: str) -> str:
    """Compare actual unfiltered and whitelist OCR parses, not character guesses."""
    if not raw and not whitelist_output:
        return "empty"
    if parse_tag(whitelist_output) is not None:
        return "pass"
    if parse_tag(raw) is not None:
        return "whitelist_only"
    return "regex"


def diagnose(pdf_path: str, page_number: int = 1, out_dir: str = "out/diag",
             dpi: int = 300, ocr_mode: str = "auto", psm: int | None = None,
             window_w_factor: float | None = None,
             window_h_factor: float | None = None,
             upscale_factor: float = 1.0, compare_psm: bool = False,
             save_crops_dir: str | None = None) -> dict:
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
            f"extract_vector_text returned {len(vector['spans'])} spans (threshold is 5)"
        )

    gray, bw, angle = preprocess(image, dpi)
    cfg = replace(
        DEFAULT, dpi=dpi,
        **({"ocr_psm": psm} if psm is not None else {}),
        **({"ocr_window_w_factor": window_w_factor} if window_w_factor is not None else {}),
        **({"ocr_window_h_factor": window_h_factor} if window_h_factor is not None else {}),
    )
    if vector is not None:
        _raw_gray, raw_bw, _raw_angle = preprocess(image, dpi, deskew_enabled=False)
        bubbles = detect_bubbles(raw_bw, cfg)
        vector = extract_vector_text(
            pdf_path, page_index=page_no - 1, dpi=dpi, bubble_boxes=bubbles or None
        )
    else:
        bubbles = detect_bubbles(bw, cfg)
    engine = OcrEngine(ocr_mode, cfg=cfg)

    rows = []
    crops_destination = Path(save_crops_dir) if save_crops_dir else None
    if crops_destination is not None:
        crops_destination.mkdir(parents=True, exist_ok=True)
    sample_label = "hard" if "hard" in Path(pdf_path).stem.lower() else Path(pdf_path).stem.lower()
    psm_valid_counts = {7: 0, 8: 0, 10: 0}
    whitelist_counts = {
        "empty": 0, "pass": 0, "whitelist_only": 0, "regex": 0,
    }
    for index, (x, y, radius) in enumerate(bubbles):
        half_w = int(radius * engine.cfg.ocr_window_w_factor / 2)
        half_h = int(radius * engine.cfg.ocr_window_h_factor / 2)
        x1, x2 = max(0, x - half_w), min(gray.shape[1], x + half_w)
        y1, y2 = max(0, y - half_h), min(gray.shape[0], y + half_h)
        crop = gray[y1:y2, x1:x2]
        if upscale_factor != 1.0 and crop.size:
            crop = cv2.resize(
                crop, None, fx=upscale_factor, fy=upscale_factor,
                interpolation=cv2.INTER_CUBIC,
            )
        raw_crop_size = [int(crop.shape[1]), int(crop.shape[0])]
        glyph_height_full_crop_px = _ink_height(crop)
        central_crop = _central_ink_crop(crop, radius, x1, x)
        glyph_height_central_px = _ink_height(central_crop)
        native_pad = max(1, int(round(crop.shape[0] * engine.cfg.ocr_padding_factor))) if crop.size else 0
        padded_crop_size = (
            [int(crop.shape[1] + 2 * native_pad), int(crop.shape[0] + 2 * native_pad)]
            if crop.size else [0, 0]
        )
        variants, pipeline_scale = engine.prepare_tag_crop(crop) if path == "ocr" else ([], 1.0)
        padded_crop = variants[0][1] if variants else crop
        effective_glyph_height = round(glyph_height_central_px * pipeline_scale, 2)
        if crops_destination is not None and crop.size:
            # Save the exact first padded/upscaled pipeline variant when available.
            # For vector-path pages, prepare the same diagnostic crop only on request.
            save_variants = variants or engine.prepare_tag_crop(crop)[0]
            if save_variants:
                save_variant = save_variants[0][1]
                filename = (
                    f"{sample_label}_b{index + 1:02d}_r{radius}_"
                    f"glyph{glyph_height_central_px}_eff{effective_glyph_height:.1f}.png"
                )
                if not cv2.imwrite(str(crops_destination / filename), save_variant):
                    raise OSError(f"Could not write diagnostic crop: {crops_destination / filename}")
        raw_ocr = _raw_ocr(engine, padded_crop, engine.cfg.ocr_psm) if path == "ocr" else ""
        whitelist_ocr = _whitelist_ocr(engine, crop) if path == "ocr" else ""
        pipeline_text, _pipeline_conf, pipeline_parsed, pipeline_variant = (
            engine.read_tag(crop) if path == "ocr" else ("", 0.0, None, "")
        )
        if path == "ocr" and compare_psm:
            for candidate_psm in (7, 8, 10):
                _candidate_text, _candidate_conf, candidate_parsed, _candidate_variant = (
                    engine.read_tag(crop, psm=candidate_psm)
                )
                if candidate_parsed is not None:
                    psm_valid_counts[candidate_psm] += 1
        vector_hits = []
        for span in spans:
            sx1, sy1, sx2, sy2 = span["bbox"]
            cx, cy = (sx1 + sx2) / 2, (sy1 + sy2) / 2
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                vector_hits.append(span["text"])
        selected_text = " ".join(vector_hits).strip() if path == "vector" else raw_ocr
        parsed = parse_tag(selected_text) if selected_text else None
        category = _whitelist_class(raw_ocr, whitelist_ocr) if path == "ocr" else "not_applicable"
        if path == "ocr":
            whitelist_counts[category] += 1
        rows.append({
            "index": index + 1,
            "center": [x, y], "radius": radius,
            "bubble_bbox": [x-radius, y-radius, x+radius, y+radius],
            "window_bbox": [x1, y1, x2, y2],
            "window_size": [x2-x1, y2-y1],
            "raw_crop_size": raw_crop_size,
            "padded_crop_size": padded_crop_size,
            "glyph_height_full_crop_px": glyph_height_full_crop_px,
            "glyph_height_central_px": glyph_height_central_px,
            "effective_glyph_height_px": effective_glyph_height,
            "raw_tesseract_input_size": [int(padded_crop.shape[1]), int(padded_crop.shape[0])],
            "pipeline_upscale_factor": round(pipeline_scale, 3),
            "pipeline_upscaled_size": (
                [int(variants[0][1].shape[1]), int(variants[0][1].shape[0])] if variants else []
            ),
            "pipeline_tesseract_input_size": (
                [int(variants[0][1].shape[1]), int(variants[0][1].shape[0])]
                if variants else []
            ),
            "pipeline_variant": pipeline_variant,
            "pipeline_rotation_degrees": (
                int(pipeline_variant.rsplit("_", 1)[-1].replace("deg", ""))
                if "_rot_" in pipeline_variant else 0 if pipeline_variant in ("upscaled_otsu", "original_fallback") else None
            ),
            "pipeline_ocr": pipeline_text,
            "pipeline_regex_pass": pipeline_parsed is not None,
            "window_center_offset": [round((x1+x2)/2-x, 2), round((y1+y2)/2-y, 2)],
            "raw_ocr": raw_ocr, "whitelist_ocr": whitelist_ocr,
            "whitelist_class": category,
            "vector_text": vector_hits,
            "selected_raw_text": selected_text,
            "regex_pass": parsed is not None,
        })

    text_rows = [row for row in rows if row["raw_ocr"]] if path == "ocr" else [
        row for row in rows if row["selected_raw_text"]
    ]
    failures = [row["selected_raw_text"] for row in text_rows if not row["regex_pass"]]
    dt650_context = []
    if vector is not None:
        for tag in vector["tags"]:
            if tag["tag"] != "DT650":
                continue
            tx, ty = tag["cx"], tag["cy"]
            nearest = sorted(
                spans,
                key=lambda span: (
                    ((span["bbox"][0] + span["bbox"][2]) / 2 - tx) ** 2
                    + ((span["bbox"][1] + span["bbox"][3]) / 2 - ty) ** 2
                ),
            )[:8]
            dt650_context.append({
                "tag_bbox": [round(v, 2) for v in tag["bbox"]],
                "nearest_spans": [
                    {
                        "text": span["text"], "bbox": span["bbox"],
                        "center_distance": round(
                            (((span["bbox"][0] + span["bbox"][2]) / 2 - tx) ** 2
                             + ((span["bbox"][1] + span["bbox"][3]) / 2 - ty) ** 2) ** 0.5,
                            2,
                        ),
                    }
                    for span in nearest
                ],
            })

    result = {
        "pdf": pdf_path, "page": page_no, "dpi": dpi, "is_raster": is_raster,
        "deskew_degrees": round(angle, 3), "chosen_path": path,
        "path_reason": reason, "extract_vector_text_span_count": (
            len(vector["spans"]) if vector is not None else None
        ),
        "vector_tag_count": len(vector["tags"]) if vector is not None else None,
        "raw_span_count": span_count, "raw_spans": spans[:30],
        "bubbles": [{
            "center": row["center"], "radius": row["radius"],
            "bubble_bbox": row["bubble_bbox"],
        } for row in rows[:30]],
        "first_10_bubble_windows": rows[:10],
        "first_20_bubble_windows": rows[:20],
        "psm_valid_tag_counts": psm_valid_counts,
        "dt650_context": dt650_context,
        "bubble_count": len(bubbles),
        "bubble_count_with_any_text": len(text_rows),
        "bubble_count_failed_regex": len(failures),
        "raw_regex_failures": sum(
            bool(row["raw_ocr"]) and parse_tag(row["raw_ocr"]) is None
            for row in rows
        ),
        "whitelist_regex_failures": sum(
            bool(row["whitelist_ocr"]) and parse_tag(row["whitelist_ocr"]) is None
            for row in rows
        ),
        "whitelist_class_counts": whitelist_counts,
        "regex_failure_examples": failures[:3],
    }

    lines = [
        f"PDF: {pdf_path}", f"Page: {page_no} | DPI: {dpi} | raster page: {is_raster}",
        f"Deskew: {angle:.3f} degrees",
        f"OCR settings: psm={cfg.ocr_psm}, window_w_factor={cfg.ocr_window_w_factor}, "
        f"window_h_factor={cfg.ocr_window_h_factor}, upscale_factor={upscale_factor}",
        f"Chosen path: {path} | Why: {reason}",
        f"Vector tags parsed: {result['vector_tag_count']}",
        "", "FIRST 30 RAW SPANS (bbox and font size in rendered pixels):",
    ]
    for i, span in enumerate(result["raw_spans"], 1):
        lines.append(
            f"{i:02d}. text={span['text']!r} bbox={span['bbox']} "
            f"font_size={span['font_size']}"
        )
    lines += ["", "FIRST 30 DETECTED BUBBLES (center, radius, bbox):"]
    lines.extend(
        f"{i:02d}. center={row['center']} radius={row['radius']} "
        f"bubble_bbox={row['bubble_bbox']}"
        for i, row in enumerate(result["bubbles"], 1)
    )
    lines += ["", "FIRST 20 OCR WINDOWS (raw OCR before whitelist/regex):"]
    for row in rows[:20]:
        lines.append(
            f"{row['index']:02d}. bubble_bbox={row['bubble_bbox']} "
            f"window_bbox={row['window_bbox']} size={row['window_size']} "
            f"window_center_offset={row['window_center_offset']} "
            f"radius={row['radius']}px raw_crop={row['raw_crop_size']}px "
            f"padded_crop={row['padded_crop_size']}px "
            f"glyph_full={row['glyph_height_full_crop_px']}px "
            f"glyph_central={row['glyph_height_central_px']}px "
            f"effective_glyph={row['effective_glyph_height_px']}px "
            f"raw_tesseract_input={row['raw_tesseract_input_size']}px "
            f"raw={row['raw_ocr']!r} whitelist_output={row['whitelist_ocr']!r} "
            f"pipeline={row['pipeline_ocr']!r} variant={row['pipeline_variant']} "
            f"rotation={row['pipeline_rotation_degrees']}deg "
            f"upscale={row['pipeline_upscale_factor']} "
            f"pipeline_input={row['pipeline_tesseract_input_size']}px "
            f"class={row['whitelist_class']} regex_pass={row['regex_pass']}"
        )
    if dt650_context:
        lines += ["", "DT650 UNIT-ADJACENCY CONTEXT:"]
        for item in dt650_context:
            lines.append(f"tag_bbox={item['tag_bbox']}")
            lines.extend(
                f"  span={span['text']!r} bbox={span['bbox']} "
                f"center_distance={span['center_distance']}"
                for span in item["nearest_spans"]
            )
    lines += [
        "", f"Bubbles detected: {len(bubbles)}",
        f"Bubbles whose OCR window returned any text: {len(text_rows)}",
        f"Whitelist classification (actual OCR passes): {whitelist_counts}",
        f"Raw OCR regex failures: {result['raw_regex_failures']}",
        f"Whitelist OCR regex failures: {result['whitelist_regex_failures']}",
        f"PSM valid-tag comparison (same crops, upscaled raw + Otsu): {psm_valid_counts if compare_psm else 'not requested'}",
        f"Regex failures among non-empty selected strings: {len(failures)}",
        f"Three failure examples: {failures[:3]!r}",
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
    parser.add_argument("--psm", type=int, help="Diagnostic Tesseract PSM override")
    parser.add_argument("--window-w-factor", type=float)
    parser.add_argument("--window-h-factor", type=float)
    parser.add_argument("--upscale-factor", type=float, default=1.0)
    parser.add_argument("--compare-psm", action="store_true",
                        help="Compare PSM 7/8/10 on identical DPI-upscaled raw/Otsu crops")
    parser.add_argument("--save-crops", metavar="DIR",
                        help="Save each bubble's padded/upscaled diagnostic crop as PNG")
    args = parser.parse_args(argv)
    diagnose(args.pdf, args.page, args.out, args.dpi, args.ocr, args.psm,
             args.window_w_factor, args.window_h_factor, args.upscale_factor,
             args.compare_psm, args.save_crops)


if __name__ == "__main__":
    main()
