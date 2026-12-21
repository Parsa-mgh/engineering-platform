"""Read-only bridge from stored revision PDFs to deliverable-generator input."""
from __future__ import annotations

import re
from pathlib import Path

import fitz

from core.config import EXTRACTION
from core.models import Instrument


def _infer_signal(tag: str, instrument_type: str) -> str:
    from core.engineering_rules.signal_inference import infer_signal
    signal, _decisions = infer_signal(Instrument(tag=tag, instrument_type=instrument_type))
    return signal.kind


def _tag_record(raw: dict, page_number: int) -> dict | None:
    value = str(raw.get("tag") or "").strip().upper()
    if not (EXTRACTION["MIN_TAG_LENGTH"] <= len(value) <= EXTRACTION["MAX_TAG_LENGTH"]):
        return None
    match = re.fullmatch(EXTRACTION["TAG_PATTERN"], value)
    if not match:
        return None
    letters = match.group("letters")
    row = {
        "tag": value,
        "type": letters,
        "signal_kind": _infer_signal(value, letters),
        "source_page": page_number,
    }
    if match.group("unit"):
        row["unit"] = match.group("unit")
    return row


def _native_text(pdf_path: str) -> tuple[dict[int, str], bool, bool]:
    page_text = {}
    has_text = False
    has_images = False
    with fitz.open(pdf_path) as document:
        for index, page in enumerate(document):
            text = page.get_text("text") or ""
            page_text[index + 1] = text
            has_text = has_text or bool(text.strip())
            has_images = has_images or bool(page.get_images(full=True))
    return page_text, has_text, has_images


def _records_from_native_lines(page_text: dict[int, str]) -> tuple[list[dict], list[dict]]:
    lines, equipment = [], []
    line_pattern = re.compile(EXTRACTION["LINE_PATTERN"], re.IGNORECASE)
    equipment_pattern = re.compile(EXTRACTION["EQUIPMENT_PATTERN"], re.IGNORECASE)
    allowed_lines = {value.upper() for value in EXTRACTION["LINE_PREFIXES"]}
    allowed_equipment = {value.upper() for value in EXTRACTION["EQUIPMENT_PREFIXES"]}
    for page_number, text in page_text.items():
        seen_lines, seen_equipment = set(), set()
        for match in line_pattern.finditer(text):
            value = match.group(0).strip()
            if match.group("prefix").upper() not in allowed_lines or value in seen_lines:
                continue
            lines.append({"tag": value, "line_number": value, "source_page": page_number, "source": value})
            seen_lines.add(value)
        for match in equipment_pattern.finditer(text):
            value = match.group(0).strip()
            if match.group("prefix").upper() not in allowed_equipment or value in seen_equipment:
                continue
            equipment.append({"tag": value, "source_page": page_number, "source": value})
            seen_equipment.add(value)
    return lines, equipment


def _attach_native_service(tags: list[dict], page_text: dict[int, str]) -> None:
    for row in tags:
        for text_line in page_text.get(row["source_page"], "").splitlines():
            if row["tag"].upper() not in text_line.upper():
                continue
            lowered = text_line.casefold()
            for keyword, canonical in EXTRACTION["SERVICE_KEYWORDS"].items():
                if keyword.casefold() in lowered:
                    row["service"] = canonical
                    break
            break


def extract_from_pdf(path: str) -> dict:
    """Extract only readable tag/text data; absent values remain absent."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"PDF not found: {source.name}")
    page_text, has_text, has_images = _native_text(str(source))
    tags = []
    notes = []
    method = EXTRACTION["SOURCE_KINDS"]["none"]

    # Phase 21's geometry/glyph decoder is the first vector tag source.
    from core.vector_tags import extract_tags as extract_vector_tags
    vector_records = []
    with fitz.open(str(source)) as document:
        page_count = len(document)
    for page_index in range(page_count):
        result = extract_vector_tags(str(source), page_index=page_index)
        vector_records.extend(
            _tag_record(item, page_index + 1) for item in result.get("tags", [])
        )
    vector_records = [item for item in vector_records if item]
    if vector_records:
        tags = vector_records
        method = EXTRACTION["SOURCE_KINDS"]["vector"]
    elif has_text or has_images:
        # Existing scan2cad orchestration supplies native-vector text or its OCR fallback.
        import tempfile
        from dataclasses import asdict, is_dataclass
        from scan2cad import run as scan2cad_run
        with tempfile.TemporaryDirectory(prefix="scan2cad_extraction_bridge_") as temp_dir:
            page_data, records = scan2cad_run(str(source), temp_dir)
        for record in records:
            raw = asdict(record) if is_dataclass(record) else dict(record)
            page_number = int(raw.get("page") or 1)
            normalized = _tag_record({"tag": raw.get("tag")}, page_number)
            if normalized:
                tags.append(normalized)
        sources = {page.get("source") for page in page_data}
        if "vector" in sources:
            method = EXTRACTION["SOURCE_KINDS"]["vector"]
        elif "ocr" in sources:
            method = EXTRACTION["SOURCE_KINDS"]["raster"]
        if not has_text:
            notes.append("PDF has no native text layer; service, line and equipment text fields were not inferred.")
    else:
        notes.append("PDF has no native text layer or embedded raster image; no readable source content was available.")

    unique = []
    seen = set()
    for row in tags:
        if row["tag"] in seen:
            continue
        seen.add(row["tag"])
        unique.append(row)
        if len(unique) >= int(EXTRACTION["MAX_TAGS_PER_DOCUMENT"]):
            notes.append("Tag output reached the configured document cap; additional tags were omitted.")
            break
    tags = unique
    if has_text:
        _attach_native_service(tags, page_text)
    lines, equipment = _records_from_native_lines(page_text) if has_text else ([], [])
    if not has_text and not notes:
        notes.append("PDF has no native text layer; lines and equipment are empty.")
    return {
        "tags": tags,
        "lines": lines,
        "equipment": equipment,
        "source_document": source.name,
        "extraction_method": method,
        "notes": notes,
    }


def extract_for_revision(project_id: str, revision_id: str) -> dict:
    """Resolve a project-owned revision PDF and extract it without database writes."""
    from core import store
    revision = store.get_revision(revision_id)
    if revision is None or revision.get("project_id") != project_id:
        raise LookupError("Project revision not found")
    pdf_path = store.get_pdf_path(revision_id)
    if not pdf_path or not Path(pdf_path).is_file():
        raise FileNotFoundError("Revision source PDF not found")
    return extract_from_pdf(pdf_path)
