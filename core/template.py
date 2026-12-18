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
    """Replace known placeholders through the shared Excel renderer."""
    from core.templates_engine.excel_renderer import render_workbook

    return render_workbook(
        {"metadata": dict(context), "instruments": list(rows or []),
         "_preserve_unknown_placeholders": True},
        out_path,
        template_path=template_path,
    )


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
