"""Controlled scan-resolution sweep; calibration/OCR implementation remains unchanged."""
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
SOURCE_DPI = 400

def rasterize_source(source_path: str, output_path: Path) -> None:
    """Flatten the vector source once at SOURCE_DPI; preserve page dimensions."""
    with fitz.open(source_path) as source:
        page = source[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(SOURCE_DPI / 72, SOURCE_DPI / 72), alpha=False)
        image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n == 4:
            image = cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)
        elif pix.n == 3:
            image = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise RuntimeError("Could not encode flattened source page")
        output = fitz.open()
        target = output.new_page(width=page.rect.width, height=page.rect.height)
        target.insert_image(target.rect, stream=encoded.tobytes())
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output.save(output_path)
        output.close()

def run(source_path="samples/generated/basic.pdf", truth_path="samples/generated/basic_truth.json",
        source_dpi=SOURCE_DPI, output_dir="out/measure/resolution"):
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    flat_pdf = root / "synthetic_basic_flattened.pdf"
    rasterize_source(source_path, flat_pdf)
    base_report = calibrate(str(flat_pdf), dpi=source_dpi, out_dir=str(root / "baseline"), truth_path=truth_path)
    base_diag = diagnose(str(flat_pdf), page_number=1, out_dir=str(root / "baseline_diag"), dpi=source_dpi)
    base_rows = base_diag.get("first_10_bubble_windows", [])[:6]
    base_effective = [r["effective_glyph_height_px"] for r in base_rows if r.get("effective_glyph_height_px", 0) > 0]
    anchor_median = float(np.median(base_effective))
    rows = []
    def add(label, dpi, report, diag):
        windows = diag.get("first_10_bubble_windows", [])[:6]
        native = [r["glyph_height_central_px"] for r in windows if r.get("glyph_height_central_px", 0) > 0]
        effective = [r["effective_glyph_height_px"] for r in windows if r.get("effective_glyph_height_px", 0) > 0]
        truth = report.get("truth", {})
        rows.append({
            "target_px": label, "dpi": dpi,
            "native_central_median_px": round(float(np.median(native)), 2) if native else 0,
            "effective_glyph_median_px": round(float(np.median(effective)), 2) if effective else 0,
            "effective_glyph_min_px": round(float(min(effective)), 2) if effective else 0,
            "recall": truth.get("recall", 0), "matched": truth.get("matched", []),
            "missed": truth.get("missed", []), "predicted": truth.get("predicted", 0),
        })
    add("baseline", source_dpi, base_report, base_diag)
    for target in TARGETS:
        # Rendering the same flattened page at a lower DPI physically reduces
        # source glyph pixels. The extraction/OCR pipeline and all thresholds
        # remain untouched; only its input DPI is changed.
        dpi = max(72, round(source_dpi * target / anchor_median))
        report = calibrate(str(flat_pdf), dpi=dpi, out_dir=str(root / f"report_{target}"), truth_path=truth_path)
        diag = diagnose(str(flat_pdf), page_number=1, out_dir=str(root / f"diag_{target}"), dpi=dpi)
        add(target, dpi, report, diag)
    result = {"source": source_path, "flattened_at_dpi": source_dpi,
              "baseline_effective_glyph_median_px": round(anchor_median, 2),
              "pipeline_thresholds_changed": False, "rows": rows}
    (root / "resolution_sweep.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("===== RESOLUTION SWEEP BEGIN =====")
    print("target_px,dpi,native_central_median_px,effective_glyph_median_px,effective_glyph_min_px,recall,matched,missed")
    for r in rows:
        print(f"{r['target_px']},{r['dpi']},{r['native_central_median_px']},{r['effective_glyph_median_px']},{r['effective_glyph_min_px']},{r['recall']:.4f},{'|'.join(r['matched'])},{'|'.join(r['missed'])}")
    print("===== RESOLUTION SWEEP END =====")
    return result

if __name__ == "__main__":
    run()
