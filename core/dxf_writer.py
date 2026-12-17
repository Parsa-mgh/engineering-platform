"""Layered DXF generation."""
from __future__ import annotations

from typing import List

import ezdxf


LAYERS = {
    "PIPING_PROCESS": 7,
    "INSTRUMENT_SIGNALS": 4,
    "INSTRUMENT_BUBBLES": 3,
    "TAG_TEXT": 2,
    "ANNOTATIONS": 5,
    "EQUIPMENT": 6,
    "TITLE_BLOCK": 8,
}


def build_dxf(page_data: List[dict], out_path: str, px_to_mm: float = 0.0847):
    """Write process geometry, instrument tags, and free-text annotations."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    for pg in page_data:
        ox, oy = pg["offset"]

        def point(x, y):
            return (ox + x * px_to_mm, oy - y * px_to_mm)

        for line in pg["lines"]:
            if isinstance(line, dict):
                x1, y1 = line["x1"], line["y1"]
                x2, y2 = line["x2"], line["y2"]
                kind = line.get("kind", "solid")
            else:
                x1, y1, x2, y2 = line
                kind = "solid"
            attribs = (
                {"layer": "INSTRUMENT_SIGNALS", "linetype": "DASHED"}
                if kind == "dashed" else {"layer": "PIPING_PROCESS"}
            )
            msp.add_line(point(x1, y1), point(x2, y2), dxfattribs=attribs)

        for x, y, radius in pg["bubbles"]:
            msp.add_circle(
                point(x, y), radius * px_to_mm,
                dxfattribs={"layer": "INSTRUMENT_BUBBLES"},
            )

        for x1, y1, x2, y2 in pg["rects"]:
            msp.add_lwpolyline(
                [point(x1, y1), point(x2, y1), point(x2, y2), point(x1, y2)],
                close=True, dxfattribs={"layer": "EQUIPMENT"},
            )

        for rec in pg["tags"]:
            entity = msp.add_text(
                rec["tag"], height=2.5,
                dxfattribs={"layer": "TAG_TEXT", "style": "OpenSans"},
            )
            entity.set_placement(
                point(rec["cx"], rec["cy"]),
                align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER,
            )

        for rec in pg.get("free_text", []):
            x1, y1, x2, y2 = rec["bbox"]
            entity = msp.add_text(
                rec["text"], height=2.0,
                dxfattribs={"layer": "ANNOTATIONS"},
            )
            entity.set_placement(
                point(x1, y2), align=ezdxf.enums.TextEntityAlignment.BOTTOM_LEFT,
            )

    doc.saveas(out_path)
