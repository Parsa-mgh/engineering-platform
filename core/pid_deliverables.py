"""Map P&ID-only vector extraction records to existing generator input fields."""
from __future__ import annotations

from typing import Any


def build_extracted(pid_records: dict[str, Any] | list[dict[str, Any]]) -> dict[str, Any]:
    """Expose only the decoded tag and its provenance; never infer type or process data."""
    documents = pid_records if isinstance(pid_records, list) else [pid_records]
    tags: list[dict[str, Any]] = []
    source_documents: list[str] = []
    for document in documents:
        if not isinstance(document, dict):
            continue
        source_document = str(document.get("source_document") or "")
        if source_document and source_document not in source_documents:
            source_documents.append(source_document)
        pages = document.get("pages", [])
        for page in pages if isinstance(pages, list) else []:
            if not isinstance(page, dict):
                continue
            records = page.get("bubbles", [])
            for record in records if isinstance(records, list) else []:
                if not isinstance(record, dict):
                    continue
                # Preserve an undecoded bubble as an empty-tag source row so the
                # existing generator marks its required fields NEEDS REVIEW.
                tags.append({
                    "tag": record.get("tag") or "",
                    "source_document": source_document,
                    "page_index": record.get("page_index", page.get("page_index")),
                    "bubble_index": record.get("bubble_index"),
                    "bubble_bbox": dict(record.get("bubble_bbox") or {}),
                    "valid": bool(record.get("valid", False)),
                    "needs_review": list(record.get("needs_review") or []),
                    "_pid_only_source": True,
                })
    return {
        "tags": tags,
        "lines": [],
        "equipment": [],
        "source_document": ", ".join(source_documents) if source_documents else "",
        "extraction_method": "pid_vector_bubbles_only",
    }
