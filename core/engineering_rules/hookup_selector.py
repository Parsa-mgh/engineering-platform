"""Pure instrument hookup selection rules."""
from __future__ import annotations
from core.config import RULES
from core.models import Decision, Hookup, Instrument


def select_hookup(instrument: Instrument, service: str | None = None) -> tuple[Hookup, list[Decision]]:
    rules = RULES["hookup_selector"]
    kind = instrument.instrument_type.strip().upper()
    service_name = (service if service is not None else instrument.service).strip().lower()
    phase = rules["service_phase"].get(service_name)
    orientation = rules["phase_orientation"].get(phase) if phase else None
    known = kind in rules["mounting_types"]
    pressure = instrument.attributes.get("design_pressure")
    manifold = None
    if kind in rules["manifold_instrument_types"] and isinstance(pressure, (int, float)):
        manifold = rules["five_valve_manifold"] if pressure >= rules["five_valve_pressure_threshold"] else rules["three_valve_manifold"]
    air = rules["air_consumption"].get(kind)
    mounting = rules["mounting_types"].get(kind)
    typical = rules["typical_refs"].get(kind) if known and orientation else None
    hookup = Hookup(tag=instrument.tag, hookup_type=typical or "", connections={"tapping_orientation":orientation,
        "manifold":manifold,"air_required":(air is not None if known else None),"air_consumption":air,"mounting_type":mounting},
        attributes={"service":service_name or None,"phase":phase,"typical_ref":typical})
    mapped, unknown = rules["mapped_confidence"], rules["unknown_confidence"]
    decisions = [
        Decision("HOK-001", {"service":service_name,"phase":phase}, {"tapping_orientation":orientation}, ["phase orientation selected"] if orientation else ["unknown phase; not inferred"], float(mapped if known and orientation else unknown)),
        Decision("HOK-002", {"instrument_type":kind,"design_pressure":pressure}, {"manifold":manifold}, ["configured pressure threshold applied"] if manifold else ["insufficient manifold data"], float(mapped if manifold else unknown)),
        Decision("HOK-003", {"instrument_type":kind}, {"air_required":air is not None,"air_consumption":air}, ["configured air consumption"] if air is not None else ["air consumption not configured"], float(mapped if air is not None else unknown)),
        Decision("HOK-004", {"instrument_type":kind}, {"mounting_type":mounting,"typical_ref":typical}, ["mounting selected from type table"] if mounting else ["unknown type; no typical ref invented"], float(mapped if mounting else unknown)),
    ]
    if not known:
        hookup.attributes["typical_ref"] = None
    return hookup, decisions
