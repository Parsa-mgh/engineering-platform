"""Measurement-only audit of extractor fields against generator contracts."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import EXTRACTION, GENERATION
from core import extraction_bridge
from core.deliverable_generator import generate, supported_families
from scripts.run_demo_pipeline import build_demo_extracted

OUT_DIR = ROOT / "out"

# These are the collections each existing generator actually consumes.
_SOURCE_COLLECTIONS = {
    "instrument_index": ("tags",),
    "io_list": ("tags",),
    "cable_schedule": ("tags",),
    "cause_effect": ("tags",),
    "alarm_trip": ("tags",),
    "loop_sketch": ("tags",),
    "hookup": ("tags",),
    "fg_cause_effect": ("tags",),
    "fg_io_list": ("tags",),
    "fg_cable_schedule": ("tags",),
    "telecom_cable_schedule": ("tags",),
    "telecom_load_list": ("equipment", "tags"),
    "telecom_device_list": ("equipment", "tags"),
    "load_list": ("equipment", "tags"),
    "electrical_cable_schedule": ("tags",),
    "motor_list": ("equipment", "tags"),
    "line_list": ("lines",),
    "equipment_list": ("equipment",),
    "valve_list": ("tags",),
    "mto": ("equipment", "lines"),
}

# Generator-side aliases are included only to identify a real naming bridge.
_ALIASES = {
    "type": ("instrument_type", "equipment_type"),
    "signal_kind": ("io_type", "signal"),
    "cause_tag": ("from_tag", "tag"),
    "effect_tag": ("to_tag",),
    "item": ("material", "description", "tag"),
    "tag": ("line_number",),
}


def _extractor_field_sets() -> dict[str, list[str]]:
    """Probe the bridge's real record builders; do not duplicate their schemas."""
    tag = extraction_bridge._tag_record({"tag": "PT-101"}, 1)
    if tag is None:
        raise RuntimeError("Extractor tag probe did not produce a record")
    tags = [tag]
    extraction_bridge._attach_native_service(tags, {1: "PT-101 water pressure"})
    lines, equipment = extraction_bridge._records_from_native_lines(
        {1: "6-P-101 process line connected to P-201"}
    )
    return {
        "tags": sorted(tags[0].keys()),
        "lines": sorted(set().union(*(row.keys() for row in lines)) if lines else set()),
        "equipment": sorted(set().union(*(row.keys() for row in equipment)) if equipment else set()),
    }


def _matrix(field_sets: dict[str, list[str]]) -> dict[str, Any]:
    by_generator = {}
    family_codes: dict[str, list[str]] = {}
    for code in supported_families():
        generator = GENERATION["DELIVERABLE_FAMILIES"][code]
        family_codes.setdefault(generator, []).append(code)

    for generator, required_fields in GENERATION["REQUIRED_INPUTS"].items():
        collections = _SOURCE_COLLECTIONS.get(generator, ())
        emitted = set().union(*(set(field_sets[name]) for name in collections)) if collections else set()
        fields = []
        for field in required_fields:
            aliases = [name for name in _ALIASES.get(field, ()) if name in emitted]
            if field in emitted:
                status = "yes"
                matched_as = [field]
            elif aliases:
                status = "emitted-under-a-different-name"
                matched_as = aliases
            else:
                status = "no"
                matched_as = []
            fields.append({
                "required_field": field,
                "status": status,
                "matched_emitted_names": matched_as,
                "source_collections": list(collections),
            })
        by_generator[generator] = {
            "family_codes": family_codes.get(generator, []),
            "source_collections": list(collections),
            "fields": fields,
        }
    return by_generator


def audit_contract(extracted: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return field-emission matrix and exact per-family missing-field counts."""
    source = build_demo_extracted() if extracted is None else extracted
    field_sets = _extractor_field_sets()
    matrix = _matrix(field_sets)
    families = {}
    for code in supported_families():
        result = generate(code, source)
        if result is None:
            continue
        required = GENERATION["REQUIRED_INPUTS"][
            GENERATION["DELIVERABLE_FAMILIES"][code]
        ]
        missing_counts: dict[str, int] = {}
        marker = GENERATION["UNKNOWN_MARKER"]
        for row in result["rows"]:
            for field in required:
                if row.get(field) in (None, "", marker):
                    missing_counts[field] = missing_counts.get(field, 0) + 1
        missing_counts = {key: value for key, value in missing_counts.items() if value}
        families[code] = {
            "rows": len(result["rows"]),
            "needs_review": int(result["needs_review"]),
            "missing_fields": missing_counts,
            "review_without_missing_required_fields": max(
                0, int(result["needs_review"]) - sum(
                    1 for row in result["rows"]
                    if any(row.get(field) in (None, "", marker) for field in required)
                )
            ),
        }

    return {
        "mode": "measurement-only",
        "changes_behavior": False,
        "extractor_fields": field_sets,
        "matrix": matrix,
        "families": families,
        "summary": {
            "families": len(families),
            "rows": sum(item["rows"] for item in families.values()),
            "needs_review": sum(item["needs_review"] for item in families.values()),
            "missing_field_counts": {
                field: sum(item["missing_fields"].get(field, 0) for item in families.values())
                for field in sorted({
                    name for item in families.values() for name in item["missing_fields"]
                })
            },
        },
    }


def _print_table(report: dict[str, Any]) -> None:
    print("FAMILY                         ROWS  REVIEW  MISSING FIELDS (count)")
    print("-" * 88)
    for code, item in report["families"].items():
        missing = ", ".join(
            f"{field}:{count}" for field, count in sorted(item["missing_fields"].items())
        ) or "-"
        print(f"{code:<30} {item['rows']:>4}  {item['needs_review']:>6}  {missing}")
    print("-" * 88)
    print(
        f"TOTAL                          {report['summary']['rows']:>4}  "
        f"{report['summary']['needs_review']:>6}"
    )
    print("\nEXTRACTOR FIELD MATRIX")
    for generator, item in report["matrix"].items():
        states = ", ".join(
            f"{field['required_field']}={field['status']}"
            for field in item["fields"]
        )
        print(f"{generator}: {states}")


def main(output_dir: str | Path = OUT_DIR) -> int:
    """Write diagnostics under out/ and always return success (diagnostic posture)."""
    output = Path(output_dir)
    try:
        report = audit_contract()
    except Exception as exc:  # diagnostics must not become a CI behavior gate
        report = {
            "mode": "measurement-only",
            "changes_behavior": False,
            "error": f"{type(exc).__name__}: {exc}",
            "extractor_fields": {},
            "matrix": {},
            "families": {},
            "summary": {},
        }
    try:
        output.mkdir(parents=True, exist_ok=True)
        (output / "contract_audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"AUDIT OUTPUT ERROR: {type(exc).__name__}: {exc}")
        return 0
    if "error" in report:
        print(f"AUDIT DIAGNOSTIC ERROR: {report['error']}")
    else:
        _print_table(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
