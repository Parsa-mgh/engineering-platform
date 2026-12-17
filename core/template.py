"""Fill customer-owned Excel workbooks using lightweight text placeholders."""
from __future__ import annotations

import re
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import MergedCell


_PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")
_DEFAULT_FIELDS = ("PROJECT", "REV", "DATE", "UNIT", "AUTHOR")
_INSTRUMENT_HEADERS = ("Tag", "Variable", "IO Type", "Unit", "Loop", "Suffix", "Page")


def find_placeholders(xlsx_path: str) -> list[str]:
    """Return sorted, unique {{TOKEN}} placeholders found in all worksheets."""
    workbook = load_workbook(xlsx_path, data_only=False)
    found = set()
    try:
        for worksheet in workbook.worksheets:
            for row in worksheet.iter_rows():
                for cell in row:
                    if isinstance(cell, MergedCell) or not isinstance(cell.value, str):
                        continue
                    found.update(match.group(0) for match in _PLACEHOLDER_RE.finditer(cell.value))
    finally:
        workbook.close()
    return sorted(found)


def fill_template(
    template_path: str,
    out_path: str,
    context: dict,
    rows: list[dict] | None = None,
) -> str:
    """Replace known placeholders and expand the optional instrument table."""
    workbook = load_workbook(template_path, data_only=False)
    try:
        for worksheet in workbook.worksheets:
            tag_marker = None
            for row in worksheet.iter_rows():
                for cell in row:
                    if isinstance(cell, MergedCell) or not isinstance(cell.value, str):
                        continue
                    if "{{TAG_ROWS}}" in cell.value:
                        tag_marker = cell
                        cell.value = cell.value.replace("{{TAG_ROWS}}", "")
                        # The special marker owns the entire cell.
                        if not cell.value.strip():
                            cell.value = None
                        break
                    def replace(match):
                        key = match.group(1)
                        return str(context[key]) if key in context else match.group(0)
                    cell.value = _PLACEHOLDER_RE.sub(replace, cell.value)
                if tag_marker is not None:
                    break

            if tag_marker is not None:
                if rows:
                    columns = list(rows[0].keys())
                    for row_offset, record in enumerate(rows):
                        for column_offset, key in enumerate(columns):
                            target = worksheet.cell(
                                row=tag_marker.row + row_offset,
                                column=tag_marker.column + column_offset,
                            )
                            if isinstance(target, MergedCell):
                                continue
                            target.value = record.get(key)
    finally:
        workbook.save(out_path)
        workbook.close()
    return out_path


def build_default_template(out_path: str) -> str:
    """Create the starter two-sheet workbook for customers without a template."""
    workbook = Workbook()
    cover = workbook.active
    cover.title = "Cover"
    cover.append(["Field", "Value"])
    for field_name in _DEFAULT_FIELDS:
        cover.append([field_name, "{{" + field_name + "}}"])

    instruments = workbook.create_sheet("Instruments")
    instruments.append(list(_INSTRUMENT_HEADERS))
    instruments["A2"] = "{{TAG_ROWS}}"

    for worksheet in (cover, instruments):
        worksheet.freeze_panes = "A2"
        for column_cells in worksheet.columns:
            letter = column_cells[0].column_letter
            worksheet.column_dimensions[letter].width = max(
                14, min(28, max(len(str(cell.value or "")) for cell in column_cells) + 3)
            )
    workbook.save(out_path)
    workbook.close()
    return out_path
