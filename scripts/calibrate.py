"""Single-page Scan2CAD calibration report and visual overlay."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from core.bubbles import detect_bubbles
from core.config import DEFAULT
from core.lines import classify_lines, detect_lines
from core.loader import load_page_images
from core.ocr import OcrEngine, parse_tag
from core.preprocess import preprocess
from core.text import detect_text_regions, extract_free_text
from core.vector_text import extract_vector_text


def _inside_bubble(region, bubbles):
    x1, y1, x2, y2 = region["bbox"]
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    return any(x-r <= cx <= x+r and y-r <= cy <= y+r for x, y, r in bubbles)


def _line_duty(bw, line):
    x1, y1, x2, y2 = (line[k] for k in ("x1", "y1", "x2", "y2"))
    xs, ys = np.linspace(x1, x2, 200), np.linspace(y1, y2, 200)
    h, w = bw.shape[:2]
    samples = []
    for x, y in zip(xs, ys):
        cx, cy = int(round(x)), int(round(y))
        samples.append(bool(np.any(bw[max(0, cy-1):min(h, cy+2),
                                      max(0, cx-1):min(w, cx+2)] == 255)))
    return float(np.mean(samples)) if samples else 0.0


def _truth_metrics(report: dict, truth: dict) -> dict:
    """Compare parsed bubble tags with a truth JSON containing expected_tags."""
    expected = truth.get("expected_tags") if isinstance(truth, dict) else None
    if not isinstance(expected, list) or not all(isinstance(tag, str) for tag in expected):
        raise ValueError("truth JSON must contain an expected_tags array of strings")
    expected_set = {tag.strip().upper() for tag in expected if tag.strip()}
    tag_items = report.get("tags", {}).get("items")
    if tag_items is None:
        tag_items = report.get("bubbles", {}).get("items", [])
    predicted_set = {
        row["parsed_tag"].strip().upper()
        for row in tag_items
        if isinstance(row.get("parsed_tag"), str) and row["parsed_tag"].strip()
    }
    matched = sorted(expected_set & predicted_set)
    missed = sorted(expected_set - predicted_set)
    extra = sorted(predicted_set - expected_set)
    precision = len(matched) / len(predicted_set) if predicted_set else (1.0 if not expected_set else 0.0)
    recall = len(matched) / len(expected_set) if expected_set else (1.0 if not predicted_set else 0.0)
    return {
        "expected": len(expected_set), "predicted": len(predicted_set),
        "matched": matched, "missed": missed, "extra": extra,
        "precision": precision, "recall": recall,
    }


def calibrate(
    pdf_path: str, dpi: int = 300, out_dir: str = "out/calib",
    truth_path: str | None = None,
) -> dict:
    pages = load_page_images(pdf_path, dpi)
    if not pages:
        raise ValueError(f"No pages found in PDF: {pdf_path}")
    page_no, image, is_raster = pages[0]
    gray, bw, _angle = preprocess(image, dpi)
    cfg = replace(DEFAULT, dpi=dpi)
    vector = extract_vector_text(pdf_path, page_index=page_no - 1, dpi=dpi)
    if vector is not None:
        _raw_gray, raw_bw, _raw_angle = preprocess(image, dpi, deskew_enabled=False)
        bubbles = detect_bubbles(raw_bw, cfg)
        vector = extract_vector_text(
            pdf_path, page_index=page_no - 1, dpi=dpi, bubble_boxes=bubbles or None
        )
    else:
        bubbles = detect_bubbles(bw, cfg)
    bubble_rows, tag_rows, confidences = [], [], []
    if vector is not None:
        tag_source = "vector"
        tag_rows = [
            {
                "center": [round(item["cx"], 2), round(item["cy"], 2)],
                "radius": round(item["radius"], 2),
                "raw_text": item["tag"],
                "parsed_tag": item["tag"],
                "source": "vector",
            }
            for item in vector["tags"]
        ]
        free_text = vector["free_text"]
    else:
        tag_source = "ocr"
        engine = OcrEngine("auto", cfg=cfg)
        for x, y, radius in bubbles:
            hw = int(radius * cfg.ocr_window_w_factor / 2)
            hh = int(radius * cfg.ocr_window_h_factor / 2)
            crop = gray[max(0, y-hh):min(gray.shape[0], y+hh),
                        max(0, x-hw):min(gray.shape[1], x+hw)]
            raw, confidence, parsed, variant = engine.read_tag(crop)
            variants, scale_factor = engine.prepare_tag_crop(crop)
            pad_px = max(1, int(round(crop.shape[0] * cfg.ocr_padding_factor)))
            padded_input = variants[0][1] if variants else crop
            row = {"center": [x, y], "radius": radius, "raw_text": raw,
                   "parsed_tag": parsed["tag"] if parsed else None,
                   "crop_size": [int(crop.shape[1]), int(crop.shape[0])],
                   "padding_px_per_side": pad_px,
                   "upscale_factor": round(scale_factor, 3),
                   "ocr_input_size": [
                       int(padded_input.shape[1]), int(padded_input.shape[0])
                   ],
                   "ocr_variant": variant,
                   "rotation_degrees": (
                       int(match.group(1)) if (match := re.search(r"_rot_([+-]?\d+)deg$", variant))
                       else 0 if variant in ("upscaled_otsu", "original_fallback") else None
                   )}
            bubble_rows.append(row)
            if parsed:
                tag_rows.append(row)
            # Tesseract's current adapter returns a placeholder confidence; only
            # RapidOCR provides a measured per-result confidence.
            if engine.backend == "rapid" and raw:
                confidences.append(float(confidence))
        free_text = extract_free_text(gray, engine, bubbles, cfg)

    raw_regions = detect_text_regions(gray, cfg)
    rejected = [region for region in raw_regions if _inside_bubble(region, bubbles)]
    kinds = Counter(item["kind"] for item in free_text)
    for kind in ("line_number", "pipe_size", "piping_class", "note"):
        kinds.setdefault(kind, 0)

    detected_lines = detect_lines(bw, dpi, cfg)
    classified = classify_lines(bw, detected_lines, dpi, cfg)
    duties = [_line_duty(bw, line) for line in classified]
    histogram, edges = np.histogram(duties, bins=10, range=(0.0, 1.0))
    duty_histogram = [
        {"range": [round(float(edges[i]), 2), round(float(edges[i+1]), 2)],
         "count": int(histogram[i])} for i in range(10)
    ]
    peak_bin = max(duty_histogram, key=lambda item: item["count"], default=None)
    line_stats = {
        "total": len(classified),
        "solid": sum(item["kind"] == "solid" for item in classified),
        "dashed": sum(item["kind"] == "dashed" for item in classified),
        "duty_cycle_histogram": duty_histogram,
        "duty_cycle_peak": peak_bin,
    }
    report = {
        "page_count": len(pages), "analyzed_page": page_no, "dpi": dpi,
        "raster_vs_vector": "raster" if is_raster else "vector",
        "tag_source": tag_source,
        "vector": {
            "span_count": len(vector["spans"]),
            "parsed_tags": len(vector["tags"]),
        } if vector is not None else None,
        "tags": {"source": tag_source, "parsed": len(tag_rows), "items": tag_rows},
        "bubbles": {
            "detected": len(bubbles),
            "with_ocr_text": sum(bool(row["raw_text"].strip()) for row in bubble_rows),
            "parsed_tags": len(tag_rows),
            "unparsed_texts": [row["raw_text"] for row in bubble_rows
                               if row["raw_text"].strip() and row["parsed_tag"] is None],
            "items": bubble_rows,
        },
        "free_text": {
            "count": len(free_text), "count_per_kind": dict(kinds),
            "dropped_inside_bubble": len(rejected), "regions": free_text,
        },
        "lines": line_stats,
    }
    if confidences:
        report["ocr_mean_confidence"] = float(np.mean(confidences))
    if truth_path:
        truth = json.loads(Path(truth_path).read_text(encoding="utf-8"))
        report["truth"] = _truth_metrics(report, truth)

    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md = [
        "# Scan2CAD Calibration Report", "",
        f"- Pages: {len(pages)}", f"- Analyzed page: {page_no}",
        f"- DPI: {dpi}", f"- Page type: {report['raster_vs_vector']}", "",
        "## Bubbles", f"- Detected: {len(bubbles)}",
        f"- Tag source: {tag_source}",
        f"- Vector spans: {len(vector['spans']) if vector is not None else 0}",
        f"- With OCR text: {report['bubbles']['with_ocr_text']}",
        f"- Parsed tags: {len(tag_rows)}",
        f"- OCR crop target height (300-DPI reference): {cfg.ocr_min_crop_height_px:.0f}px",
        f"- OCR PSM: {cfg.ocr_psm}",
        f"- OCR padding: {cfg.ocr_padding_factor:.2f} × native crop height on each side, before DPI-scaled upscale",
        f"- OCR variants: raw upscaled rotation sweep {cfg.ocr_rotation_angles_deg}, then Otsu; padded native crop verifies conflicting valid parses", "",
        "### Unparsed strings",
    ]
    md.extend([f"- `{value}`" for value in report["bubbles"]["unparsed_texts"]] or ["- None"])
    if tag_source == "ocr":
        md += ["", "### Winning rotation angles"]
        md.extend(
            f"- {row['parsed_tag']}: {row['rotation_degrees']}°"
            for row in tag_rows
        )
    md += ["", "## Free text", f"- Total: {len(free_text)}",
           f"- Dropped inside bubbles: {len(rejected)}"]
    md.extend(f"- {kind}: {count}" for kind, count in kinds.items())
    md += ["", "## Lines", f"- Total: {line_stats['total']}",
           f"- Solid: {line_stats['solid']}", f"- Dashed: {line_stats['dashed']}", "",
           "| Duty range | Count |", "|---|---:|"]
    md.extend(f"| {item['range'][0]:.1f}–{item['range'][1]:.1f} | {item['count']} |"
              for item in line_stats["duty_cycle_histogram"])
    peak = line_stats["duty_cycle_peak"]
    if peak:
        md += ["", f"- Duty histogram peak: {peak['range'][0]:.1f}–{peak['range'][1]:.1f} "
                   f"(count {peak['count']})"]
    if confidences:
        md += ["", f"- OCR mean confidence: {report['ocr_mean_confidence']:.3f}"]
    if "truth" in report:
        metrics = report["truth"]
        md += [
            "", "## Ground-truth accuracy",
            f"- Matched: {len(metrics['matched'])}",
            f"- Missed: {len(metrics['missed'])}",
            f"- Extra: {len(metrics['extra'])}",
            f"- Precision: {metrics['precision']:.3f}",
            f"- Recall: {metrics['recall']:.3f}",
            f"- Matched tags: {', '.join(metrics['matched']) or 'None'}",
            f"- Missed tags: {', '.join(metrics['missed']) or 'None'}",
            f"- Extra tags: {', '.join(metrics['extra']) or 'None'}",
        ]
    (destination / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    overlay = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    for x, y, radius in bubbles:
        cv2.rectangle(overlay, (x-radius, y-radius), (x+radius, y+radius), (255, 0, 0), 2)
    rejected_boxes = {tuple(region["bbox"]) for region in rejected}
    for region in raw_regions:
        x1, y1, x2, y2 = region["bbox"]
        color = (128, 128, 128) if tuple(region["bbox"]) in rejected_boxes else (0, 255, 0)
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 2)
    if not cv2.imwrite(str(destination / "overlay.png"), overlay):
        raise OSError(f"Could not write overlay image to {destination / 'overlay.png'}")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a Scan2CAD calibration report")
    parser.add_argument("pdf")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--out", default="out/calib")
    parser.add_argument("--truth", help="JSON file with an expected_tags array")
    args = parser.parse_args(argv)
    report = calibrate(args.pdf, args.dpi, args.out, args.truth)
    print(f"Calibration report written to {args.out}")
    print(f"Pages: {report['page_count']} | bubbles: {report['bubbles']['detected']} | "
          f"parsed tags: {report['bubbles']['parsed_tags']}")


if __name__ == "__main__":
    main()
