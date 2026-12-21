"""Presentation-only Excel workbook renderer for engineering model data."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Font, PatternFill

from core.config import RENDER


_PLACEHOLDER = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")


def _plain(value: Any) -> Any:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _records(value: Any) -> list[dict]:
    value = _plain(value)
    if value is None:
        return []
    if isinstance(value, dict):
        if isinstance(value.get("rows"), list):
            value = value["rows"]
        elif isinstance(value.get("nodes"), list) or isinstance(value.get("edges"), list):
            return (
                [{"record_type": "node", **_plain(item)} for item in value.get("nodes", [])]
                + [{"record_type": "edge", **_plain(item)} for item in value.get("edges", [])]
            )
        else:
            value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [item if isinstance(item, dict) else {"value": item} for item in value]


def _cell_value(record: dict, key: str) -> Any:
    value = record.get(key)
    if value is None:
        for nested in ("attributes", "connections", "parameters"):
            child = record.get(nested)
            if isinstance(child, dict) and key in child:
                value = child[key]
                break
    if value is None or value == "":
        return RENDER["missing_value"]
    if isinstance(value, (dict, list, tuple)):
        if not value:
            return RENDER["missing_value"]
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return value


def _decision_rows(decisions: Any) -> list[dict]:
    rows = []
    for item in _records(decisions):
        inputs = item.get("inputs") or {}
        if not isinstance(inputs, dict):
            inputs = {"value": inputs}
        scope = inputs.get("scope") or inputs.get("tag") or inputs.get("cause_tag") or RENDER["missing_value"]
        evidence = item.get("evidence")
        rows.append({
            "rule_id": item.get("rule_id"),
            "scope": scope,
            "input": inputs,
            "output": item.get("output"),
            "evidence": evidence,
            "confidence": item.get("confidence"),
        })
    return rows


def _worksheet_rows(model: dict, sheet_name: str) -> list[dict]:
    if sheet_name == "Cover":
        metadata = _plain(model.get("metadata") or {})
        return [{"Field": key, "Value": value} for key, value in metadata.items()] if isinstance(metadata, dict) else []
    if sheet_name == "Document Register":
        return _records(model.get("document_register_rows"))
    if sheet_name == "Guide":
        return [{"Topic": topic, "Note": note} for topic, note in RENDER["guide_rows"]]
    if sheet_name == "Decisions":
        return _decision_rows(model.get("decisions"))
    if sheet_name in ("Cause & Effect", "Alarm & Trip"):
        return _records(model.get("cause_effect"))
    if sheet_name == "Document Graph":
        return _records(model.get("docgraph"))
    key_by_sheet = {
        "Instrument Index": "instruments",
        "IO List": "signals",
        "Cable Schedule": "cables",
        "Hook-up": "hookups",
        "Line List": "lines",
        "Equipment List": "equipment",
        "Revision Log": "revisions",
    }
    return _records(model.get(key_by_sheet.get(sheet_name, "")))


def _write_sheet(workbook: Workbook, sheet_name: str, rows: list[dict]) -> None:
    worksheet = workbook.create_sheet(sheet_name)
    columns = RENDER["columns"][sheet_name]
    worksheet.append(list(columns))
    for record in rows:
        worksheet.append([_cell_value(record, column) for column in columns])
    for cell in worksheet[RENDER["header_row"]]:
        cell.font = Font(bold=RENDER["header_font_bold"], color=RENDER["header_font_color"])
        cell.fill = PatternFill(fill_type="solid", fgColor=RENDER["header_fill"])
        cell.alignment = Alignment(vertical="center")
    worksheet.freeze_panes = RENDER["freeze_panes"]
    if RENDER["autofilter"]:
        worksheet.auto_filter.ref = worksheet.dimensions
    for index, width in enumerate(RENDER["column_widths"][sheet_name], start=1):
        worksheet.column_dimensions[worksheet.cell(RENDER["header_row"], index).column_letter].width = width


def _write_document_register_sheet(workbook: Workbook, rows: list[dict], summary_rows: list[dict] | None = None, empty_note: str = "No document register uploaded for this project.") -> None:
    worksheet = workbook.create_sheet("Document Register")
    if not rows:
        worksheet.append([empty_note])
        return
    if summary_rows is None:
        grouped = {}
        for row in rows:
            code = row.get("discipline", "")
            grouped.setdefault(code, []).append(row)
        summary_rows = [{"code": code, "name_en": RENDER["document_register"]["section_names"].get(code, code),
                         "families": len(items),
                         "preparable": sum(bool(item.get("preparable_class")) for item in items),
                         "manual": sum(not item.get("preparable_class") for item in items)}
                        for code, items in grouped.items()]
    worksheet.append(["Section", "Code", "Families", "Preparable", "Manual"])
    for item in summary_rows or []:
        worksheet.append([item.get("name_en"), item.get("code"), item.get("families", 0),
                          item.get("preparable", 0), item.get("manual", 0)])
    worksheet.append([])
    worksheet.append(["Family (EN)", "Family (FA)", "Preparable Class", "Precedence Layer", "Status"])
    for row in rows:
        worksheet.append([row.get("family_en") or row.get("title"), row.get("family_fa", ""), row.get("preparable_class"),
                          row.get("layer"), row.get("status", "Not Started")])
    for header_row in (1, worksheet.max_row - len(rows)):
        for cell in worksheet[header_row]:
            cell.font = Font(bold=True, color=RENDER["header_font_color"])
            cell.fill = PatternFill(fill_type="solid", fgColor=RENDER["header_fill"])
    for index, width in enumerate((32, 30, 26, 24, 22), start=1):
        worksheet.column_dimensions[worksheet.cell(1, index).column_letter].width = width
    worksheet.freeze_panes = "A2"



def _fill_legacy_template(template_path: str, out_path: str, context: dict, rows: list[dict]) -> None:
    """Apply the original core.template placeholder and TAG_ROWS contract."""
    workbook = load_workbook(template_path, data_only=False)
    try:
        for worksheet in workbook.worksheets:
            tag_marker = None
            for row in worksheet.iter_rows():
                for cell in row:
                    if isinstance(cell, MergedCell) or not isinstance(cell.value, str):
                        continue
                    if "{{TAG_ROWS}}" in cell.value:
                        if tag_marker is None:
                            tag_marker = cell
                        cell.value = cell.value.replace("{{TAG_ROWS}}", "")
                        if not cell.value.strip():
                            cell.value = None
                        continue
                    cell.value = _PLACEHOLDER.sub(
                        lambda match: str(context[match.group(1)])
                        if match.group(1) in context else match.group(0),
                        cell.value,
                    )
            if tag_marker is not None and rows:
                columns = list(rows[0].keys())
                for row_offset, record in enumerate(rows):
                    for column_offset, key in enumerate(columns):
                        target = worksheet.cell(
                            row=tag_marker.row + row_offset,
                            column=tag_marker.column + column_offset,
                        )
                        if not isinstance(target, MergedCell):
                            target.value = record.get(key)
        workbook.save(out_path)
    finally:
        workbook.close()


def _fill_custom_template(model: dict, template_path: str, out_path: str) -> str:
    context = {}
    for key, value in model.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            context[key.upper()] = RENDER["missing_value"] if value is None or value == "" else value
    metadata = _plain(model.get("metadata") or {})
    if isinstance(metadata, dict):
        context.update({str(key).upper(): value for key, value in metadata.items()})
    _fill_legacy_template(template_path, out_path, context, _records(model.get("instruments")))
    workbook = load_workbook(out_path)
    try:
        for worksheet in workbook.worksheets:
            markers = []
            for row in worksheet.iter_rows():
                for cell in row:
                    if isinstance(cell, MergedCell) or not isinstance(cell.value, str):
                        continue
                    match = _PLACEHOLDER.fullmatch(cell.value.strip())
                    if match and match.group(1).endswith("_ROWS"):
                        markers.append((cell, match.group(1)))
                        continue
                    def replace(match):
                        if match.group(1) in context:
                            return str(context[match.group(1)])
                        if model.get("_preserve_unknown_placeholders"):
                            return match.group(0)
                        return str(RENDER["missing_value"])
                    cell.value = _PLACEHOLDER.sub(replace, cell.value)
            for marker, token in markers:
                source_key = token[:-5].lower()
                records = _records(model.get(source_key))
                marker.value = None
                if not records:
                    continue
                columns = list(records[0])
                for row_offset, record in enumerate(records):
                    for column_offset, column in enumerate(columns):
                        worksheet.cell(marker.row + row_offset, marker.column + column_offset).value = _cell_value(record, column)
    finally:
        workbook.save(out_path)
        workbook.close()
    return out_path



def _write_generated_sheet(workbook: Workbook, spec: dict) -> None:
    """Write pre-generated rows verbatim; this layer performs presentation only."""
    title = str(spec.get("title") or "Deliverable")[:31]
    if title in workbook.sheetnames:
        raise ValueError(f"Duplicate generated worksheet title: {title}")
    columns = list(spec.get("columns") or [])
    rows = spec.get("rows") or []
    if not columns:
        raise ValueError("Generated worksheet requires columns")
    worksheet = workbook.create_sheet(title)
    worksheet.append(columns)
    for record in rows:
        worksheet.append([_cell_value(record, column) for column in columns])
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color=RENDER["header_font_color"])
        cell.fill = PatternFill(fill_type="solid", fgColor=RENDER["header_fill"])
        cell.alignment = Alignment(vertical="center")
    worksheet.freeze_panes = RENDER["freeze_panes"]
    if RENDER["autofilter"]:
        worksheet.auto_filter.ref = worksheet.dimensions
    for index, column in enumerate(columns, start=1):
        worksheet.column_dimensions[worksheet.cell(1, index).column_letter].width = min(
            max(14, len(str(column)) + 4), 32
        )

def render_workbook(
    model: dict,
    out_path: str,
    template_path: str | None = None,
    sheets: list[str] | tuple[str, ...] | None = None,
    doc_id: str | None = None,
    document_register_rows: list[dict] | None = None,
    document_register_summary: list[dict] | None = None,
    project_documents: list[dict] | None = None,
    project_document_summary: list[dict] | None = None,
    generated_sheets: list[dict] | None = None,
) -> str:
    """Render supplied model values, optionally selecting sheets by document ID."""
    if sheets is None and doc_id is not None:
        if doc_id not in RENDER["doc_sheets"]:
            raise ValueError(f"No renderer sheet mapping exists for document: {doc_id}")
        selected_sheets = list(RENDER["doc_sheets"][doc_id])
    else:
        selected_sheets = list(RENDER["sheet_names"] if sheets is None else sheets)
    if (document_register_rows is not None or project_documents is not None) and "Document Register" not in selected_sheets:
        selected_sheets.insert(1 if selected_sheets and selected_sheets[0] == "Cover" else 0, "Document Register")
    if not selected_sheets and not generated_sheets:
        raise ValueError("At least one worksheet must be selected")
    if len(selected_sheets) != len(set(selected_sheets)):
        raise ValueError("Worksheet selection contains duplicates")
    unknown = [name for name in selected_sheets if name not in RENDER["sheet_names"] and name != "Document Register"]
    if unknown:
        raise ValueError(f"Unknown renderer worksheet(s): {', '.join(unknown)}")
    if template_path is not None and sheets is None and doc_id is None:
        return _fill_custom_template(model, template_path, out_path)
    if template_path is not None:
        _fill_custom_template(model, template_path, out_path)
        workbook = load_workbook(out_path)
        try:
            missing = [name for name in selected_sheets if name not in workbook.sheetnames]
            if missing:
                raise ValueError(f"Template is missing selected worksheet(s): {', '.join(missing)}")
            for name in list(workbook.sheetnames):
                if name not in selected_sheets:
                    del workbook[name]
            workbook._sheets = [workbook[name] for name in selected_sheets]
            workbook.save(out_path)
        finally:
            workbook.close()
        return str(out_path)
    workbook = Workbook()
    workbook.remove(workbook.active)
    render_model = dict(model)
    if document_register_rows is not None:
        render_model["document_register_rows"] = document_register_rows
    for sheet_name in selected_sheets:
        if sheet_name == "Document Register":
            rows = document_register_rows if document_register_rows is not None else (project_documents or [])
            summary_rows = document_register_summary if document_register_summary is not None else project_document_summary
            empty_note = "No document register seeded for this project." if project_documents is not None or document_register_summary is not None else "No document register uploaded for this project."
            _write_document_register_sheet(workbook, rows, summary_rows, empty_note)
        else:
            _write_sheet(workbook, sheet_name, _worksheet_rows(render_model, sheet_name))
    for generated_spec in generated_sheets or []:
        _write_generated_sheet(workbook, generated_spec)
    if not workbook.sheetnames:
        raise ValueError("At least one worksheet must be rendered")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    workbook.save(out_path)
    workbook.close()
    return str(out_path)
