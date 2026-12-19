"""Measure hard-baseline bubble candidates without changing pipeline behaviour."""
from __future__ import annotations

import argparse
import json
import sys
from difflib import SequenceMatcher
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARD_BASELINE_TAGS = ("PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900")
HARD_BASELINE_CENTERS_150DPI = (
    (260, 420), (302, 420), (560, 420),
    (850, 420), (1140, 420), (1430, 420),
)
HARD_BASELINE_REFERENCE_DPI = 150
HARD_BASELINE_MAPPING_RADIUS_FACTOR = 0.75
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from core.bubbles import detect_bubbles
from core.config import DEFAULT, MINIMUM_INPUT_DPI, Config, scaled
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
        intended_box = (cx - half_w, cy - half_h, cx + half_w, cy + half_h)
        x1, x2 = max(0, intended_box[0]), min(width, intended_box[2])
        y1, y2 = max(0, intended_box[1]), min(height, intended_box[3])
        crop = gray[y1:y2, x1:x2]
        crop_nonempty = bool(crop.size)
        crop_center_x = (x1 + x2) / 2.0
        crop_center_y = (y1 + y2) / 2.0
        crop_center_offset = float(np.hypot(crop_center_x - cx, crop_center_y - cy))
        crop_padding = max(1, int(round(crop.shape[0] * run_cfg.ocr_padding_factor))) if crop_nonempty else 0
        crop_clipped = (
            intended_box[0] < 0 or intended_box[1] < 0
            or intended_box[2] > width or intended_box[3] > height
        )
        glyph_height = _ink_height(crop)
        variants, upscale_factor = ocr.prepare_tag_crop(crop) if crop_nonempty and ocr else ([], 1.0)
        effective_height = round(glyph_height * upscale_factor, 2)
        if crop_nonempty and ocr:
            if hasattr(ocr, "diagnostic_reads"):
                ocr.diagnostic_reads.clear()
            recognized, confidence, parsed, variant = ocr.read_tag(crop)
            ocr_details = dict(getattr(ocr, "last_read_details", None) or {})
            ocr_input_image = getattr(ocr, "last_read_input", None)
            # Add one existing configured padding width as diagnostic context.
            padded_crop = cv2.copyMakeBorder(
                crop, crop_padding, crop_padding, crop_padding, crop_padding,
                cv2.BORDER_CONSTANT, value=255,
            )
            padded_result = ocr.read_tag(padded_crop)
            ocr_text_padded = str(padded_result[0])
            binary_variant = next(
                (variant_image for name, variant_image in variants if name == "upscaled_otsu"),
                None,
            )
            if binary_variant is not None and callable(getattr(ocr, "read", None)):
                ocr_text_binary = str(ocr.read(binary_variant, add_padding=False)[0])
            else:
                ocr_text_binary = None
        else:
            recognized, confidence, parsed, variant = "", None, ""
            ocr_text_padded = ""
            ocr_text_binary = None
            ocr_details = {}
            ocr_input_image = None
        recognized = str(recognized)
        ocr_nonempty = bool(recognized.strip())
        if parsed is None and recognized.strip():
            parsed = parse_tag(recognized)
        if glyph_height > 0:
            measured_upscale_factor = round(effective_height / glyph_height, 4)
        else:
            measured_upscale_factor = 1.0
        if not crop_nonempty:
            parse_tag_reason = "no match"
        elif parsed is None:
            parse_tag_reason = "no match"
        else:
            observed_letters = "".join(ch for ch in parsed["tag"] if ch.isalpha())
            observed_digits = "".join(ch for ch in parsed["tag"] if ch.isdigit())
            closest_expected = min(
                HARD_BASELINE_TAGS,
                key=lambda tag: SequenceMatcher(
                    None,
                    "".join(ch for ch in tag if ch.isalnum()),
                    "".join(ch for ch in parsed["tag"] if ch.isalnum()),
                ).ratio(),
            )
            expected_letters = "".join(ch for ch in closest_expected if ch.isalpha())
            expected_digits = "".join(ch for ch in closest_expected if ch.isdigit())
            if observed_letters != expected_letters:
                parse_tag_reason = "wrong letters"
            elif observed_digits != expected_digits:
                parse_tag_reason = "wrong digits"
            else:
                parse_tag_reason = None
        crop_relative = Path("crops") / f"candidate_{index:03d}.png"
        crop_path = destination / crop_relative
        crop_path.parent.mkdir(parents=True, exist_ok=True)
        if crop_nonempty and not cv2.imwrite(str(crop_path), crop):
            raise OSError(f"Could not save diagnostic crop: {crop_path}")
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
            "upscale_factor": measured_upscale_factor,
            "upscale_target_height_px": target_height,
            "diagnostic_checks": checks,
            "passed_pipeline": regex_pass,
            "rejection_reason": rejection,
            "ocr_text": recognized,
            "raw_ocr_text": recognized,
            "ocr_confidence": float(confidence) if confidence is not None else None,
            "crop_saved": crop_relative.as_posix() if crop_nonempty else None,
            "parse_tag_reason": parse_tag_reason,
            "parsed_tag": parsed.get("tag") if parsed else None,
            "ocr_variant": variant,
            "ocr_input_size": ocr_details.get("ocr_input_size", list(ocr_text_padded and crop.shape[1::-1] or crop.shape[1::-1])),
            "ocr_input_mode": ocr_details.get("ocr_input_mode", "L" if crop.ndim == 2 else "RGB"),
            "ocr_input_mean": ocr_details.get("ocr_input_mean", float(np.mean(crop)) if crop.size else 0.0),
            "ocr_input_min": ocr_details.get("ocr_input_min", int(np.min(crop)) if crop.size else 0),
            "ocr_input_max": ocr_details.get("ocr_input_max", int(np.max(crop)) if crop.size else 0),
            "ocr_input_nonwhite_ratio": ocr_details.get("ocr_input_nonwhite_ratio", float(np.mean(crop < 127.5)) if crop.size else 0.0),
            "ocr_psm": ocr_details.get("ocr_psm", getattr(getattr(ocr, "cfg", None), "ocr_psm", None)),
            "ocr_lang": ocr_details.get("ocr_lang", "eng"),
            "ocr_returned_empty": ocr_details.get("ocr_returned_empty", not bool(str(recognized).strip())),
            "ocr_error": ocr_details.get("ocr_error"),
            "_ocr_input_image": ocr_input_image,
            "crop_bbox": [int(x1), int(y1), int(x2), int(y2)],
            "crop_size": [int(x2 - x1), int(y2 - y1)],
            "crop_box": [int(x1), int(y1), int(x2), int(y2)],
            "bubble_center": [int(cx), int(cy)],
            "bubble_radius": int(radius),
            "crop_center_offset_px": round(crop_center_offset, 3),
            "crop_padding_px": int(crop_padding),
            "image_size": [int(width), int(height)],
            "crop_clipped": bool(crop_clipped),
            "ocr_text_padded": ocr_text_padded,
            **({"ocr_text_binary": ocr_text_binary} if ocr_text_binary is not None else {}),
        })

    effective_values = [row["effective_height_px"] for row in rows]
    histogram_counts = Counter(
        f"{int(value // 5) * 5}-{int(value // 5) * 5 + 4}px"
        for value in effective_values
    )
    histogram = [
        {"range_px": bucket, "count": count}
        for bucket, count in sorted(
            histogram_counts.items(), key=lambda item: int(item[0].split("-")[0])
        )
    ]
    radius_counts = dict(sorted(Counter(row["radius_bucket"] for row in rows).items()))
    rejection_counts = dict(sorted(Counter(row["rejection_reason"] or "accepted" for row in rows).items()))

    result = {
        "source": "image-array",
        "dpi": dpi,
        "input_image": {
            "width_px": int(width),
            "height_px": int(height),
            "dpi_if_known": int(dpi) if dpi is not None else None,
            "configured_minimum_dpi": MINIMUM_INPUT_DPI,
        },
        "deskew_degrees": round(float(deskew_angle), 3),
        "candidate_count": len(rows),
        "upscale": {
            "configured_min_crop_height_300dpi_px": run_cfg.ocr_min_crop_height_px,
            "scaled_target_height_px": target_height,
            "description": "scaled OCR crop-height target used by OcrEngine.prepare_tag_crop; not a new filter",
        },
        "effective_height_histogram": histogram,
        "radius_bucket_counts": radius_counts,
        "candidate_rejection_counts": rejection_counts,
        "candidates": rows,
        "pipeline_thresholds_changed": False,
    }
    summary = build_console_summary(result)
    candidate_by_index = {row["candidate_index"]: row for row in rows}
    tag_to_candidate = {item["tag"]: candidate_by_index.get(item.get("candidate"))
                        for item in summary["tag_results"]}
    experiments = []
    for tag_index, tag in enumerate(HARD_BASELINE_TAGS):
        candidate = tag_to_candidate.get(tag)
        if candidate is not None:
            x0, y0, x1, y1 = candidate["crop_box"]
            tag_crop = gray[y0:y1, x0:x1]
            input_image = candidate.get("_ocr_input_image")
        else:
            bx, by = HARD_BASELINE_CENTERS_150DPI[tag_index]
            scale = dpi / HARD_BASELINE_REFERENCE_DPI
            cx, cy, radius = int(round(bx*scale)), int(round(by*scale)), max(1,int(round(28*scale)))
            hw, hh = int(radius*run_cfg.ocr_window_w_factor/2), int(radius*run_cfg.ocr_window_h_factor/2)
            tag_crop = gray[max(0,cy-hh):min(height,cy+hh), max(0,cx-hw):min(width,cx+hw)]
            input_image = None
        pre_path = destination / f"hard_{tag}_{dpi}_pre_binary.png"
        if tag_crop.size: cv2.imwrite(str(pre_path), tag_crop)
        if input_image is None and ocr is not None and tag_crop.size:
            prepared, _ = ocr.prepare_tag_crop(tag_crop)
            input_image = prepared[0][1] if prepared else tag_crop
        if input_image is not None and input_image.size:
            cv2.imwrite(str(destination / f"hard_{tag}_{dpi}_ocr_input.png"), input_image)
        current = candidate.get("raw_ocr_text", "") if candidate else ""
        variants = [("current_preprocessing", current)]
        raw = ocr.read(tag_crop, add_padding=False)[0] if ocr and callable(getattr(ocr,"read",None)) and tag_crop.size else ""
        variants.append(("raw_crop", str(raw)))
        inv = cv2.bitwise_not(tag_crop) if tag_crop.size else tag_crop
        inverted = ocr.read(inv, add_padding=False)[0] if ocr and callable(getattr(ocr,"read",None)) and inv.size else ""
        variants.append(("inverted_polarity", str(inverted)))
        for name, value in variants:
            experiments.append({"tag":tag,"dpi":dpi,"variant":name,"text":str(value),"empty":not bool(str(value).strip())})
    # Diagnostic-only measurements of crop geometry, OCR stages and Hough radii.
    window_measurements, stage_measurements, wider_measurements = [], [], []
    for tag_index, tag in enumerate(HARD_BASELINE_TAGS):
        candidate = tag_to_candidate.get(tag)
        if candidate is not None:
            cx, cy = candidate["center"]; radius = candidate["radius_px"]
        else:
            bx, by = HARD_BASELINE_CENTERS_150DPI[tag_index]
            scale = dpi / HARD_BASELINE_REFERENCE_DPI
            cx, cy, radius = int(round(bx*scale)), int(round(by*scale)), max(1,int(round(28*scale)))
        half_w = int(radius * run_cfg.ocr_window_w_factor / 2)
        half_h = int(radius * run_cfg.ocr_window_h_factor / 2)
        x0, x1 = max(0,cx-half_w), min(width,cx+half_w)
        y0, y1 = max(0,cy-half_h), min(height,cy+half_h)
        tag_crop = gray[y0:y1,x0:x1]
        ch, cw = tag_crop.shape[:2] if tag_crop.size else (0,0)
        ys, xs = np.where(tag_crop < 127.5) if tag_crop.size else (np.array([],dtype=int),np.array([],dtype=int))
        if xs.size:
            ix0, iy0, ix1, iy1 = int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)
            touches = (["left"] if ix0==0 else []) + (["right"] if ix1==cw else []) + (["top"] if iy0==0 else []) + (["bottom"] if iy1==ch else [])
            ink_w, ink_h, ink_bbox = ix1-ix0, iy1-iy0, [ix0,iy0,ix1,iy1]
        else: ink_w, ink_h, ink_bbox, touches = 0,0,None,[]
        window_measurements.append({"tag":tag,"dpi":dpi,"ink_bbox":ink_bbox,"ink_touches_border":touches,
            "window_size":[cw,ch],"ink_size":[ink_w,ink_h],"ink_width_ratio":float(ink_w/cw) if cw else 0.0,
            "window_over_radius":float(cw/(2*radius)) if radius else 0.0})
        if ocr is not None and tag_crop.size and callable(getattr(ocr,"read",None)):
            raw_text, _ = ocr.read(tag_crop,add_padding=False)
            stage_measurements.append({"tag":tag,"dpi":dpi,"stage":"raw","text":str(raw_text),"empty":not bool(str(raw_text).strip())})
            variants, _factor = ocr.prepare_tag_crop(tag_crop)
            upscaled = next((im for name,im in variants if name=="upscaled_raw"),tag_crop)
            up_text, up_conf = ocr.read(upscaled,add_padding=False)
            stage_measurements.append({"tag":tag,"dpi":dpi,"stage":"after_upscale","text":str(up_text),"empty":not bool(str(up_text).strip())})
            best_text,best_score,best_angle = str(up_text),float(up_conf),0
            first_parse = None
            for angle in run_cfg.ocr_rotation_angles_deg:
                rotated = upscaled if angle==0 else getattr(ocr,"_rotate_upscaled",OcrEngine._rotate_upscaled)(upscaled,angle)
                value, score = ocr.read(rotated,add_padding=False)
                if value and (not best_text or len(value)>len(best_text)): best_text,best_score,best_angle=str(value),float(score),angle
                if parse_tag(str(value)) is not None: first_parse=(str(value),float(score),angle); break
            if first_parse is not None: best_text,best_score,best_angle=first_parse
            stage_measurements.append({"tag":tag,"dpi":dpi,"stage":"after_rotation_best","text":best_text,"empty":not bool(best_text.strip()),"chosen_angle_deg":best_angle,"score":best_score})
            otsu = next((im for name,im in variants if name=="upscaled_otsu"),None)
            if otsu is not None:
                value,score=ocr.read(otsu,add_padding=False)
                stage_measurements.append({"tag":tag,"dpi":dpi,"stage":"after_binarise","text":str(value),"empty":not bool(str(value).strip()),"score":float(score)})
        wider_mult = 1.0 + 2.0*float(run_cfg.ocr_padding_factor)
        wider_half_w = int(round(half_w*wider_mult))
        wider_crop = gray[y0:y1,max(0,cx-wider_half_w):min(width,cx+wider_half_w)]
        wider_text = ocr.read_tag(wider_crop)[0] if ocr is not None and wider_crop.size else ""
        wider_measurements.append({"tag":tag,"dpi":dpi,"multiplier":wider_mult,"text":str(wider_text),"empty":not bool(str(wider_text).strip())})
    blur = cv2.GaussianBlur(binary,(5,5),run_cfg.hough_blur_sigma)
    raw_hough = cv2.HoughCircles(blur,cv2.HOUGH_GRADIENT,dp=run_cfg.hough_dp,
        minDist=int(scaled(run_cfg,run_cfg.hough_min_dist)),param1=run_cfg.hough_param1,
        param2=int(scaled(run_cfg,run_cfg.hough_param2)),minRadius=1,maxRadius=max(binary.shape[:2]))
    raw_radii = np.round(raw_hough[0][:,2]).astype(int).tolist() if raw_hough is not None else []
    min_r,max_r=int(scaled(run_cfg,run_cfg.bubble_r_min)),int(scaled(run_cfg,run_cfg.bubble_r_max))
    radius_counts={"below_min_radius":sum(r<min_r for r in raw_radii),"above_max_radius":sum(r>max_r for r in raw_radii),"within_radius_range":sum(min_r<=r<=max_r for r in raw_radii)}
    radius_distribution=dict(sorted(Counter(_radius_bucket(r) for r in raw_radii if min_r <= r <= max_r).items(), key=lambda item:int(item[0].split("-")[0])))
    result["window_measurements"]=window_measurements; result["stage_measurements"]=stage_measurements
    result["wider_window_experiments"]=wider_measurements
    result["detector_breakdown"]={"unbounded_hough_circle_count":len(raw_radii),"configured_detector_count":len(bubbles),
        "radius_filter_counts":radius_counts,"radius_distribution_before_filtering":radius_distribution,"configured_radius_range_px":[min_r,max_r],"unbounded_hough_count":len(raw_radii)}
    result["ocr_variant_experiments"] = experiments
    summary = build_console_summary(result)
    for row in rows:
        row.pop("_ocr_input_image", None)

    for item in summary["tag_results"]:
        candidate = candidate_by_index.get(item.get("candidate"))
        if candidate is None:
            continue
        x0, y0, x1, y1 = candidate["crop_box"]
        hard_crop = gray[y0:y1, x0:x1]
        hard_path = destination / f"hard_{item['tag']}.png"
        if hard_crop.size and not cv2.imwrite(str(hard_path), hard_crop):
            raise OSError(f"Could not save hard-tag crop: {hard_path}")
        candidate.setdefault("hard_tag_matches", []).append(item["tag"])
        candidate["hard_crop_saved"] = hard_path.name if hard_crop.size else None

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



def build_console_summary(
    result: dict, expected_tags: tuple[str, ...] = HARD_BASELINE_TAGS
) -> dict:
    """Build compact CI-log sections from diagnostic JSON data."""
    candidates = result.get("candidates", [])
    histogram_counts = Counter()
    for row in candidates:
        value = float(row.get("effective_height_px", 0))
        lower = int(value // 5) * 5
        histogram_counts[f"{lower}-{lower + 4}px"] += 1
    histogram = [
        {"range_px": bucket, "count": count}
        for bucket, count in sorted(
            histogram_counts.items(), key=lambda item: int(item[0].split("-")[0])
        )
    ]

    dpi = float(result.get("dpi") or HARD_BASELINE_REFERENCE_DPI)
    coordinate_scale = dpi / HARD_BASELINE_REFERENCE_DPI
    tolerance_px = 28.0 * coordinate_scale * HARD_BASELINE_MAPPING_RADIUS_FACTOR
    nearest_by_tag = {}
    for expected, (base_x, base_y) in zip(expected_tags, HARD_BASELINE_CENTERS_150DPI):
        target_x, target_y = base_x * coordinate_scale, base_y * coordinate_scale
        ranked_centres = []
        for candidate in candidates:
            center = candidate.get("center") or (None, None)
            if center[0] is None or center[1] is None:
                continue
            distance = float(np.hypot(float(center[0]) - target_x, float(center[1]) - target_y))
            ranked_centres.append((distance, int(candidate.get("candidate_index", 0)), candidate))
        nearest = min(ranked_centres, key=lambda item: (item[0], item[1])) if ranked_centres else None
        nearest_by_tag[expected] = (
            nearest[2] if nearest and nearest[0] <= tolerance_px else None,
            nearest[0] if nearest and nearest[0] <= tolerance_px else None,
        )

    candidate_claims = {}
    for expected, (candidate, distance) in nearest_by_tag.items():
        if candidate is not None:
            candidate_claims.setdefault(candidate["candidate_index"], []).append(expected)
    conflicts = {
        index: sorted(tags)
        for index, tags in candidate_claims.items()
        if len(tags) > 1
    }
    conflicted_tags = {tag for tags in conflicts.values() for tag in tags}

    tag_results = []
    valid_expected = set()
    for expected in expected_tags:
        best, distance = nearest_by_tag[expected]
        if expected in conflicted_tags:
            candidate_index = next(index for index, tags in conflicts.items() if expected in tags)
            tag_results.append({
                "tag": expected, "candidate": None, "candidate_index": candidate_index,
                "radius_px": None, "glyph_height_px": None, "effective_height_px": None,
                "first_rejected_by": f"mapping conflict at candidate {candidate_index}",
                "valid": False, "raw_ocr_text": "", "upscale_factor": 1.0,
                "parse_tag_reason": "mapping conflict",
                "mapping_distance_px": round(float(distance), 3),
            })
            continue
        if best is None:
            tag_results.append({
                "tag": expected, "candidate": None, "candidate_index": None,
                "radius_px": None, "glyph_height_px": None, "effective_height_px": None,
                "first_rejected_by": "no_candidate_within_tolerance",
                "valid": False, "raw_ocr_text": "", "upscale_factor": 1.0,
                "parse_tag_reason": "no candidate", "mapping_distance_px": None,
            })
            continue
        exact_match = str(best.get("parsed_tag") or "").upper() == expected.upper()
        if exact_match:
            valid_expected.add(expected)
        tag_results.append({
            "tag": expected,
            "candidate": best.get("candidate_index"),
            "candidate_index": best.get("candidate_index"),
            "radius_px": best.get("radius_px"),
            "glyph_height_px": best.get("glyph_height_px"),
            "effective_height_px": best.get("effective_height_px"),
            "first_rejected_by": (
                best.get("rejection_reason") or
                ("none (valid tag)" if exact_match else f"parsed tag mismatch ({best.get('parsed_tag')})")
            ),
            "valid": exact_match,
            "raw_ocr_text": best.get("raw_ocr_text", best.get("ocr_text", "")),
            "upscale_factor": best.get("upscale_factor", 1.0),
            "parse_tag_reason": best.get("parse_tag_reason") or ("accepted" if exact_match else "wrong tag"),
            "mapping_distance_px": round(float(distance), 3),
        })

    upscale_target = result.get("upscale", {}).get("scaled_target_height_px")
    valid_count = len(valid_expected)
    mapped_items = [item for item in tag_results if item["candidate"] is not None]
    unmatched_tags = [item["tag"] for item in tag_results if item["candidate"] is None]
    sections = {
        "candidate_count": len(candidates),
        "radius_bucket_counts": result.get("radius_bucket_counts", {}),
        "effective_height_histogram": histogram,
        "upscale_cap_px": upscale_target,
        "tag_results": tag_results,
        "valid_tag_count": valid_count,
        "expected_tag_count": len(expected_tags),
        "mapping_matched_count": len(mapped_items),
        "mapping_unique_candidate_count": len({item["candidate"] for item in mapped_items}),
        "mapping_unmatched_tags": unmatched_tags,
        "mapping_conflicts": conflicts,
    }
    lines = [
        "HARD BASELINE DIAGNOSTICS",
        f"Candidates: {sections['candidate_count']}",
        "Radius buckets:",
    ]
    lines.extend(
        f"  {bucket}: {count}"
        for bucket, count in sorted(sections["radius_bucket_counts"].items())
    )
    lines.append("Effective glyph height (5 px buckets):")
    lines.extend(
        f"  {item['range_px']}: {item['count']}"
        for item in histogram
    )
    lines.append(
        f"Upscale target/cap actually applied: "
        f"{upscale_target if upscale_target is not None else 'unknown'} px"
    )
    lines.append("Candidate rejection breakdown:")
    lines.extend(f"  {reason}: {count}" for reason, count in sorted(result.get("candidate_rejection_counts", {}).items()))
    lines.append("Expected hard-baseline tags:")
    for item in tag_results:
        if item["candidate"] is None:
            details = item.get("first_rejected_by") or "no_candidate_within_tolerance"
        else:
            details = (
                f"r={item['radius_px']}px glyph={item['glyph_height_px']}px "
                f"effective={item['effective_height_px']}px "
                f"first_rejected_by={item['first_rejected_by']}"
            )
        lines.append(f"  {item['tag']}: {details}")
    lines.append(
        f"MAPPING: matched={len(mapped_items)}/{len(expected_tags)} "
        f"unique_candidates={len({item['candidate'] for item in mapped_items})} "
        f"unmatched={','.join(unmatched_tags) if unmatched_tags else 'none'}"
    )
    for item in tag_results:
        if item["candidate"] is not None:
            lines.append(f"  BINDING: {item['tag']} -> candidate {item['candidate']}")
        elif item.get("candidate_index") is not None:
            lines.append(f"  BINDING: {item['tag']} -> conflict candidate {item['candidate_index']}")
        else:
            lines.append(f"  BINDING: {item['tag']} -> no_candidate_within_tolerance")
    for candidate_index, tags in sorted(conflicts.items()):
        lines.append(f"MAPPING_CONFLICT: {','.join(tags)} -> candidate {candidate_index}")
    lines.append(f"RECALL {valid_count}/{len(expected_tags)} (one-to-one exact parsed-tag matches only)")
    selected_rows = [
        next((row for row in candidates if row.get("candidate_index") == item["candidate"]), None)
        for item in tag_results if item.get("candidate") is not None
    ]
    selected_rows = [row for row in selected_rows if row is not None]
    max_offset = max(
        (float(row.get("crop_center_offset_px", 0.0)) for row in selected_rows),
        default=0.0,
    )
    clipped_count = sum(bool(row.get("crop_clipped")) for row in selected_rows)
    lines.append(f"CROP_GEOMETRY: max_offset={max_offset:g}px clipped={clipped_count}")
    duplicate_groups = {}
    for item in tag_results:
        raw = str(item.get("raw_ocr_text", ""))
        if raw:
            duplicate_groups.setdefault(raw, []).append(item["tag"])
    for raw, tags in duplicate_groups.items():
        if len(tags) > 1:
            lines.append(f"DUPLICATE_OCR_TEXT: {raw} <- {', '.join(tags)}")
    input_image = result.get("input_image")
    if input_image:
        lines.append("Input image:")
        lines.append(
            f"  width_px={input_image.get('width_px')} "
            f"height_px={input_image.get('height_px')} "
            f"dpi_if_known={input_image.get('dpi_if_known')} "
            f"configured_minimum_dpi={input_image.get('configured_minimum_dpi')}"
        )
    for item in tag_results:
        raw = item.get("raw_ocr_text", "")
        factor = float(item.get("upscale_factor") or 1.0)
        reason = item.get("parse_tag_reason") or "accepted"
        lines.append(
            f"TAG: raw_ocr_text={raw!r} upscale={factor:.2f}x reason={reason}"
        )
    detector=result.get("detector_breakdown",{})
    if detector:
        counts=detector["radius_filter_counts"]
        lines.append(f"DETECTOR: unbounded_hough={detector['unbounded_hough_circle_count']} configured_detect_bubbles={detector['configured_detector_count']} rejected_below={counts['below_min_radius']} rejected_above={counts['above_max_radius']} within_radius={counts['within_radius_range']}")
        lines.append("DETECTOR_RADIUS_FILTER: unbounded={} below_min={} within={} above_max={} configured_hough={} post_hough_rejected=0 radius_limits={}..{}px".format(detector["unbounded_hough_count"],counts["below_min_radius"],counts["within_radius_range"],counts["above_max_radius"],detector["configured_detector_count"],detector["configured_radius_range_px"][0],detector["configured_radius_range_px"][1]))
        lines.append("DETECTOR_RADIUS_DISTRIBUTION: "+", ".join("{}={}".format(k,v) for k,v in detector["radius_distribution_before_filtering"].items()))
    for item in result.get("window_measurements",[]):
        ink=item["ink_size"]; edges=",".join(item["ink_touches_border"]) or "none"
        lines.append("WINDOW: {} {} window={}x{} ink={}x{} bbox={} touches={} ratio={:.3f} window_over_radius={:.3f}".format(item["tag"],item["dpi"],item["window_size"][0],item["window_size"][1],ink[0],ink[1],item["ink_bbox"],edges,item["ink_width_ratio"],item["window_over_radius"]))
    for item in result.get("stage_measurements",[]):
        lines.append(f"STAGE: {item['tag']} {item['dpi']} stage={item['stage']} text={item['text']!r} empty={item['empty']}")
        if item["stage"]=="after_rotation_best": lines.append(f"ROTATION: {item['tag']} {item['dpi']} chosen_angle={item['chosen_angle_deg']}deg score={item['score']:.4f}")
    for item in result.get("wider_window_experiments",[]):
        lines.append(f"WIDER: {item['tag']} {item['dpi']} mult={item['multiplier']:.3f} text={item['text']!r} empty={item['empty']}")
    for exp in result.get("ocr_variant_experiments", []):
        lines.append(f"OCR_VARIANT: {exp['tag']} {exp['dpi']} variant={exp['variant']} text={exp['text']!r} empty={exp['empty']}")
    sections["lines"] = lines
    return sections


def format_summary(report: dict) -> str:
    """Return the compact plain-text CI summary (at most 60 lines)."""
    return "\n".join(build_console_summary(report)["lines"])


def print_console_summary(result: dict) -> dict:
    """Print the compact plain-text summary used in CI logs."""
    summary = build_console_summary(result)
    print(format_summary(result), flush=True)
    return summary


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
    print_console_summary(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="samples/generated/hard_150dpi.pdf",
                        help="Hard-baseline PDF or raster image")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--out", required=True, help="Output directory outside the repository")
    parser.add_argument(
        "--no-calibration", action="store_true",
        help="Run diagnostics only; skip calibration (the default diagnostic path is unchanged)",
    )
    args = parser.parse_args(argv)
    # This utility intentionally performs diagnostics only. The flag makes that
    # intent explicit for the fast CI job; the separate measure job owns sweeps.
    diagnose_input(args.input, args.dpi, args.out)


if __name__ == "__main__":
    main()
