"""Layered DXF generation."""
from __future__ import annotations
import ezdxf
from typing import List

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
    assert "DASHED" in doc.linetypes
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    for pg in page_data:
        ox, oy = pg["offset"]  # هر صفحه کنار صفحه قبلی چیده می‌شود
        def P(x, y):
            return (ox + x * px_to_mm, oy - y * px_to_mm)  # Y معکوس (تصویر→CAD)

        for line in pg["lines"]:
            if isinstance(line, dict):
                x1, y1 = line["x1"], line["y1"]
                x2, y2 = line["x2"], line["y2"]
                kind = line.get("kind", "solid")
            else:
                x1, y1, x2, y2 = line
                kind = "solid"

            if kind == "dashed":
                attribs = {"layer": "INSTRUMENT_SIGNALS", "linetype": "DASHED"}
            else:
                attribs = {"layer": "PIPING_PROCESS"}
            msp.add_line(P(x1, y1), P(x2, y2), dxfattribs=attribs)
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

        for line in pg["lines"]:
            if isinstance(line, dict):
                x1, y1 = line["x1"], line["y1"]
                x2, y2 = line["x2"], line["y2"]
                kind = line.get("kind", "solid")
            else:
                x1, y1, x2, y2 = line
                kind = "solid"

            if kind == "dashed":
                attribs = {"layer": "INSTRUMENT_SIGNALS", "linetype": "DASHED"}
            else:
                attribs = {"layer": "PIPING_PROCESS"}
            msp.add_line(P(x1, y1), P(x2, y2), dxfattribs=attribs)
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
