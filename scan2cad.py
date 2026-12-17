"""Scan2CAD command-line interface and pipeline orchestration.

Detection thresholds are owned by :mod:`core.config`; this module only
constructs configuration and delegates image processing to the core package.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict
from typing import List, Optional

import cv2
import numpy as np

from core.bubbles import detect_bubbles, detect_rects
from core.config import DEFAULT, Config
from core.diff import diff_tags, diff_summary
from core.dxf_writer import build_dxf
from core.isa import TagRecord
from core.lines import classify_lines, detect_lines
from core.loader import load_page_images
from core.notify import load_config_from_env, notify_all
from core.ocr import OcrEngine, extract_tags
from core.overlay import render_overlay
from core.preprocess import preprocess
from core.report import build_deliverable
from core.text import extract_free_text
from core.vector_text import extract_vector_text


def run(pdf_path: str, out_dir: str, dpi: int = 300, ocr_mode: str = "auto",
        cfg: Config = DEFAULT):
    """Run the core extraction pipeline and write its standard outputs."""
    if cfg.dpi != dpi:
        from dataclasses import replace
        cfg = replace(cfg, dpi=dpi)
    os.makedirs(out_dir, exist_ok=True)
    ocr = None
    pages = load_page_images(pdf_path, dpi)
    page_data, all_tags, all_free_text = [], [], []
    offset_x = 0.0

    for page_no, img, is_raster in pages:
        gray, bw, angle = preprocess(img, dpi)
        lines = detect_lines(bw, dpi, cfg)
        classified_lines = classify_lines(bw, lines, dpi, cfg)
        vector = extract_vector_text(pdf_path, page_index=page_no - 1, dpi=dpi)
        if vector is not None:
            # Vector spans use the original PDF coordinate frame. Detect
            # bubbles on the unskewed raster so span/bubble association aligns.
            _raw_gray, raw_bw, _raw_angle = preprocess(img, dpi, deskew_enabled=False)
            bubbles = detect_bubbles(raw_bw, cfg)
            vector = extract_vector_text(
                pdf_path, page_index=page_no - 1, dpi=dpi, bubble_boxes=bubbles or None
            )
            source = "vector"
            tags = [
                TagRecord(
                    tag=item["tag"], variable=item["variable"],
                    instrument_type=item["instrument_type"], io_type=item["io_type"],
                    signal=item["signal"], page=page_no, cx=item["cx"], cy=item["cy"],
                    radius=item["radius"], confidence=1.0, source="vector",
                )
                for item in vector["tags"]
            ]
            free_text = vector["free_text"]
            print(f"[صفحه {page_no}] مسیر متن=vector؛ OCR اجرا نشد.")
        else:
            source = "ocr"
            if ocr is None:
                ocr = OcrEngine(ocr_mode, cfg=cfg)
            bubbles = detect_bubbles(bw, cfg)
            free_text = extract_free_text(gray, ocr, bubbles, cfg)
            tags = extract_tags(gray, bubbles, ocr, page_no, cfg)
        rects = detect_rects(bw, dpi)

        page_data.append({
            "page": page_no, "offset": (offset_x, 0.0),
            "lines": classified_lines, "bubbles": bubbles, "rects": rects,
            "tags": [asdict(tag) for tag in tags], "free_text": free_text,
            "is_raster": is_raster, "deskew_deg": round(angle, 2),
            "source": source,
        })
        all_tags.extend(tags)
        all_free_text.extend(free_text)
        offset_x += img.shape[1] * cfg.px_per_mm + 50

        print(f"[صفحه {page_no}] اسکن={is_raster} | خط={len(lines)} | "
              f"حباب={len(bubbles)} | تگ معتبر={len(tags)} | متن آزاد={len(free_text)} | چرخش={angle:.2f}°")

    dxf_path = os.path.join(out_dir, "output_layered.dxf")
    build_dxf(page_data, dxf_path, px_to_mm=cfg.px_per_mm)

    json_path = os.path.join(out_dir, "tags.json")
    with open(json_path, "w", encoding="utf-8") as output:
        json.dump([asdict(tag) for tag in all_tags], output, ensure_ascii=False, indent=2)

    free_text_path = os.path.join(out_dir, "free_text.json")
    with open(free_text_path, "w", encoding="utf-8") as output:
        json.dump(all_free_text, output, ensure_ascii=False, indent=2)

    sources = [{"page": page["page"], "source": page["source"]} for page in page_data]
    summary = {
        "source": sources[0]["source"] if len({item["source"] for item in sources}) <= 1 and sources else "mixed",
        "pages": sources,
        "multi_page_policy": "all_pages_processed; page field identifies each tag",
    }
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as output:
        json.dump(summary, output, ensure_ascii=False, indent=2)

    try:
        import pandas as pd
        pd.DataFrame([asdict(tag) for tag in all_tags]).to_excel(
            os.path.join(out_dir, "instrument_index.xlsx"), index=False
        )
    except Exception as exc:
        print("خروجی اکسل ساخته نشد:", exc)

    print(f"\n✅ خروجی‌ها در {out_dir}\n   - {dxf_path}\n   - {json_path}\n   - {free_text_path}")
    return page_data, all_tags


def _first_page_png(pdf_path: str, dpi: int) -> Optional[bytes]:
    pages = load_page_images(pdf_path, dpi)
    if not pages:
        return None
    gray, _, _ = preprocess(pages[0][1], dpi)
    success, encoded = cv2.imencode(".png", gray)
    if not success:
        raise ValueError(f"Could not encode page one as PNG: {pdf_path}")
    return encoded.tobytes()


def _tag_boxes(tags: List[dict], page_no: int, modified_tags: set) -> List[dict]:
    boxes = []
    for tag in tags:
        if int(tag.get("page", 1)) != page_no:
            continue
        cx, cy = float(tag["cx"]), float(tag["cy"])
        radius = float(tag["radius"])
        box = {
            "tag": tag["tag"],
            "bbox": [
                int(round(cx - radius)), int(round(cy - radius)),
                int(round(cx + radius)), int(round(cy + radius)),
            ],
        }
        if tag["tag"] in modified_tags:
            box["status"] = "modified"
        boxes.append(box)
    return boxes


def run_diff(old_pdf: str, new_pdf: str, out_dir: str, dpi: int = 300,
             ocr_mode: str = "auto", cfg: Config = DEFAULT) -> dict:
    """Run extraction on two revisions and write comparison reports."""
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scan2cad_old_") as old_tmp:
        with tempfile.TemporaryDirectory(prefix="scan2cad_new_") as new_tmp:
            old_pages, old_records = run(old_pdf, old_tmp, dpi, ocr_mode, cfg)
            new_pages, new_records = run(new_pdf, new_tmp, dpi, ocr_mode, cfg)

    old_tags = [asdict(record) for record in old_records]
    new_tags = [asdict(record) for record in new_records]
    result = diff_tags(old_tags, new_tags)
    report = {
        "summary": diff_summary(result),
        "added": result.added,
        "removed": result.removed,
        "modified": result.modified,
    }

    json_path = os.path.join(out_dir, "diff.json")
    with open(json_path, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)

    import pandas as pd
    modified_rows = [
        {"tag": item["tag"], "changes": json.dumps(item["changes"], ensure_ascii=False)}
        for item in result.modified
    ]
    with pd.ExcelWriter(os.path.join(out_dir, "diff_report.xlsx"), engine="openpyxl") as writer:
        pd.DataFrame(result.added).to_excel(writer, sheet_name="Added", index=False)
        pd.DataFrame(result.removed).to_excel(writer, sheet_name="Removed", index=False)
        pd.DataFrame(modified_rows, columns=["tag", "changes"]).to_excel(
            writer, sheet_name="Modified", index=False
        )

    if old_pages and new_pages:
        old_png = _first_page_png(old_pdf, dpi)
        new_png = _first_page_png(new_pdf, dpi)
        if old_png is not None and new_png is not None:
            modified_tags = {item["tag"] for item in result.modified}
            render_overlay(
                old_png, new_png,
                _tag_boxes(old_tags, 1, modified_tags),
                _tag_boxes(new_tags, 1, modified_tags),
                os.path.join(out_dir, "overlay_p1.png"),
            )

    print(f"\n✅ گزارش مقایسه در {out_dir}")
    print(f"   - {json_path}")
    print(f"   - {os.path.join(out_dir, 'diff_report.xlsx')}")
    return report


def _add_config_arguments(parser: argparse.ArgumentParser) -> None:
    """Expose Config fields as optional CLI overrides."""
    parser.add_argument("--px-per-mm", type=float)
    parser.add_argument("--min-line-len", type=float)
    parser.add_argument("--classify-min-line-len", type=float)
    parser.add_argument("--dash-duty-min", type=float)
    parser.add_argument("--dash-duty-max", type=float)
    parser.add_argument("--dash-min-runs", type=int)
    parser.add_argument("--bubble-r-min", type=int)
    parser.add_argument("--bubble-r-max", type=int)
    parser.add_argument("--hough-blur-sigma", type=float)
    parser.add_argument("--hough-dp", type=float)
    parser.add_argument("--hough-min-dist", type=int)
    parser.add_argument("--hough-param1", type=int)
    parser.add_argument("--hough-param2", type=int)
    parser.add_argument("--ocr-window-w-factor", type=float)
    parser.add_argument("--ocr-window-h-factor", type=float)
    parser.add_argument("--ocr-psm", type=int)
    parser.add_argument("--ocr-whitelist")
    parser.add_argument("--line-merge-tol", type=float)
    parser.add_argument("--line-merge-gap-factor", type=float)


def _config_from_args(args) -> Config:
    values = {}
    mapping = {
        "px_per_mm": "px_per_mm",
        "hough_blur_sigma": "hough_blur_sigma",
        "line_merge_tol": "line_merge_tol_px",
        "line_merge_gap_factor": "line_merge_gap_factor",
        "min_line_len": "min_line_len_px",
        "classify_min_line_len": "classify_min_line_len_px",
        "dash_duty_min": "dash_duty_min",
        "dash_duty_max": "dash_duty_max",
        "dash_min_runs": "dash_min_runs",
        "bubble_r_min": "bubble_r_min",
        "bubble_r_max": "bubble_r_max",
        "hough_dp": "hough_dp",
        "hough_min_dist": "hough_min_dist",
        "hough_param1": "hough_param1",
        "hough_param2": "hough_param2",
        "ocr_window_w_factor": "ocr_window_w_factor",
        "ocr_window_h_factor": "ocr_window_h_factor",
        "ocr_psm": "ocr_psm",
        "ocr_whitelist": "ocr_whitelist",
    }
    for argument, field_name in mapping.items():
        value = getattr(args, argument, None)
        if value is not None:
            values[field_name] = value
    return Config(dpi=args.dpi, **values)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "diff":
        parser = argparse.ArgumentParser(description="Compare two P&ID PDF revisions")
        parser.add_argument("command", choices=["diff"])
        parser.add_argument("old_pdf")
        parser.add_argument("new_pdf")
        parser.add_argument("--out", default="out")
        parser.add_argument("--dpi", type=int, default=DEFAULT.dpi)
        parser.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapid"])
        parser.add_argument("--notify", action="store_true")
        parser.add_argument("--project", default="P&ID")
        parser.add_argument("--revision", default="Unknown")
        parser.add_argument("--author", default="")
        parser.add_argument("--drawing-no", default="")
        parser.add_argument("--deliverable", help="Customer .xlsx template for a company report")
        parser.add_argument("--dry-run", action="store_true")
        _add_config_arguments(parser)
        args = parser.parse_args(argv)
        cfg = _config_from_args(args)
        report = run_diff(args.old_pdf, args.new_pdf, args.out, args.dpi, args.ocr, cfg)
        if args.deliverable:
            output_path = os.path.join(args.out, "deliverable.xlsx")
            build_deliverable(report, args.deliverable, output_path, {
                "PROJECT": args.project, "REVISION": args.revision,
                "AUTHOR": args.author, "DRAWING_NO": args.drawing_no,
            })
            print(f"   - {output_path}")
        if args.notify:
            notify_cfg = load_config_from_env()
            if args.dry_run:
                notify_cfg.dry_run = True
            attachments = [
                os.path.join(args.out, filename)
                for filename in ("diff_report.xlsx", "overlay_p1.png")
                if os.path.isfile(os.path.join(args.out, filename))
            ]
            results = notify_all(
                notify_cfg, report["summary"], report, args.project, args.revision,
                attachments=attachments,
            )
            for channel, sent in results.items():
                print(f"Notification {channel}: {'OK' if sent else 'SKIPPED/FAILED'}")
        return

    parser = argparse.ArgumentParser(description="Scan2CAD P&ID Engine")
    parser.add_argument("input", help="فایل PDF/TIFF ورودی")
    parser.add_argument("--out", default="out", help="پوشه خروجی")
    parser.add_argument("--dpi", type=int, default=DEFAULT.dpi)
    parser.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapid"])
    _add_config_arguments(parser)
    args = parser.parse_args(argv)
    run(args.input, args.out, args.dpi, args.ocr, _config_from_args(args))


if __name__ == "__main__":
    main()
