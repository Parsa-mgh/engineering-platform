"""Measure recall after controlled raster downsampling; production OCR code is unchanged."""
from __future__ import annotations
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import cv2
import fitz
import numpy as np
from calibrate import calibrate
from diagnose import diagnose

TARGETS = (40, 34, 28, 24, 20, 16)

def make_pdf(source_path: str, output_path: Path, factor: float, dpi: int) -> None:
    with fitz.open(source_path) as source:
        page = source[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
        image = cv2.imdecode(np.frombuffer(pix.tobytes("png"), np.uint8), cv2.IMREAD_GRAYSCALE)
        h, w = image.shape
        reduced = cv2.resize(image, (max(1, round(w * factor)), max(1, round(h * factor))), interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".png", reduced)
        if not ok:
            raise RuntimeError("Could not encode downscaled page")
        result = fitz.open()
        target = result.new_page(width=page.rect.width, height=page.rect.height)
        target.insert_image(target.rect, stream=encoded.tobytes())
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result.save(output_path)
        result.close()

def run(source_path="samples/generated/basic.pdf", truth_path="samples/generated/basic_truth.json",
        dpi=400, output_dir="out/measure/resolution"):
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    base_report = calibrate(source_path, dpi=dpi, out_dir=str(root / "baseline"), truth_path=truth_path)
    base_diag = diagnose(source_path, page_number=1, out_dir=str(root / "baseline_diag"), dpi=dpi)
    base = base_diag["first_10_bubble_windows"][:6]
    base_heights = [r["effective_glyph_height_px"] for r in base if r["effective_glyph_height_px"] > 0]
    anchor = min(base_heights)
    rows = []
    def add(label, factor, report, diag):
        windows = diag.get("first_10_bubble_windows", [])[:6]
        native = [r["glyph_height_central_px"] for r in windows if r["glyph_height_central_px"] > 0]
        effective = [r["effective_glyph_height_px"] for r in windows if r["effective_glyph_height_px"] > 0]
        truth = report.get("truth", {})
        rows.append({
            "target_px": label, "downscale_factor": round(factor, 4),
            "native_central_median_px": round(float(np.median(native)), 2) if native else 0,
            "effective_glyph_median_px": round(float(np.median(effective)), 2) if effective else 0,
            "recall": truth.get("recall", 0), "matched": truth.get("matched", []),
            "missed": truth.get("missed", []), "predicted": truth.get("predicted", 0),
        })
    add("baseline", 1.0, base_report, base_diag)
    for target in TARGETS:
        factor = target / anchor
        pdf = root / f"basic_downscaled_{target}px.pdf"
        make_pdf(source_path, pdf, factor, dpi)
        report = calibrate(str(pdf), dpi=dpi, out_dir=str(root / f"report_{target}"), truth_path=truth_path)
        diag = diagnose(str(pdf), page_number=1, out_dir=str(root / f"diag_{target}"), dpi=dpi)
        add(target, factor, report, diag)
    result = {"source": source_path, "dpi": dpi, "baseline_min_successful_effective_height_px": anchor,
              "pipeline_thresholds_changed": False, "rows": rows}
    (root / "resolution_sweep.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("===== RESOLUTION SWEEP BEGIN =====")
    print("target_px,downscale_factor,native_central_median_px,effective_glyph_median_px,recall,matched,missed")
    for r in rows:
        print(f"{r['target_px']},{r['downscale_factor']},{r['native_central_median_px']},{r['effective_glyph_median_px']},{r['recall']:.4f},{'|'.join(r['matched'])},{'|'.join(r['missed'])}")
    print("===== RESOLUTION SWEEP END =====")
    return result

if __name__ == "__main__":
    run()
