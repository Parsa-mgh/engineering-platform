"""Extract text from a PDF's native text layer without OCR."""
from __future__ import annotations
import fitz
from .ocr import parse_tag
from .text import classify_free_text


def extract_vector_text(pdf_path: str, page_index: int = 0, dpi: int = 300) -> dict | None:
    """Return vector spans, parsed tags and free text in raster pixel coordinates."""
    with fitz.open(pdf_path) as document:
        if page_index < 0 or page_index >= len(document):
            raise IndexError(f"PDF page index out of range: {page_index}")
        page = document[page_index]
        scale = dpi / 72.0
        spans = []
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = str(span.get("text", "")).strip()
                    if not text:
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    spans.append({
                        "text": text,
                        "bbox": [x0*scale, y0*scale, x1*scale, y1*scale],
                        "size": float(span.get("size", 0.0))*scale,
                    })
    if len(spans) < 5:
        return None
    tags, free_text = [], []
    for span in spans:
        parsed = parse_tag(span["text"])
        x0, y0, x1, y1 = span["bbox"]
        if parsed:
            tags.append({
                **parsed, "bbox": span["bbox"], "size": span["size"],
                "cx": (x0+x1)/2, "cy": (y0+y1)/2,
                "radius": max(1.0, min(x1-x0, y1-y0)/2),
            })
        else:
            free_text.append({
                "text": span["text"], "kind": classify_free_text(span["text"]),
                "bbox": span["bbox"], "size": span["size"],
            })
    return {"spans": spans, "tags": tags, "free_text": free_text}
