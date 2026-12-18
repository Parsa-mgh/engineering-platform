"""Pure, deterministic Cause & Effect matrix inference."""
from __future__ import annotations

import json
from typing import Any

from core.config import RULES
from core.models.cause_effect import CauseEffectMatrix, CauseEffectRow
from core.models.decision import Decision
from core.models.instrument import Instrument
from core.models.signal import Signal


PROVISIONAL_EVIDENCE = "provisional value from RULES"


def _value(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


def _instrument_type(instrument: Instrument, cause_tags: tuple[str, ...]) -> str:
    explicit = instrument.instrument_type.strip().upper()
    if explicit:
        return explicit
    segments = instrument.tag.strip().upper().replace("_", "-").split("-")
    return next((segment for segment in segments if segment in cause_tags), "")


def _subsystem(instrument: Instrument, signal: Signal | None, rules: dict) -> str:
    configured = instrument.subsystem.strip().upper()
    if configured:
        return configured
    signal_subsystem = signal.subsystem.strip().upper() if signal else ""
    if signal_subsystem:
        return signal_subsystem
    segments = set(instrument.tag.strip().upper().replace("_", "-").replace("/", "-").split("-"))
    if segments.intersection({"ESD", "SIS"}):
        return "ESD/SIS"
    return ""


def _equipment_for(instrument: Instrument, equipment: Any) -> Any:
    if equipment is None:
        return None
    equipment_tag = str(instrument.attributes.get("equipment_tag", "")).strip()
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
            if equipment_tag and str(_value(item, "tag", "")).strip() == equipment_tag:
                return item
        return None
    return equipment


def _flatten_unique(rows: list[CauseEffectRow]) -> list[Decision]:
    flattened = []
    seen = set()
    for row in rows:
        for decision in row.decisions:
            key = json.dumps(decision.to_dict(), sort_keys=True, separators=(",", ":"))
            if key not in seen:
                seen.add(key)
                flattened.append(decision)
    return flattened


def build_cause_effect(
    instruments: list[Instrument],
    signals: list[Signal],
    equipment: Any = None,
) -> tuple[CauseEffectMatrix, list[Decision]]:
    """Build auditable alarm/trip rows without inventing missing engineering data."""
    rules = RULES["cause_effect"]
    cause_tags = tuple(rules["cause_tags"])
    safety_subsystems = {value.upper() for value in rules["safety_subsystems"]}
    mapped_confidence = float(rules["mapped_confidence"])
    unknown_confidence = float(rules["unknown_confidence"])
    candidates = []

    for index, instrument in enumerate(instruments):
        signal = signals[index] if index < len(signals) else None
        kind = _instrument_type(instrument, cause_tags)
        subsystem = _subsystem(instrument, signal, rules)
        is_trip = subsystem in safety_subsystems
        is_alarm = kind in cause_tags
        if is_trip or is_alarm:
            candidates.append((instrument, kind, subsystem, "trip" if is_trip else "alarm"))

    effect_rules = rules["effect_mapping"]
    sil_rules = {
        "by_prefix": rules["sil_by_prefix"],
        "min": rules["sil_min"],
        "max": rules["sil_max"],
        "source": rules["sil_source"],
    }
    logic_rules = rules["logic_selection"]
    prepared = []

    for instrument, kind, subsystem, cause_type in candidates:
        related = _equipment_for(instrument, equipment)
        equipment_type = str(
            _value(
                related,
                "equipment_type",
                _value(related, "type", instrument.attributes.get("equipment_type", "")),
            )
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
            [f"cause tag/subsystem classified; {PROVISIONAL_EVIDENCE} (source={rules['cause_source']})"],
            mapped_confidence,
        )
        ce002 = Decision(
            "CE-002",
            {"tag": instrument.tag, "subsystem": subsystem, "equipment_type": equipment_type or None},
            {"effect": effect},
            [f"effect resolved from equipment/subsystem mapping; {PROVISIONAL_EVIDENCE} "
             f"(source={effect_rules['source']})" if not unknown_effect else
             f"no matching effect mapping; {PROVISIONAL_EVIDENCE} (source={effect_rules['source']})"],
            mapped_confidence if not unknown_effect else unknown_confidence,
        )

        sil = None
        tag = instrument.tag.strip().upper()
        for prefix, level in sil_rules["by_prefix"].items():
            if tag.startswith(prefix):
                candidate_level = int(level)
                if int(sil_rules["min"]) <= candidate_level <= int(sil_rules["max"]):
                    sil = candidate_level
                break
        ce003 = Decision(
            "CE-003",
            {"tag": instrument.tag},
            {"sil": sil},
            [f"SIL prefix evaluated; {PROVISIONAL_EVIDENCE} (source={sil_rules['source']})"],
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
        item["decisions"].append(Decision(
            "CE-004",
            {"effect": item["effect"], "cause_count": count},
            {"logic": logic},
            [f"logic selected by cause-count thresholds; {PROVISIONAL_EVIDENCE} "
             f"(source={logic_rules['source']})"],
            mapped_confidence,
        ))
        if item["needs_review"]:
            item["decisions"].append(Decision(
                "CE-005",
                {"cause_tag": item["instrument"].tag, "effect": item["effect"]},
                {"effect": "UNKNOWN", "needs_review": True},
                [f"unknown effect requires review; {PROVISIONAL_EVIDENCE} "
                 f"(source={effect_rules['source']})"],
                unknown_confidence,
            ))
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
    return matrix, _flatten_unique(rows)
