"""Small Hough-only parameter sweep for one PDF page."""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.bubbles import detect_bubbles
from core.config import DEFAULT
from core.loader import load_page_images
from core.ocr import OcrEngine, parse_tag
from core.preprocess import preprocess


def sweep(pdf_path: str, dpi: int = 300):
    pages = load_page_images(pdf_path, dpi)
    if not pages:
        raise ValueError(f"No pages found in PDF: {pdf_path}")
    _page, image, _raster = pages[0]
    gray, bw, _angle = preprocess(image, dpi)
    rows = []
    for radius_min in (8, 11, 14):
        for param2 in (22, 26, 30):
            cfg = replace(DEFAULT, dpi=dpi, bubble_r_min=radius_min, hough_param2=param2)
            bubbles = detect_bubbles(bw, cfg)
            engine = OcrEngine("auto", cfg=cfg)
            parsed, unparsed = [], []
            for x, y, radius in bubbles:
                hw, hh = int(radius * cfg.ocr_window_w_factor / 2), int(radius * cfg.ocr_window_h_factor / 2)
                crop = gray[max(0, y-hh):min(gray.shape[0], y+hh),
                            max(0, x-hw):min(gray.shape[1], x+hw)]
                raw, _confidence = engine.read(crop)
                tag = parse_tag(raw)
                if tag:
                    parsed.append(tag["tag"])
                elif raw.strip():
                    unparsed.append(raw)
            rows.append((radius_min, param2, len(bubbles), parsed, unparsed))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sweep Hough bubble parameters on one page")
    parser.add_argument("pdf")
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args(argv)
    print(f"{'r_min':>5} {'param2':>6} {'bubbles':>8} {'parsed tags':<36} unparsed texts")
    for r_min, param2, count, parsed, unparsed in sweep(args.pdf, args.dpi):
        print(f"{r_min:>5} {param2:>6} {count:>8} {', '.join(parsed):<36} {', '.join(unparsed)}")


if __name__ == "__main__":
    main()
