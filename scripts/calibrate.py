"""Single-page Scan2CAD calibration report and visual overlay."""
from __future__ import annotations

import argparse
import json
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


def calibrate(pdf_path: str, dpi: int = 300, out_dir: str = "out/calib") -> dict:
    pages = load_page_images(pdf_path, dpi)
    if not pages:
        raise ValueError(f"No pages found in PDF: {pdf_path}")
    page_no, image, is_raster = pages[0]
    gray, bw, _angle = preprocess(image, dpi)
    cfg = replace(DEFAULT, dpi=dpi)
    bubbles = detect_bubbles(bw, cfg)
    engine = OcrEngine("auto", cfg=cfg)

    bubble_rows, confidences = [], []
    for x, y, radius in bubbles:
        hw, hh = int(radius * cfg.ocr_window_w_factor / 2), int(radius * cfg.ocr_window_h_factor / 2)
        crop = gray[max(0, y-hh):min(gray.shape[0], y+hh),
                    max(0, x-hw):min(gray.shape[1], x+hw)]
        raw, confidence = engine.read(crop)
        parsed = parse_tag(raw)
        bubble_rows.append({"center": [x, y], "radius": radius, "raw_text": raw,
                            "parsed_tag": parsed["tag"] if parsed else None})
        # Tesseract's current adapter returns a placeholder confidence; only
        # RapidOCR provides a measured per-result confidence.
        if engine.backend == "rapid" and raw:
            confidences.append(float(confidence))

    raw_regions = detect_text_regions(gray, cfg)
    rejected = [region for region in raw_regions if _inside_bubble(region, bubbles)]
    free_text = extract_free_text(gray, engine, bubbles, cfg)
    kinds = Counter(item["kind"] for item in free_text)
    for kind in ("line_number", "pipe_size", "piping_class", "note"):
        kinds.setdefault(kind, 0)

    detected_lines = detect_lines(bw, dpi, cfg)
    classified = classify_lines(bw, detected_lines, dpi, cfg)
    duties = [_line_duty(bw, line) for line in classified]
    histogram, edges = np.histogram(duties, bins=10, range=(0.0, 1.0))
    line_stats = {
        "total": len(classified),
        "solid": sum(item["kind"] == "solid" for item in classified),
        "dashed": sum(item["kind"] == "dashed" for item in classified),
        "duty_cycle_histogram": [
            {"range": [round(float(edges[i]), 2), round(float(edges[i+1]), 2)],
             "count": int(histogram[i])} for i in range(10)
        ],
    }
    report = {
        "page_count": len(pages), "analyzed_page": page_no, "dpi": dpi,
        "raster_vs_vector": "raster" if is_raster else "vector",
        "bubbles": {
            "detected": len(bubbles),
            "with_ocr_text": sum(bool(row["raw_text"].strip()) for row in bubble_rows),
            "parsed_tags": sum(row["parsed_tag"] is not None for row in bubble_rows),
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
        f"- With OCR text: {report['bubbles']['with_ocr_text']}",
        f"- Parsed tags: {report['bubbles']['parsed_tags']}", "",
        "### Unparsed strings",
    ]
    md.extend([f"- `{value}`" for value in report["bubbles"]["unparsed_texts"]] or ["- None"])
    md += ["", "## Free text", f"- Total: {len(free_text)}",
           f"- Dropped inside bubbles: {len(rejected)}"]
    md.extend(f"- {kind}: {count}" for kind, count in kinds.items())
    md += ["", "## Lines", f"- Total: {line_stats['total']}",
           f"- Solid: {line_stats['solid']}", f"- Dashed: {line_stats['dashed']}", "",
           "| Duty range | Count |", "|---|---:|"]
    md.extend(f"| {item['range'][0]:.1f}–{item['range'][1]:.1f} | {item['count']} |"
              for item in line_stats["duty_cycle_histogram"])
    if confidences:
        md += ["", f"- OCR mean confidence: {report['ocr_mean_confidence']:.3f}"]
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
    args = parser.parse_args(argv)
    report = calibrate(args.pdf, args.dpi, args.out)
    print(f"Calibration report written to {args.out}")
    print(f"Pages: {report['page_count']} | bubbles: {report['bubbles']['detected']} | "
          f"parsed tags: {report['bubbles']['parsed_tags']}")


if __name__ == "__main__":
    main()
