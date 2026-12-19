"""Measure hard-baseline bubble candidates without changing pipeline behaviour."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from core.bubbles import detect_bubbles
from core.config import DEFAULT, Config, scaled
from core.loader import load_page_images
from core.ocr import OcrEngine, parse_tag
from core.preprocess import preprocess


def _ink_height(crop: np.ndarray) -> int:
    if crop.size == 0:
        return 0
    gray = crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    rows = np.flatnonzero(np.any(ink > 0, axis=1))
    if not rows.size:
        return 0
    breaks = np.where(np.diff(rows) > 1)[0]
    starts, ends = np.r_[0, breaks + 1], np.r_[breaks, rows.size - 1]
    return int(max(rows[end] - rows[start] + 1 for start, end in zip(starts, ends)))


def _radius_bucket(radius: int) -> str:
    lower = (int(radius) // 5) * 5
    return f"{lower + 1}-{lower + 5}px"


def _assert_external_output(out_dir: Path) -> Path:
    destination = out_dir.expanduser().resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise ValueError(f"--out must be outside the repository: {ROOT}")
    return destination


def diagnose_image(
    image: np.ndarray,
    dpi: int,
    out_dir: str | Path,
    cfg: Config = DEFAULT,
    engine=None,
) -> dict:
    """Run existing preprocessing, Hough detection and OCR crop preparation."""
    destination = _assert_external_output(Path(out_dir))
    destination.mkdir(parents=True, exist_ok=True)

    gray, binary, deskew_angle = preprocess(image, dpi)
    run_cfg = __import__("dataclasses").replace(cfg, dpi=dpi)
    bubbles = detect_bubbles(binary, run_cfg)
    ocr = engine if engine is not None else (OcrEngine("auto", cfg=run_cfg) if bubbles else None)

    target_height = float(max(1, int(round(scaled(run_cfg, run_cfg.ocr_min_crop_height_px)))))
    rows = []
    height, width = gray.shape[:2]

    for index, (cx, cy, radius) in enumerate(bubbles, start=1):
        half_w = int(radius * run_cfg.ocr_window_w_factor / 2)
        half_h = int(radius * run_cfg.ocr_window_h_factor / 2)
        x1, x2 = max(0, cx - half_w), min(width, cx + half_w)
        y1, y2 = max(0, cy - half_h), min(height, cy + half_h)
        crop = gray[y1:y2, x1:x2]
        crop_nonempty = bool(crop.size)
        glyph_height = _ink_height(crop)
        variants, upscale_factor = ocr.prepare_tag_crop(crop) if crop_nonempty and ocr else ([], 1.0)
        effective_height = round(glyph_height * upscale_factor, 2)
        if crop_nonempty and ocr:
            recognized, _confidence, parsed, variant = ocr.read_tag(crop)
        else:
            recognized, parsed, variant = "", None, ""
        ocr_nonempty = bool(str(recognized).strip())
        regex_pass = parsed is not None or parse_tag(str(recognized)) is not None

        checks = {
            "candidate_detected": True,
            "crop_nonempty": crop_nonempty,
            "glyph_detected": glyph_height > 0,
            "effective_height_reaches_upscale_target": effective_height >= target_height,
            "ocr_nonempty": ocr_nonempty,
            "tag_regex": regex_pass,
        }
        if not crop_nonempty:
            rejection = "empty OCR crop"
        elif glyph_height <= 0:
            rejection = "no dark glyph rows found in OCR crop"
        elif not ocr_nonempty:
            rejection = "OCR returned no text"
        elif not regex_pass:
            rejection = "OCR text did not pass parse_tag"
        else:
            rejection = None

        rows.append({
            "candidate_index": index,
            "center": [int(cx), int(cy)],
            "radius_px": int(radius),
            "radius_bucket": _radius_bucket(radius),
            "glyph_height_px": int(glyph_height),
            "effective_height_px": effective_height,
            "upscale_factor": round(float(upscale_factor), 4),
            "upscale_target_height_px": target_height,
            "diagnostic_checks": checks,
            "passed_pipeline": regex_pass,
            "rejection_reason": rejection,
            "ocr_text": str(recognized),
            "parsed_tag": parsed.get("tag") if parsed else None,
            "ocr_variant": variant,
            "crop_bbox": [int(x1), int(y1), int(x2), int(y2)],
            "crop_size": [int(x2 - x1), int(y2 - y1)],
        })

    effective_values = [row["effective_height_px"] for row in rows]
    if effective_values:
        counts, edges = np.histogram(effective_values, bins="auto")
        histogram = [
            {"range_px": [round(float(edges[i]), 2), round(float(edges[i + 1]), 2)],
             "count": int(counts[i])}
            for i in range(len(counts))
        ]
    else:
        histogram = []
    radius_counts = dict(sorted(Counter(row["radius_bucket"] for row in rows).items()))

    result = {
        "source": "image-array",
        "dpi": dpi,
        "deskew_degrees": round(float(deskew_angle), 3),
        "candidate_count": len(rows),
        "upscale": {
            "configured_min_crop_height_300dpi_px": run_cfg.ocr_min_crop_height_px,
            "scaled_target_height_px": target_height,
            "description": "scaled OCR crop-height target used by OcrEngine.prepare_tag_crop; not a new filter",
        },
        "effective_height_histogram": histogram,
        "radius_bucket_counts": radius_counts,
        "candidates": rows,
        "pipeline_thresholds_changed": False,
    }
    (destination / "diagnostics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (destination / "effective_height_histogram.json").write_text(
        json.dumps(histogram, indent=2), encoding="utf-8"
    )
    (destination / "radius_bucket_counts.json").write_text(
        json.dumps(radius_counts, indent=2), encoding="utf-8"
    )
    return result


def diagnose_input(input_path: str, dpi: int, out_dir: str | Path) -> dict:
    source = Path(input_path)
    if source.suffix.lower() == ".pdf":
        pages = load_page_images(str(source), dpi)
        if not pages:
            raise ValueError(f"No pages found in {source}")
        image = pages[0][1]
    else:
        image = cv2.imread(str(source), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Could not read image: {source}")
    result = diagnose_image(image, dpi, out_dir)
    result["source"] = str(source)
    destination = Path(out_dir).expanduser().resolve()
    (destination / "diagnostics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Candidates: {result['candidate_count']} | "
        f"radius buckets: {result['radius_bucket_counts']} | "
        f"scaled OCR target: {result['upscale']['scaled_target_height_px']:.1f}px"
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="samples/generated/hard_150dpi.pdf",
                        help="Hard-baseline PDF or raster image")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--out", required=True, help="Output directory outside the repository")
    args = parser.parse_args(argv)
    diagnose_input(args.input, args.dpi, args.out)


if __name__ == "__main__":
    main()
