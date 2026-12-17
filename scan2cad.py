"""Scan2CAD CLI entry point; processing logic lives in core/."""
from __future__ import annotations
import argparse
import json
import os
from dataclasses import asdict
from typing import List, Tuple

from core.loader import load_page_images
from core.preprocess import deskew, preprocess
from core.lines import BASE_DPI, detect_lines, merge_collinear, _collinear, _gap_along
from core.bubbles import detect_bubbles, detect_rects
from core.ocr import OcrEngine, parse_tag, extract_tags
from core.isa import TAG_RE, ISA_FIRST, ISA_TYPE, TagRecord
from core.dxf_writer import LAYERS, build_dxf

def run(pdf_path: str, out_dir: str, dpi: int = 300, ocr_mode: str = "auto") -> Tuple[List[dict], List[TagRecord]]:
    """Run the Scan2CAD pipeline and write DXF/JSON/XLSX outputs."""
    os.makedirs(out_dir, exist_ok=True)
    ocr = OcrEngine(ocr_mode)
    pages = load_page_images(pdf_path, dpi)
    page_data, all_tags = [], []
    offset_x = 0.0

    for page_no, img, is_raster in pages:
        gray, bw, angle = preprocess(img, dpi)
        lines = detect_lines(bw, dpi)
        bubbles = detect_bubbles(bw, dpi)
        rects = detect_rects(bw, dpi)
        tags = extract_tags(gray, bubbles, ocr, page_no)

        page_data.append({
            "page": page_no, "offset": (offset_x, 0.0),
            "lines": lines, "bubbles": bubbles, "rects": rects,
            "tags": [asdict(t) for t in tags],
            "is_raster": is_raster, "deskew_deg": round(angle, 2),
        })
        all_tags.extend(tags)
        offset_x += img.shape[1] * 0.0847 + 50  # فاصله بین صفحات

        print(f"[صفحه {page_no}] اسکن={is_raster} | خط={len(lines)} | "
              f"حباب={len(bubbles)} | تگ معتبر={len(tags)} | چرخش={angle:.2f}°")

    dxf_path = os.path.join(out_dir, "output_layered.dxf")
    build_dxf(page_data, dxf_path)

    json_path = os.path.join(out_dir, "tags.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump([asdict(t) for t in all_tags], f, ensure_ascii=False, indent=2)

    try:
        import pandas as pd
        df = pd.DataFrame([asdict(t) for t in all_tags])
        df.to_excel(os.path.join(out_dir, "instrument_index.xlsx"), index=False)
    except Exception as e:
        print("خروجی اکسل ساخته نشد:", e)

    print(f"\n✅ خروجی‌ها در {out_dir}\n   - {dxf_path}\n   - {json_path}")
    return page_data, all_tags


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Scan2CAD P&ID Engine")
    ap.add_argument("input", help="فایل PDF/TIFF ورودی")
    ap.add_argument("--out", default="out", help="پوشه خروجی")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapid"])
    a = ap.parse_args()
    run(a.input, a.out, a.dpi, a.ocr)
