"""PDF page loading and raster/vector classification."""
from __future__ import annotations
from typing import List, Tuple
import cv2
import fitz
import numpy as np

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
