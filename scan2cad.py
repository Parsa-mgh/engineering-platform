"""
Scan2CAD Engine — هسته تبدیل P&ID اسکن‌شده به اتوکد لایه‌بندی‌شده
=================================================================
ورودی : PDF (اسکن‌شده یا وکتور) / TIFF / PNG / JPG
خروجی : فایل DXF لایه‌بندی‌شده + JSON تگ‌های استخراج‌شده + CSV/Excel

لایه‌های خروجی DXF:
    PIPING_PROCESS        خطوط لوله فرآیندی
    INSTRUMENT_SIGNALS    خطوط سیگنال (نقطه‌چین/داش)
    INSTRUMENT_BUBBLES    حباب‌های گرد ابزاردقیق
    TAG_TEXT              متن تگ‌ها (وسط حباب)
    EQUIPMENT             کادرها و تجهیزات
    TITLE_BLOCK           کادر و جدول‌های گوشه نقشه

نصب:
    pip install pymupdf opencv-python numpy ezdxf pytesseract rapidocr-onnxruntime pandas openpyxl
    (Tesseract OCR هم باید روی سیستم نصب باشد؛ یا از rapidocr استفاده کن)

اجرا:
    python scan2cad.py input.pdf --out out_dir --ocr auto --dpi 300
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass, asdict, field
from typing import List, Optional, Tuple

import cv2
import numpy as np
import ezdxf
import fitz  # PyMuPDF

from core.lines import classify_lines
from core.dxf_writer import build_dxf as build_core_dxf
from core.diff import diff_tags, diff_summary
from core.overlay import render_overlay
from core.notify import load_config_from_env, notify_all

# ----------------------------------------------------------------------------
# 1) تنظیمات و الگوها
# ----------------------------------------------------------------------------

TAG_RE = re.compile(
    r"^(?:(?P<unit>\d{1,3})-)?(?P<letters>[A-Z]{2,5})[-_ ]?(?P<loop>\d{2,5})(?P<suffix>[A-Z])?$"
)

ISA_FIRST = {
    "P": "Pressure", "F": "Flow", "T": "Temperature", "L": "Level",
    "A": "Analyzer", "V": "Vibration", "Z": "Position", "I": "Current",
    "E": "Voltage", "S": "Speed", "W": "Weight", "Q": "Quantity",
    "J": "Power", "K": "Time", "M": "Moisture", "N": "Torque",
}

ISA_TYPE = {
    "T": ("Transmitter", "AI", "4-20mA + HART"),
    "I": ("Indicator", "Local", "Gauge"),
    "E": ("Element/Sensor", "AI", "RTD/TC"),
    "S": ("Switch", "DI", "Dry Contact"),
    "C": ("Controller", "AO", "4-20mA"),
    "V": ("Control Valve", "AO", "4-20mA / Pneumatic"),
    "Y": ("Relay/Compute", "DO", "24VDC"),
    "A": ("Alarm", "DI", "Soft"),
    "G": ("Gauge/Glass", "Local", "Direct"),
    "H": ("High", "DI", "Trip"),
    "L": ("Low", "DI", "Trip"),
}

# آستانه‌های قابل تنظیم (بر اساس DPI مقیاس می‌شوند)
BASE_DPI = 300.0


@dataclass
class TagRecord:
    tag: str
    variable: str
    instrument_type: str
    io_type: str
    signal: str
    page: int
    cx: float
    cy: float
    radius: float
    confidence: float
    source: str = "ocr"  # ocr | vector


# ----------------------------------------------------------------------------
# 2) بارگذاری صفحه به تصویر (با تشخیص خودکار اسکن/وکتور)
# ----------------------------------------------------------------------------

def load_page_images(pdf_path: str, dpi: int = 300) -> List[Tuple[int, np.ndarray, bool]]:
    """هر صفحه را به BGR برمی‌گرداند. bool = آیا صفحه اسکن‌شده (رستر) است."""
    doc = fitz.open(pdf_path)
    out = []
    for i, page in enumerate(doc, start=1):
        text_len = len(page.get_text("text").strip())
        is_raster = text_len < 40  # متن برداری تقریباً صفر => اسکن
        pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        out.append((i, cv2.cvtColor(img, cv2.COLOR_RGB2BGR), is_raster))
    doc.close()
    return out


# ----------------------------------------------------------------------------
# 3) پیش‌پردازش: صاف‌سازی زاویه، حذف نویز، باینری‌سازی
# ----------------------------------------------------------------------------

def deskew(gray: np.ndarray) -> Tuple[np.ndarray, float]:
    inv = cv2.bitwise_not(gray)
    _, th = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(th > 0))
    if coords.size == 0:
        return gray, 0.0
    angle = cv2.minAreaRect(coords)[-1]
    angle = -(90 + angle) if angle < -45 else -angle
    if abs(angle) < 0.15 or abs(angle) > 15:  # چرخش‌های عجیب را رد کن
        return gray, 0.0
    h, w = gray.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_REPLICATE)
    return rot, angle


def preprocess(img: np.ndarray, dpi: int) -> Tuple[np.ndarray, np.ndarray, float]:
    """خروجی: (تصویر خاکستری تمیز، ماسک باینری سیاه‌روی‌سفید، زاویه اصلاح‌شده)"""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray, angle = deskew(gray)
    # حذف نویز نمک‌وفلفل
    gray = cv2.medianBlur(gray, 3)
    # باینری‌سازی تطبیقی برای اسکن‌های ناهموار
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                               cv2.THRESH_BINARY_INV, 35, 15)
    # حذف لکه‌های کوچک
    k = max(1, int(dpi / 300))
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    return gray, bw, angle


# ----------------------------------------------------------------------------
# 4) تشخیص خطوط (لوله و سیگنال) با LSD + دسته‌بندی
# ----------------------------------------------------------------------------

def detect_lines(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int, int]]:
    scale = dpi / BASE_DPI
    min_len = int(15 * scale)
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    lines = lsd.detect(bw)[0]
    result = []
    if lines is None:
        return result
    for l in lines:
        # OpenCV builds differ: LSD may return (N, 1, 4) or (N, 4).
        x1, y1, x2, y2 = map(int, np.asarray(l).reshape(-1)[:4])
        length = math.hypot(x2 - x1, y2 - y1)
        if length >= min_len:
            result.append((x1, y1, x2, y2))
    return merge_collinear(result, tol=4 * scale)


def merge_collinear(lines, tol=4.0):
    """ادغام خطوط هم‌راستا برای جلوگیری از انفجار موجودیت‌های DXF."""
    merged = []
    used = [False] * len(lines)
    for i, a in enumerate(lines):
        if used[i]:
            continue
        x1, y1, x2, y2 = a
        used[i] = True
        changed = True
        while changed:
            changed = False
            for j, b in enumerate(lines):
                if used[j]:
                    continue
                if _collinear((x1, y1, x2, y2), b, tol):
                    pts = [(x1, y1), (x2, y2), (b[0], b[1]), (b[2], b[3])]
                    pts.sort()
                    x1, y1 = pts[0]
                    x2, y2 = pts[-1]
                    used[j] = True
                    changed = True
        merged.append((x1, y1, x2, y2))
    return merged


def _collinear(a, b, tol):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ang_a = math.atan2(ay2 - ay1, ax2 - ax1) % math.pi
    ang_b = math.atan2(by2 - by1, bx2 - bx1) % math.pi
    if abs(ang_a - ang_b) > 0.03:
        return False
    # فاصله عمودی نقطه b از خط a
    denom = math.hypot(ax2 - ax1, ay2 - ay1) or 1
    d1 = abs((ay2 - ay1) * bx1 - (ax2 - ax1) * by1 + ax2 * ay1 - ay2 * ax1) / denom
    d2 = abs((ay2 - ay1) * bx2 - (ax2 - ax1) * by2 + ax2 * ay1 - ay2 * ax1) / denom
    if max(d1, d2) > tol:
        return False
    # هم‌پوشانی یا نزدیکی طولی
    return _gap_along(a, b) < tol * 12


def _gap_along(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ux, uy = ax2 - ax1, ay2 - ay1
    L = math.hypot(ux, uy) or 1
    ux, uy = ux / L, uy / L
    t1 = (bx1 - ax1) * ux + (by1 - ay1) * uy
    t2 = (bx2 - ax1) * ux + (by2 - ay1) * uy
    lo, hi = min(t1, t2), max(t1, t2)
    return max(0, lo - L, -hi)


# ----------------------------------------------------------------------------
# 5) تشخیص حباب‌ها (دایره‌های ابزاردقیق) و کادرها
# ----------------------------------------------------------------------------

def detect_bubbles(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int]]:
    scale = dpi / BASE_DPI
    blur = cv2.GaussianBlur(bw, (5, 5), 1.2)
    circles = cv2.HoughCircles(
        blur, cv2.HOUGH_GRADIENT, dp=1.2,
        minDist=int(28 * scale),
        param1=120, param2=int(26 * scale),
        minRadius=int(11 * scale), maxRadius=int(45 * scale),
    )
    out = []
    if circles is not None:
        for x, y, r in np.round(circles[0]).astype(int):
            out.append((int(x), int(y), int(r)))
    return out


def detect_rects(bw: np.ndarray, dpi: int) -> List[Tuple[int, int, int, int]]:
    """کادرهای تجهیزات و جدول‌ها (title block)."""
    scale = dpi / BASE_DPI
    cnts, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rects = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 * scale or h < 25 * scale:
            continue
        area = w * h
        if area > 0.6 * bw.shape[0] * bw.shape[1]:
            continue  # کادر کل برگه
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4 and cv2.contourArea(c) / area > 0.85:
            rects.append((x, y, x + w, y + h))
    return rects


# ----------------------------------------------------------------------------
# 6) OCR (Tesseract یا RapidOCR) و استخراج تگ
# ----------------------------------------------------------------------------

class OcrEngine:
    def __init__(self, mode: str = "auto"):
        self.mode = mode
        self.backend = None
        if mode in ("auto", "tesseract"):
            try:
                import pytesseract  # noqa
                self.backend = "tesseract"
            except Exception:
                pass
        if self.backend is None and mode in ("auto", "rapid"):
            try:
                from rapidocr_onnxruntime import RapidOCR  # noqa
                self._rapid = RapidOCR()
                self.backend = "rapid"
            except Exception:
                pass
        if self.backend is None:
            raise RuntimeError("هیچ موتور OCR فعالی پیدا نشد. tesseract یا rapidocr را نصب کن.")

    def read(self, crop: np.ndarray) -> Tuple[str, float]:
        if crop.size == 0:
            return "", 0.0
        crop = cv2.copyMakeBorder(crop, 12, 12, 12, 12,
                                  cv2.BORDER_CONSTANT, value=255)
        if self.backend == "tesseract":
            import pytesseract
            txt = pytesseract.image_to_string(
                crop, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/"
            ).strip()
            return txt.replace(" ", ""), 0.75 if txt else 0.0
        res, _ = self._rapid(crop)
        if not res:
            return "", 0.0
        best = max(res, key=lambda r: r[2])
        return best[1].replace(" ", "").upper(), float(best[2])


def parse_tag(raw: str) -> Optional[dict]:
    t = raw.upper().replace(" ", "").strip("-")
    m = TAG_RE.match(t)
    if not m:
        return None
    letters = m.group("letters")
    first = letters[0]
    rest = letters[1:]
    itype, io, sig = "Unknown", "Unknown", "-"
    if rest:
        key = rest[0] if rest[0] in ISA_TYPE else rest[-1]
        itype, io, sig = ISA_TYPE.get(key, ("Instrument", "Unknown", "-"))
    return {
        "tag": t,
        "variable": ISA_FIRST.get(first, "Unknown"),
        "instrument_type": itype,
        "io_type": io,
        "signal": sig,
    }


def extract_tags(gray: np.ndarray, bubbles, ocr: OcrEngine, page: int) -> List[TagRecord]:
    records = []
    for (x, y, r) in bubbles:
        # Wider horizontal crop supports long ISA tags centered in compact bubbles.
        half_w = int(r * 2.0)
        half_h = int(r * 0.6)
        height, width = gray.shape[:2]
        crop = gray[
            max(0, y - half_h):min(height, y + half_h),
            max(0, x - half_w):min(width, x + half_w),
        ]
        txt, conf = ocr.read(crop)
        parsed = parse_tag(txt)
        if not parsed:
            continue
        records.append(TagRecord(
            page=page, cx=float(x), cy=float(y), radius=float(r),
            confidence=conf, **parsed,
        ))
    return records


# ----------------------------------------------------------------------------
# 7) تولید DXF لایه‌بندی‌شده
# ----------------------------------------------------------------------------

LAYERS = {
    "PIPING_PROCESS": 7,
    "INSTRUMENT_SIGNALS": 4,
    "INSTRUMENT_BUBBLES": 3,
    "TAG_TEXT": 2,
    "EQUIPMENT": 6,
    "TITLE_BLOCK": 8,
}


def build_dxf(page_data: List[dict], out_path: str, px_to_mm: float = 0.0847):
    """px_to_mm: در DPI=300 هر پیکسل ≈ 0.0847 میلی‌متر (A1 در مقیاس واقعی)."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # میلی‌متر
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    for pg in page_data:
        ox, oy = pg["offset"]  # هر صفحه کنار صفحه قبلی چیده می‌شود
        def P(x, y):
            return (ox + x * px_to_mm, oy - y * px_to_mm)  # Y معکوس (تصویر→CAD)

        for (x1, y1, x2, y2) in pg["lines"]:
            msp.add_line(P(x1, y1), P(x2, y2), dxfattribs={"layer": "PIPING_PROCESS"})
        for (x, y, r) in pg["bubbles"]:
            msp.add_circle(P(x, y), r * px_to_mm, dxfattribs={"layer": "INSTRUMENT_BUBBLES"})
        for (x1, y1, x2, y2) in pg["rects"]:
            msp.add_lwpolyline([P(x1, y1), P(x2, y1), P(x2, y2), P(x1, y2)],
                               close=True, dxfattribs={"layer": "EQUIPMENT"})
        for rec in pg["tags"]:
            p = P(rec["cx"], rec["cy"])
            t = msp.add_text(rec["tag"], height=2.5,
                             dxfattribs={"layer": "TAG_TEXT", "style": "OpenSans"})
            t.set_placement(p, align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)

    doc.saveas(out_path)


# ----------------------------------------------------------------------------
# 8) پایپ‌لاین اصلی
# ----------------------------------------------------------------------------

def run(pdf_path: str, out_dir: str, dpi: int = 300, ocr_mode: str = "auto"):
    os.makedirs(out_dir, exist_ok=True)
    ocr = OcrEngine(ocr_mode)
    pages = load_page_images(pdf_path, dpi)
    page_data, all_tags = [], []
    offset_x = 0.0

    for page_no, img, is_raster in pages:
        gray, bw, angle = preprocess(img, dpi)
        lines = detect_lines(bw, dpi)
        classified_lines = classify_lines(bw, lines, dpi)
        bubbles = detect_bubbles(bw, dpi)
        rects = detect_rects(bw, dpi)
        tags = extract_tags(gray, bubbles, ocr, page_no)

        page_data.append({
            "page": page_no, "offset": (offset_x, 0.0),
            "lines": classified_lines, "bubbles": bubbles, "rects": rects,
            "tags": [asdict(t) for t in tags],
            "is_raster": is_raster, "deskew_deg": round(angle, 2),
        })
        all_tags.extend(tags)
        offset_x += img.shape[1] * 0.0847 + 50  # فاصله بین صفحات

        print(f"[صفحه {page_no}] اسکن={is_raster} | خط={len(lines)} | "
              f"حباب={len(bubbles)} | تگ معتبر={len(tags)} | چرخش={angle:.2f}°")

    dxf_path = os.path.join(out_dir, "output_layered.dxf")
    build_core_dxf(page_data, dxf_path)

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


def _first_page_png(pdf_path: str, dpi: int) -> Optional[bytes]:
    """Render only page one as PNG bytes for revision overlay generation."""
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


def run_diff(old_pdf: str, new_pdf: str, out_dir: str,
             dpi: int = 300, ocr_mode: str = "auto") -> dict:
    """Run the standard extraction pipeline on two PDFs and write revision reports."""
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scan2cad_old_") as old_tmp:
        with tempfile.TemporaryDirectory(prefix="scan2cad_new_") as new_tmp:
            old_pages, old_records = run(old_pdf, old_tmp, dpi, ocr_mode)
            new_pages, new_records = run(new_pdf, new_tmp, dpi, ocr_mode)

    old_tags = [asdict(record) for record in old_records]
    new_tags = [asdict(record) for record in new_records]
    result = diff_tags(old_tags, new_tags)
    summary = diff_summary(result)
    report = {
        "summary": summary,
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
            old_boxes = _tag_boxes(old_tags, 1, modified_tags)
            new_boxes = _tag_boxes(new_tags, 1, modified_tags)
            render_overlay(
                old_png, new_png, old_boxes, new_boxes,
                os.path.join(out_dir, "overlay_p1.png"),
            )

    print(f"\\n✅ گزارش مقایسه در {out_dir}")
    print(f"   - {json_path}")
    print(f"   - {os.path.join(out_dir, 'diff_report.xlsx')}")
    return report


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "diff":
        parser = argparse.ArgumentParser(description="Compare two P&ID PDF revisions")
        parser.add_argument("command", choices=["diff"])
        parser.add_argument("old_pdf")
        parser.add_argument("new_pdf")
        parser.add_argument("--out", default="out")
        parser.add_argument("--dpi", type=int, default=300)
        parser.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapid"])
        parser.add_argument("--notify", action="store_true", help="Send revision notifications")
        parser.add_argument("--project", default="P&ID")
        parser.add_argument("--revision", default="Unknown")
        parser.add_argument("--dry-run", action="store_true",
                            help="Force notification dry-run; never send")
        args = parser.parse_args(argv)
        report = run_diff(args.old_pdf, args.new_pdf, args.out, args.dpi, args.ocr)
        if args.notify:
            cfg = load_config_from_env()
            if args.dry_run:
                cfg.dry_run = True
            attachments = []
            for filename in ("diff_report.xlsx", "overlay_p1.png"):
                path = os.path.join(args.out, filename)
                if os.path.isfile(path):
                    attachments.append(path)
            results = notify_all(
                cfg, report["summary"], report, args.project, args.revision,
                attachments=attachments,
            )
            for channel, sent in results.items():
                print(f"Notification {channel}: {'OK' if sent else 'SKIPPED/FAILED'}")
        return

    parser = argparse.ArgumentParser(description="Scan2CAD P&ID Engine")
    parser.add_argument("input", help="فایل PDF/TIFF ورودی")
    parser.add_argument("--out", default="out", help="پوشه خروجی")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapid"])
    args = parser.parse_args(argv)
    run(args.input, args.out, args.dpi, args.ocr)


if __name__ == "__main__":
    main()
