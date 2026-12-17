"""Build a customer-facing Excel deliverable from a tag diff."""
from __future__ import annotations

import os
import re
from typing import Any

from openpyxl import load_workbook

from core.template import fill_template, find_placeholders

_MARKER = "{{TAG_ROWS}}"
_DEFAULT_COLUMNS = ("TAG", "CHANGE_TYPE", "FIELD", "OLD_VALUE", "NEW_VALUE")
_HEADER_KEYS = {
    "TAG": {"tag", "instrumenttag", "tagno", "tagnumber"},
    "CHANGE_TYPE": {"changetype", "change", "status"},
    "FIELD": {"field", "attribute", "property"},
    "OLD_VALUE": {"oldvalue", "old", "previousvalue"},
    "NEW_VALUE": {"newvalue", "new", "currentvalue"},
}


def _diff_parts(diff_result: Any) -> tuple[list[dict], list[dict], list[dict]]:
    if isinstance(diff_result, dict):
        return (list(diff_result.get("added", [])), list(diff_result.get("removed", [])),
                list(diff_result.get("modified", [])))
    return (list(getattr(diff_result, "added", [])), list(getattr(diff_result, "removed", [])),
            list(getattr(diff_result, "modified", [])))


def _rows(diff_result: Any) -> list[dict]:
    added, removed, modified = _diff_parts(diff_result)
    rows: list[dict] = []
    for kind, records in (("ADDED", added), ("REMOVED", removed)):
        for record in records:
            tag = str(record.get("tag", record.get("text", "")))
            fields = [(key, value) for key, value in record.items() if key not in {"tag", "text"}]
            if not fields:
                fields = [("tag", tag)]
            for field, value in fields:
                rows.append({
                    "TAG": tag, "CHANGE_TYPE": kind, "FIELD": str(field),
                    "OLD_VALUE": value if kind == "REMOVED" else "",
                    "NEW_VALUE": value if kind == "ADDED" else "",
                })
    for record in modified:
        tag = str(record.get("tag", ""))
        for field, values in record.get("changes", {}).items():
            old_value, new_value = values if isinstance(values, (list, tuple)) and len(values) == 2 else ("", values)
            rows.append({
                "TAG": tag, "CHANGE_TYPE": "MODIFIED", "FIELD": str(field),
                "OLD_VALUE": old_value, "NEW_VALUE": new_value,
            })
    return rows


def _column_order(template_path: str) -> tuple[str, ...]:
    workbook = load_workbook(template_path, read_only=False, data_only=False)
    try:
        for worksheet in workbook.worksheets:
            marker = next((cell for row in worksheet.iter_rows() for cell in row
                           if isinstance(cell.value, str) and _MARKER in cell.value), None)
            if marker is None:
                continue
            for header_row in range(marker.row - 1, max(0, marker.row - 4), -1):
                mapped = []
                for column in range(marker.column, marker.column + 5):
                    value = worksheet.cell(header_row, column).value
                    normalized = re.sub(r"[^a-z]", "", str(value or "").lower())
                    key = next((name for name, aliases in _HEADER_KEYS.items() if normalized in aliases), None)
                    if key:
                        mapped.append(key)
                if len(mapped) == 5 and len(set(mapped)) == 5:
                    return tuple(mapped)
        return _DEFAULT_COLUMNS
    finally:
        workbook.close()


def build_deliverable(diff_result, template_path, out_path, meta: dict) -> str:
    """Fill the customer workbook and expand its required {{TAG_ROWS}} marker."""
    placeholders = find_placeholders(str(template_path))
    if _MARKER not in placeholders:
        raise ValueError(f"Required template marker {_MARKER} is missing")
    context = {key: str((meta or {}).get(key, "") or "")
               for key in ("PROJECT", "REVISION", "DATE", "AUTHOR", "DRAWING_NO")}
    columns = _column_order(str(template_path))
    rows = [{key: item[key] for key in columns} for item in _rows(diff_result)]
    os.makedirs(os.path.dirname(os.path.abspath(str(out_path))), exist_ok=True)
    return fill_template(str(template_path), str(out_path), context, rows=rows)
