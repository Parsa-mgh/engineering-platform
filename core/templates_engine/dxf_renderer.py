"""Presentation-only DXF renderers for hook-up and instrument-loop drawings.
Geometry is accepted only from explicit model geometry collections. Coordinates use
the Scan2CAD pixel frame and same px-to-mm conversion/Y inversion as dxf_writer.
"""
from __future__ import annotations
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any
import re
import tempfile
import ezdxf
from core.config import RENDER, template_fingerprint
from core.dxf_writer import LAYERS


def _plain(value: Any) -> Any:
    if hasattr(value, "to_dict") and callable(value.to_dict): return value.to_dict()
    if is_dataclass(value): return asdict(value)
    return value


def _records(value: Any) -> list[dict]:
    value = _plain(value)
    if value is None: return []
    if isinstance(value, dict): return [value]
    if isinstance(value, (list, tuple)):
        return [item if isinstance(_plain(item), dict) else {"value": _plain(item)} for item in value]
    return [{"value": value}]


def _mapping(value: Any) -> dict:
    value = _plain(value)
    return value if isinstance(value, dict) else {}


def _missing(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


_RESERVED_TEMPLATE_BLOCKS = ("BUBBLE", "JB_TERMINAL", "CABLE_ENTRY", "TITLE_BLOCK")


def _entity_text(entity) -> str:
    if entity.dxftype() == "TEXT":
        return entity.dxf.text
    if entity.dxftype() == "MTEXT":
        return entity.text
    return ""


def validate_template(path: str) -> list[str]:
    """Validate a customer DXF template without modifying or persisting it."""
    try:
        doc = ezdxf.readfile(path)
    except Exception as exc:
        return [f"Unable to read DXF template: {exc}"]

    problems: list[str] = []
    block_names = [block.name for block in doc.blocks]
    folded_names = [name.casefold() for name in block_names]
    for reserved in _RESERVED_TEMPLATE_BLOCKS:
        count = folded_names.count(reserved.casefold())
        if count == 0:
            problems.append(f"Missing reserved block: {reserved}")
        elif count > 1:
            problems.append(f"Duplicate reserved block name: {reserved}")

    known = set(_TEMPLATE_PLACEHOLDERS)
    annotation_containers = [(block.name, block) for block in doc.blocks]
    annotation_containers.append(("modelspace", doc.modelspace()))
    for container_name, container in annotation_containers:
        for entity in container:
            if entity.dxf.layer != "ANNOTATIONS" or entity.dxftype() not in ("TEXT", "MTEXT"):
                continue
            for token in re.findall(r"\\{\\{([^{}]*)\\}\\}", _entity_text(entity)):
                if token not in known:
                    problems.append(
                        f"Unknown placeholder '{{{{{token}}}}}' on ANNOTATIONS "
                        f"in {container_name}"
                    )
    return problems


def default_template_fingerprint() -> str:
    """Fingerprint the canonical in-memory DXF seed used when no customer template is supplied."""
    with tempfile.TemporaryDirectory(prefix="scan2cad_default_dxf_seed_") as directory:
        path = Path(directory) / "default_seed.dxf"
        doc = ezdxf.new("R2010", setup=True)
        doc.header["$TDCREATE"] = 2451545.0
        doc.header["$TDUPDATE"] = 2451545.0
        cad = RENDER["cad"]
        doc.header["$INSUNITS"] = cad["insunits"]
        for name, color in LAYERS.items():
            if name not in doc.layers:
                doc.layers.add(name, color=color)
        doc.saveas(path)
        data = path.read_bytes()
        for variable in (b"$FINGERPRINTGUID", b"$VERSIONGUID"):
            data = re.sub(
                rb"(" + re.escape(variable) + rb"\n\s*2\n)\{[^}]+\}",
                rb"\1{00000000-0000-0000-0000-000000000000}",
                data,
            )
        data = re.sub(
            rb"(\n\s*1\n)([^@\r\n]+) @ \d{4}-\d{2}-\d{2}T[^\r\n]+",
            rb"\g<1>\g<2> @ 2000-01-01T00:00:00.000000+00:00",
            data,
        )
        path.write_bytes(data)
        return template_fingerprint(str(path))


def _document(template_path: str | None):
    if template_path:
        problems = validate_template(template_path)
        if problems:
            raise ValueError("Invalid DXF template: " + "; ".join(problems))
        doc = ezdxf.readfile(template_path)
    else:
        doc = ezdxf.new("R2010", setup=True)
    cad = RENDER["cad"]
    doc.header["$INSUNITS"] = cad["insunits"]
    for name, color in LAYERS.items():
        if name not in doc.layers: doc.layers.add(name, color=color)
    return doc


def _origin(index: int) -> tuple[float, float]:
    cad = RENDER["cad"]
    col, row = index % cad["grid_columns"], index // cad["grid_columns"]
    return (cad["grid_origin_x_mm"] + col * cad["grid_column_spacing_mm"],
            cad["grid_origin_y_mm"] - row * cad["grid_row_spacing_mm"])


def _add_text(msp, value: str, x: float, y: float, note: bool = False) -> None:
    cad = RENDER["cad"]
    entity = msp.add_text(value, height=cad["note_height_mm"] if note else cad["text_height_mm"],
                          dxfattribs={"layer": "ANNOTATIONS"})
    entity.set_placement((x, y), align=ezdxf.enums.TextEntityAlignment.BOTTOM_LEFT)


def _add_notes(msp, values: list[str], origin: tuple[float, float]) -> None:
    spacing = RENDER["cad"]["note_line_spacing_mm"]
    for i, value in enumerate(values):
        _add_text(msp, value, origin[0], origin[1] - i * spacing, "NEEDS REVIEW" in value)


def _point(x: float, y: float, origin: tuple[float, float]) -> tuple[float, float]:
    scale = RENDER["cad"]["px_per_mm"]
    return origin[0] + float(x) * scale, origin[1] - float(y) * scale


def _draw_geometry(msp, record: dict, origin: tuple[float, float]) -> bool:
    attrs, connections, params = (_mapping(record.get(k)) for k in ("attributes", "connections", "parameters"))
    geometry = record.get("geometry")
    if geometry is None: geometry = attrs.get("geometry", connections.get("geometry", params.get("geometry")))
    if not isinstance(geometry, (list, tuple)) or not geometry: return False
    cad = RENDER["cad"]
    for item in geometry:
        if not isinstance(item, dict): raise ValueError("DXF geometry entries must be objects")
        kind = str(item.get("type", "")).lower()
        layer = item.get("layer", cad["geometry_layers"].get(kind))
        if layer not in LAYERS: raise ValueError(f"Unsupported DXF layer: {layer}")
        if kind == "line":
            a, b = item.get("start"), item.get("end")
            if not isinstance(a, (list, tuple)) or len(a) != 2 or not isinstance(b, (list, tuple)) or len(b) != 2:
                raise ValueError("DXF line requires start and end [x, y]")
            msp.add_line(_point(*a, origin), _point(*b, origin), dxfattribs={"layer": layer})
        elif kind == "circle":
            center, radius = item.get("center"), item.get("radius")
            if not isinstance(center, (list, tuple)) or len(center) != 2 or radius is None:
                raise ValueError("DXF circle requires center [x, y] and radius")
            msp.add_circle(_point(*center, origin), float(radius) * cad["px_per_mm"], dxfattribs={"layer": layer})
        elif kind == "rectangle":
            bbox = item.get("bbox")
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4: raise ValueError("DXF rectangle requires bbox [x1, y1, x2, y2]")
            x1, y1, x2, y2 = map(float, bbox)
            points = [_point(x1,y1,origin),_point(x2,y1,origin),_point(x2,y2,origin),_point(x1,y2,origin)]
            msp.add_lwpolyline(points, close=True, dxfattribs={"layer": layer})
        elif kind == "text":
            at, content = item.get("at"), item.get("text")
            if not isinstance(at, (list, tuple)) or len(at) != 2 or content is None or content == "":
                raise ValueError("DXF text requires at [x, y] and text")
            entity = msp.add_text(str(content), height=cad["text_height_mm"], dxfattribs={"layer": layer})
            entity.set_placement(_point(*at, origin), align=ezdxf.enums.TextEntityAlignment.BOTTOM_LEFT)
        else: raise ValueError(f"Unsupported DXF geometry type: {kind}")
    return True




_TEMPLATE_PLACEHOLDERS = {
    "TAG": ("tag",), "SERVICE": ("service",),
    "CABLE_NO": ("cable_no",), "CORE_COUNT": ("cores",),
    "SIGNAL_KIND": ("kind",), "LOOP_NO": ("loop_no",),
    "PANEL": ("panel",), "DOC_NO": ("doc_no",), "REV": ("rev",),
}


def _nested(record: dict, key: str):
    value = record.get(key)
    if not _missing(value):
        return value
    for container in ("attributes", "parameters", "connections"):
        candidate = _mapping(record.get(container)).get(key)
        if not _missing(candidate):
            return candidate
    return None


def _template_context(*records: dict) -> dict[str, str]:
    context = {}
    for placeholder, keys in _TEMPLATE_PLACEHOLDERS.items():
        value = None
        if placeholder == "CABLE_NO":
            for record in reversed(records):
                value = _nested(record, "cable_no")
                if _missing(value) and ("cores" in record or "cable_type" in record):
                    value = record.get("tag")
                if not _missing(value):
                    break
        for key in (() if not _missing(value) else keys):
            for record in records:
                value = _nested(record, key)
                if not _missing(value):
                    break
            if not _missing(value):
                break
        context[placeholder] = str(value) if not _missing(value) else RENDER["cad"]["placeholder_missing_text"]
    return context


def _junction_box_rows(record: dict) -> list[dict]:
    found = []
    for container in (record, _mapping(record.get("attributes")), _mapping(record.get("connections"))):
        for key in ("junction_boxes", "junction_box"):
            value = container.get(key)
            if _missing(value):
                continue
            values = value if isinstance(value, (list, tuple)) else [value]
            for item in values:
                found.append(_mapping(item) if isinstance(item, dict) else {"junction_box": item, "tag": item})
    return found


def _dedupe_junction_boxes(rows: list[dict]) -> list[dict]:
    unique = {}
    for row in rows:
        key = row.get("junction_box") or row.get("tag") or row.get("TAG") or repr(sorted(row.items()))
        unique.setdefault(str(key), row)
    return list(unique.values())


def _cable_rows(record: dict) -> list[dict]:
    values = []
    for container in (record, _mapping(record.get("attributes")), _mapping(record.get("connections"))):
        candidate = container.get("cables")
        if candidate is not None:
            values.extend(_records(candidate))
    return [_mapping(item) for item in values]


def _replace_template_text(entity, context: dict[str, str]) -> None:
    if entity.dxf.layer != "ANNOTATIONS" or entity.dxftype() not in ("TEXT", "MTEXT"):
        return
    value = entity.dxf.text if entity.dxftype() == "TEXT" else entity.text
    for placeholder, replacement in context.items():
        value = value.replace("{{" + placeholder + "}}", replacement)
    import re
    value = re.sub(r"\{\{[^{}]*\}\}", RENDER["cad"]["placeholder_missing_text"], value)
    if entity.dxftype() == "TEXT":
        entity.dxf.text = value
    else:
        entity.text = value


def _apply_template_blocks(doc, msp, groups: dict[str, list[dict]]) -> None:
    cad = RENDER["cad"]
    global_context = next((rows[0] for rows in groups.values() if rows), {})
    for entity in msp:
        _replace_template_text(entity, global_context)
    if "TITLE_BLOCK" not in doc.blocks:
        raise ValueError("DXF template is missing reserved block: TITLE_BLOCK")
    msp.add_blockref(
        "TITLE_BLOCK",
        insert=(cad["title_block_origin_x_mm"], cad["title_block_origin_y_mm"]),
    )
    for reserved_name in ("BUBBLE", "JB_TERMINAL", "CABLE_ENTRY"):
        rows = groups.get(reserved_name, [])
        if reserved_name not in doc.blocks:
            raise ValueError(f"DXF template is missing reserved block: {reserved_name}")
        source = doc.blocks[reserved_name]
        for index, context in enumerate(rows):
            clone_name = f"_RENDER_{reserved_name}_{index + 1:04d}"
            while clone_name in doc.blocks:
                clone_name += "_"
            clone = doc.blocks.new(name=clone_name, base_point=source.block.dxf.base_point)
            for source_entity in source:
                copied = source_entity.copy()
                _replace_template_text(copied, context)
                clone.add_entity(copied)
            column = index % cad["grid_columns"]
            row = index // cad["grid_columns"]
            x = cad["grid_origin_x_mm"] + column * cad["col_pitch_mm"]
            y = cad["grid_origin_y_mm"] - row * cad["row_pitch_mm"]
            msp.add_blockref(clone_name, insert=(x, y))
    for block in doc.blocks:
        for entity in block:
            _replace_template_text(entity, global_context)
    for entity in msp:
        _replace_template_text(entity, global_context)


def render_hookup_dxf(hookup, out_path: str, template_path: str | None = None) -> str:
    doc = _document(template_path)
    msp = doc.modelspace()
    records = [_mapping(item) for item in _records(hookup)] or [{}]
    template_groups = {"BUBBLE": [], "JB_TERMINAL": [], "CABLE_ENTRY": []}
    for record in records:
        template_groups["BUBBLE"].append(_template_context(record))
        template_groups["JB_TERMINAL"].extend(_template_context(jb) for jb in _junction_box_rows(record))
        template_groups["CABLE_ENTRY"].extend(_template_context(cable) for cable in _cable_rows(record))
    template_groups["JB_TERMINAL"] = _dedupe_junction_boxes(template_groups["JB_TERMINAL"])
    for index, record in enumerate(records):
        origin = _origin(index)
        notes = [f"HOOK-UP: {record.get('tag') or 'NEEDS REVIEW'}"]
        for field in ("tag", "hookup_type"):
            value = record.get(field)
            notes.append(f"{field}: {'NEEDS REVIEW' if _missing(value) else value}")
        materials = record.get("materials")
        notes.append(f"materials: {'NEEDS REVIEW' if _missing(materials) else materials}")
        connections = _mapping(record.get("connections"))
        if not connections: notes.append("connections: NEEDS REVIEW")
        else: notes.extend(f"{k}: {v}" for k,v in sorted(connections.items()) if k != "geometry")
        if not _draw_geometry(msp, record, origin): notes.append("geometry: NEEDS REVIEW")
        _add_notes(msp, notes, origin)
    if template_path is not None:
        _apply_template_blocks(doc, msp, template_groups)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)
    return str(out_path)


def render_loop_dxf(instrument, signals, cables, out_path: str, template_path: str | None = None) -> str:
    instruments = [_mapping(item) for item in _records(instrument)] or [{}]
    signal_records = [_mapping(item) for item in _records(signals)]
    cable_records = [_mapping(item) for item in _records(cables)]
    doc = _document(template_path)
    msp = doc.modelspace()
    template_groups = {"BUBBLE": [], "JB_TERMINAL": [], "CABLE_ENTRY": []}
    for record in instruments:
        tag = record.get("tag")
        related_signals = [s for s in signal_records if tag is None or (_mapping(s.get("parameters")).get("tag") or s.get("tag")) == tag]
        related_cables = [c for c in cable_records if tag is None or c.get("tag") == tag]
        template_groups["BUBBLE"].append(_template_context(record, *(related_signals[:1]), *(related_cables[:1])))
        template_groups["JB_TERMINAL"].extend(_template_context(jb, record) for jb in _junction_box_rows(record))
    for cable in cable_records:
        template_groups["JB_TERMINAL"].extend(_template_context(jb, cable) for jb in _junction_box_rows(cable))
        template_groups["CABLE_ENTRY"].append(_template_context(cable))
    template_groups["JB_TERMINAL"] = _dedupe_junction_boxes(template_groups["JB_TERMINAL"])
    for index, record in enumerate(instruments):
        origin, tag = _origin(index), record.get("tag")
        notes = [f"INSTRUMENT LOOP: {tag or 'NEEDS REVIEW'}"]
        for field in ("tag", "instrument_type"):
            value = record.get(field)
            notes.append(f"instrument.{field}: {'NEEDS REVIEW' if _missing(value) else value}")
        related_signals = [s for s in signal_records if tag is None or (_mapping(s.get("parameters")).get("tag") or s.get("tag")) == tag]
        related_cables = [c for c in cable_records if tag is None or c.get("tag") == tag]
        if not related_signals: notes.append("signals: NEEDS REVIEW")
        for signal in related_signals:
            for field in ("kind", "protocol"):
                value = signal.get(field)
                notes.append(f"signal.{field}: {'NEEDS REVIEW' if _missing(value) else value}")
            if not _draw_geometry(msp, signal, origin): notes.append("signal.geometry: NEEDS REVIEW")
        if not related_cables: notes.append("cables: NEEDS REVIEW")
        for cable in related_cables:
            for field in ("tag", "from_location", "to_location"):
                value = cable.get(field)
                notes.append(f"cable.{field}: {'NEEDS REVIEW' if _missing(value) else value}")
            if not _draw_geometry(msp, cable, origin): notes.append("cable.geometry: NEEDS REVIEW")
        if not _draw_geometry(msp, record, origin): notes.append("instrument.geometry: NEEDS REVIEW")
        _add_notes(msp, notes, origin)
    if template_path is not None:
        _apply_template_blocks(doc, msp, template_groups)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)
    return str(out_path)
