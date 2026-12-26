"""Pure catalogue-driven engineering deliverable generation from extracted P&ID data."""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from core.config import DOC_CATALOGUE, GENERATION
from core.models import Instrument
from core.models.adapters import instrument_from_extracted
from core.engineering_rules.signal_inference import infer_signal
from core.engineering_rules.cable_calculator import build_cables
from core.engineering_rules.cause_effect_engine import build_cause_effect
from core.engineering_rules.hookup_selector import select_hookup


_FAMILIES = {item["code"]: item for item in DOC_CATALOGUE["FAMILIES"]}


def supported_families() -> list[str]:
    """Return only generator-backed codes that still exist in the built-in catalogue."""
    return [code for code in GENERATION["DELIVERABLE_FAMILIES"] if code in _FAMILIES]


def _dict(value: Any) -> dict:
    if isinstance(value, dict):
        return dict(value)
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return {}


def _tag_value(item: dict, key: str):
    aliases = {
        "type": ("type", "instrument_type", "equipment_type"),
        "signal_kind": ("signal_kind", "io_type", "signal"),
        "cause_tag": ("cause_tag", "from_tag", "tag"),
        "effect_tag": ("effect_tag", "to_tag"),
        "item": ("item", "material", "description", "tag"),
    }
    for name in aliases.get(key, (key,)):
        value = item.get(name)
        if value not in (None, ""):
            return value
    return None


def _source(item: dict) -> list[str]:
    values = []
    for key in ("tag", "from_tag", "to_tag", "cause_tag", "effect_tag", "line_number"):
        value = item.get(key)
        if value not in (None, "") and str(value) not in values:
            values.append(str(value))
    return values


def _missing(row: dict, required: tuple[str, ...]) -> bool:
    marker = GENERATION["UNKNOWN_MARKER"]
    missing = False
    for field in required:
        if row.get(field) in (None, ""):
            row[field] = marker
            missing = True
    row["needs_review"] = missing
    return missing


def _instrument(item: dict) -> Instrument | None:
    try:
        return instrument_from_extracted(item)
    except (TypeError, ValueError):
        return None


def _inferred(item: dict):
    # P&ID-only records carry tags but no independently-derived instrument type.
    # Do not let the generic signal rule recover a type from the tag prefix.
    if item.get("_pid_only_source") and not _tag_value(item, "type"):
        return None, None
    instrument = _instrument(item)
    if instrument is None:
        return None, None
    signal, decisions = infer_signal(instrument)
    signal.parameters["tag"] = instrument.tag
    return signal, decisions


def _tag_rows(extracted: dict, key: str) -> list[dict]:
    values = extracted.get(key, [])
    return [_dict(value) for value in values if isinstance(_dict(value), dict)]


def _build_cause_effect(items: list[dict]) -> dict[str, dict]:
    instruments, signals = [], []
    for item in items:
        instrument = _instrument(item)
        if instrument is None:
            continue
        signal, _ = infer_signal(instrument)
        signal.parameters["tag"] = instrument.tag
        instruments.append(instrument)
        signals.append(signal)
    matrix, _ = build_cause_effect(instruments, signals)
    return {row.cause_tag: row.to_dict() for row in matrix.rows}


def _generate_rows(generator: str, extracted: dict) -> list[dict]:
    tags = _tag_rows(extracted, "tags")
    lines = _tag_rows(extracted, "lines")
    equipment = _tag_rows(extracted, "equipment")
    if generator == "instrument_index":
        result = []
        for item in tags:
            result.append({
                "tag": _tag_value(item, "tag") or "",
                "type": _tag_value(item, "type") or "",
                "service": item.get("service", ""),
                "unit": item.get("unit", ""),
                "subsystem": item.get("subsystem", ""),
                "source": _source(item),
            })
        return result

    if generator in {"io_list", "fg_io_list"}:
        selected = tags if generator == "io_list" else [
            item for item in tags if str(item.get("discipline", item.get("system", ""))).upper() in {"FG", "F&G", "FIRE & GAS"}
        ]
        rows = []
        for item in selected:
            signal, _ = _inferred(item)
            rows.append({
                "tag": item.get("tag", ""),
                "signal_kind": signal.kind if signal else "",
                "protocol": signal.protocol if signal else "",
                "subsystem": signal.subsystem if signal else item.get("subsystem", ""),
                "channels": signal.channels if signal else "",
                "source": _source(item),
            })
        return rows

    if generator in {"cable_schedule", "fg_cable_schedule", "telecom_cable_schedule"}:
        if generator == "fg_cable_schedule":
            selected = [item for item in tags if str(item.get("discipline", item.get("system", ""))).upper() in {"FG", "F&G", "FIRE & GAS"}]
        elif generator == "telecom_cable_schedule":
            selected = [item for item in tags if str(item.get("discipline", item.get("system", ""))).upper() in {"TEL", "TELECOM"}]
        else:
            selected = tags
        signals, source_by_tag, lengths = [], {}, {}
        for item in selected:
            signal, _ = _inferred(item)
            if signal is None:
                continue
            signal.parameters["tag"] = str(item.get("tag", ""))
            signals.append(signal)
            source_by_tag[signal.parameters["tag"]] = item
            if item.get("length_m") not in (None, ""):
                lengths[signal.parameters["tag"]] = item["length_m"]
        cables, _ = build_cables(signals, lengths)
        rows = []
        for cable in cables:
            item = source_by_tag[cable.tag]
            attrs = cable.attributes
            rows.append({
                "tag": cable.tag,
                "signal_kind": cable.signal_kind or "",
                "cable_type": cable.cable_type,
                "cores": cable.cores,
                "shielding": cable.shielding,
                "from_tag": item.get("from_tag", ""),
                "to_tag": item.get("to_tag", ""),
                "length_m": attrs.get("length_m"),
                "size": attrs.get("size"),
                "source": _source(item),
            })
        return rows

    if generator in {"cause_effect", "fg_cause_effect"}:
        selected = tags if generator == "cause_effect" else [
            item for item in tags if str(item.get("discipline", item.get("system", ""))).upper() in {"FG", "F&G", "FIRE & GAS"}
        ]
        engine_rows = _build_cause_effect(selected)
        rows = []
        for item in selected:
            cause = str(_tag_value(item, "cause_tag") or "")
            engine = engine_rows.get(cause, {})
            rows.append({
                "cause_tag": cause,
                "cause_type": engine.get("cause_type", ""),
                "effect_tag": _tag_value(item, "effect_tag") or "",
                "effect": engine.get("effect", ""),
                "logic": engine.get("logic", ""),
                "sil": engine.get("sil"),
                "source": _source(item),
            })
        return rows

    if generator == "alarm_trip":
        return [{
            "tag": item.get("tag", ""), "alarm_type": item.get("alarm_type", ""),
            "setpoint": item.get("setpoint"), "unit": item.get("unit", ""),
            "source": _source(item),
        } for item in tags]

    if generator in {"loop_sketch", "hookup"}:
        rows = []
        for item in tags:
            instrument = _instrument(item)
            signal, _ = _inferred(item)
            hookup = select_hookup(instrument)[0] if instrument is not None else None
            hook = _dict(hookup) if hookup is not None else {}
            rows.append({
                "tag": item.get("tag", ""),
                "type": _tag_value(item, "type") or "",
                "service": item.get("service", ""),
                "signal_kind": signal.kind if signal else "",
                "hookup_type": hook.get("hookup_type", ""),
                "mounting_type": hook.get("mounting_type", ""),
                "tapping_orientation": hook.get("tapping_orientation", ""),
                "source": _source(item),
            })
        return rows

    if generator in {"telecom_load_list", "telecom_device_list", "load_list", "motor_list"}:
        selected = equipment + tags
        if generator.startswith("telecom_"):
            selected = [item for item in selected if str(item.get("discipline", item.get("system", ""))).upper() in {"TEL", "TELECOM"}]
        if generator == "telecom_load_list":
            return [{"tag": item.get("tag", ""), "load": item.get("load"), "unit": item.get("unit", ""), "source": _source(item)} for item in selected]
        if generator == "telecom_device_list":
            return [{"tag": item.get("tag", ""), "type": _tag_value(item, "type") or "", "description": item.get("description", ""), "service": item.get("service", ""), "source": _source(item)} for item in selected]
        if generator == "load_list":
            return [{"tag": item.get("tag", ""), "load": item.get("load"), "unit": item.get("unit", ""), "voltage": item.get("voltage"), "source": _source(item)} for item in selected]
        return [{"tag": item.get("tag", ""), "power_kw": item.get("power_kw"), "voltage": item.get("voltage"), "service": item.get("service", ""), "source": _source(item)} for item in selected]

    if generator in {"line_list", "equipment_list", "valve_list"}:
        selected = lines if generator == "line_list" else (equipment if generator == "equipment_list" else tags)
        if generator == "line_list":
            return [{
                "tag": item.get("tag", item.get("line_number", "")), "service": item.get("service", ""),
                "size": item.get("size"), "rating": item.get("rating"), "material": item.get("material", ""),
                "from_equipment": item.get("from_equipment", ""), "to_equipment": item.get("to_equipment", ""),
                "source": _source(item),
            } for item in selected]
        if generator == "equipment_list":
            return [{
                "tag": item.get("tag", ""), "type": _tag_value(item, "type") or "",
                "description": item.get("description", ""), "service": item.get("service", ""),
                "source": _source(item),
            } for item in selected]
        return [{
            "tag": item.get("tag", ""), "type": _tag_value(item, "type") or "",
            "size": item.get("size"), "rating": item.get("rating"), "service": item.get("service", ""),
            "source": _source(item),
        } for item in selected]

    if generator in {"electrical_cable_schedule", "mto"}:
        selected = tags if generator == "electrical_cable_schedule" else equipment + lines
        if generator == "electrical_cable_schedule":
            return [{
                "tag": item.get("tag", ""), "cable_type": item.get("cable_type", ""),
                "size": item.get("size"), "from_tag": item.get("from_tag", ""),
                "to_tag": item.get("to_tag", ""), "length_m": item.get("length_m"),
                "source": _source(item),
            } for item in selected]
        return [{
            "item": _tag_value(item, "item") or "", "quantity": item.get("quantity"),
            "unit": item.get("unit", ""), "description": item.get("description", ""),
            "source": _source(item),
        } for item in selected]

    return []


def generate(family_code: str, extracted: dict) -> dict | None:
    """Generate bounded, auditable rows. Unknown inputs are marked, never fabricated."""
    generator = GENERATION["DELIVERABLE_FAMILIES"].get(family_code)
    family = _FAMILIES.get(family_code)
    if generator is None or family is None:
        return None
    extracted = extracted if isinstance(extracted, dict) else {}
    rows = _generate_rows(generator, extracted)
    required = tuple(GENERATION["REQUIRED_INPUTS"][generator])
    needs_review = 0
    for row in rows:
        row["source"] = row.get("source") or []
        if _missing(row, required):
            needs_review += 1
        # The cable and C&E engines can flag provisional/unknown outputs themselves.
        if row.get("needs_review") or row.get("size") in (None, "") and "size" in required:
            row["needs_review"] = True
    cap = int(GENERATION["MAX_ROWS_PER_SHEET"])
    notes = []
    if len(rows) > cap:
        rows = rows[:cap]
        notes.append(f"Output capped at {cap} rows; additional extracted records were not emitted.")
    needs_review = sum(bool(row.get("needs_review")) for row in rows)
    if not rows:
        notes.append("No matching extracted source records were available; no rows were fabricated.")
    if generator in {"cause_effect", "fg_cause_effect"}:
        notes.append("Cause/effect mappings and logic from the existing rule engine are provisional and require design-basis confirmation.")
    source_document = extracted.get("source_document")
    if source_document:
        notes.append(f"Source document: {source_document}")
    return {
        "family_code": family_code,
        "rows": rows,
        "columns": list(GENERATION["COLUMNS"][generator]),
        "needs_review": needs_review,
        "notes": notes,
    }
