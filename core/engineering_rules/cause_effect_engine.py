"""Pure, deterministic Cause & Effect matrix inference."""
from __future__ import annotations

import re
from typing import Any

from core.config import RULES
from core.models.decision import Decision
from core.models.instrument import Instrument
from core.models.signal import Signal
from core.models.cause_effect import CauseEffectMatrix, CauseEffectRow


def _value(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _instrument_type(instrument: Instrument) -> str:
    explicit = instrument.instrument_type.strip().upper()
    if explicit:
        return explicit
    match = re.search(r"(?:^|[-_])([A-Z]+)(?:[-_]|$)", instrument.tag.strip().upper())
    return match.group(1) if match else ""


def _subsystem(instrument: Instrument, signal: Signal | None, rules: dict) -> str:
    configured = instrument.subsystem.strip()
    if configured:
        return configured.upper()
    if signal and signal.subsystem.strip():
        return signal.subsystem.strip().upper()
    tag = instrument.tag.strip().upper()
    segments = set(tag.replace("_", "-").split("-"))
    if segments.intersection({"ESD", "SIS"}):
        return "ESD/SIS"
    return ""


def _equipment_for(instrument: Instrument, equipment: Any) -> Any:
    if equipment is None:
        return None
    attrs = instrument.attributes
    equipment_tag = str(attrs.get("equipment_tag", "")).strip()
    if isinstance(equipment, dict):
        if equipment_tag and equipment_tag in equipment:
            return equipment[equipment_tag]
        if instrument.tag in equipment:
            return equipment[instrument.tag]
        if any(key in equipment for key in ("equipment_type", "type", "tag")):
            return equipment
        return None
    if isinstance(equipment, (list, tuple)):
        for item in equipment:
            tag = str(_value(item, "tag", "")).strip()
            if equipment_tag and tag == equipment_tag:
                return item
        return None
    return equipment


def build_cause_effect(
    instruments: list[Instrument],
    signals: list[Signal],
    equipment: Any = None,
) -> tuple[CauseEffectMatrix, list[Decision]]:
    """Build rows for alarm/trip causes using only configured, auditable mappings."""
    rules = RULES["cause_effect"]
    cause_tags = tuple(rules["cause_tags"])
    safety_subsystems = tuple(value.upper() for value in rules["safety_subsystems"])
    mapped_confidence = float(rules["mapped_confidence"])
    unknown_confidence = float(rules["unknown_confidence"])
    candidates = []

    for index, instrument in enumerate(instruments):
        signal = signals[index] if index < len(signals) else None
        kind = _instrument_type(instrument)
        subsystem = _subsystem(instrument, signal, rules)
        is_trip = subsystem in safety_subsystems
        is_alarm = kind in cause_tags
        if not is_trip and not is_alarm:
            continue
        cause_type = "trip" if is_trip else "alarm"
        candidates.append((instrument, signal, kind, subsystem, cause_type))

    effect_rules = rules["effect_mapping"]
    effect_source = effect_rules["source"]
    sil_source = rules["sil_source"]
    logic_rules = rules["logic_selection"]
    logic_source = logic_rules["source"]
    prepared = []
    decisions: list[Decision] = []

    for instrument, signal, kind, subsystem, cause_type in candidates:
        related = _equipment_for(instrument, equipment)
        equipment_type = str(
            _value(related, "equipment_type", _value(related, "type", instrument.attributes.get("equipment_type", "")))
        ).strip().upper()
        effect = effect_rules["equipment_types"].get(equipment_type)
        if not effect:
            effect = effect_rules["subsystems"].get(subsystem)
        unknown_effect = effect is None
        if unknown_effect:
            effect = "UNKNOWN"

        ce001 = Decision(
            "CE-001",
            {"tag": instrument.tag, "instrument_type": kind, "subsystem": subsystem},
            {"cause_type": cause_type},
            [f"cause tag/subsystem matched configured cause rules; source={rules['cause_source']}"],
            mapped_confidence,
        )
        ce002 = Decision(
            "CE-002",
            {"tag": instrument.tag, "subsystem": subsystem, "equipment_type": equipment_type or None},
            {"effect": effect},
            ([f"effect selected from configured subsystem/equipment mapping; source={effect_source}"]
             if not unknown_effect else
             [f"no configured effect mapping for related equipment/subsystem; source={effect_source}"]),
            unknown_confidence if unknown_effect else mapped_confidence,
        )

        sil = None
        tag = instrument.tag.strip().upper()
        for prefix, level in rules["sil_by_prefix"].items():
            if tag.startswith(prefix):
                candidate_level = int(level)
                if int(rules["sil_min"]) <= candidate_level <= int(rules["sil_max"]):
                    sil = candidate_level
                break
        ce003 = Decision(
            "CE-003",
            {"tag": instrument.tag},
            {"sil": sil},
            ([f"SIL level selected from configured tag prefix; source={sil_source}"]
             if sil is not None else
             [f"tag prefix does not establish a configured SIL level; source={sil_source}"]),
            mapped_confidence if sil is not None else unknown_confidence,
        )
        prepared.append({
            "instrument": instrument,
            "cause_type": cause_type,
            "effect": effect,
            "sil": sil,
            "needs_review": unknown_effect,
            "decisions": [ce001, ce002, ce003],
        })
        decisions.extend((ce001, ce002, ce003))

    effect_counts: dict[str, int] = {}
    for item in prepared:
        effect_counts[item["effect"]] = effect_counts.get(item["effect"], 0) + 1

    rows = []
    for item in prepared:
        count = effect_counts[item["effect"]]
        if count <= int(logic_rules["single_cause_max"]):
            logic = logic_rules["single_logic"]
        elif count <= int(logic_rules["and_cause_max"]):
            logic = logic_rules["and_logic"]
        else:
            logic = logic_rules["voting_logic"]
        logic_decision = Decision(
            "CE-004",
            {"effect": item["effect"], "cause_count": count},
            {"logic": logic},
            [f"logic selected by configured cause-count thresholds; source={logic_source}"],
            mapped_confidence,
        )
        item["decisions"].append(logic_decision)
        decisions.append(logic_decision)

        if item["needs_review"]:
            unknown_decision = Decision(
                "CE-005",
                {"cause_tag": item["instrument"].tag, "effect": item["effect"]},
                {"effect": "UNKNOWN", "needs_review": True},
                [f"effect unresolved; configured unknown-effect policy; source={effect_source}"],
                unknown_confidence,
            )
            item["decisions"].append(unknown_decision)
            decisions.append(unknown_decision)

        rows.append(CauseEffectRow(
            cause_tag=item["instrument"].tag,
            cause_type=item["cause_type"],
            effect=item["effect"],
            logic=logic,
            sil=item["sil"],
            needs_review=item["needs_review"],
            decisions=item["decisions"],
        ))

    matrix = CauseEffectMatrix(
        rows=rows,
        generated_from=sorted({item.tag for item, *_ in candidates}),
    )
    return matrix, decisions
