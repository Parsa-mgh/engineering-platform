"""Pure cable selection rules."""
from __future__ import annotations
from math import ceil
from core.config import RULES
from core.models import Cable, Decision, Signal


def build_cables(signals: list[Signal], lengths: dict[str, float] | None = None) -> tuple[list[Cable], list[Decision]]:
    rules = RULES["cable_calculator"]
    lengths = lengths or {}
    cables, decisions = [], []
    for index, signal in enumerate(signals):
        tag = str(signal.parameters.get("tag") or signal.parameters.get("instrument_tag") or f"UNASSIGNED-{index + 1}")
        cable = Cable(tag=tag, signal_kind=signal.kind)
        legacy_signal_kind_fallback = cable.signal_kind is None
        kind = (cable.signal_kind or signal.kind or "").strip().upper()
        subsystem = signal.subsystem.strip().upper()
        known = kind in rules["core_counts"]
        base = rules["core_counts"].get(kind)
        reserve = rules["reserve_percent"]
        cores = ceil(base * (1 + reserve / rules["percent_base"])) if base is not None else None
        length = lengths.get(tag)
        size = next((b["size"] for b in rules["size_bands"] if known and length is not None and length <= b["max_length"]), None)
        review = size is None or not known
        group = "ESD/SIS" if subsystem in rules["safety_subsystems"] else "DCS"
        cable.cable_type = rules["cable_types"].get(kind, "")
        cable.cores = cores or 0
        cable.shielding = rules["shielding"].get(kind, "")
        cable.attributes = {"signal_kind": kind if known else rules["unknown_signal_kind"],
            "subsystem": subsystem or None, "segregation_group": group, "length_m": length,
            "reserve_percent": reserve if known else None, "size": size, "needs_review": review})
        cables.append(cable)
        mapped, unknown, review_conf = rules["mapped_confidence"], rules["unknown_confidence"], rules["review_confidence"]
        decisions.extend([
            Decision("CBL-001", {"tag":tag,"kind":kind,"subsystem":subsystem}, {"cable_type":cable.cable_type or None,"shielding":cable.shielding or None},
                     (["signal_kind missing; legacy Signal.kind fallback used"] if legacy_signal_kind_fallback else []) +
                     (["signal kind mapped"] if known else ["unknown kind; not inferred"]),
                     float(mapped if known else unknown)),
            Decision("CBL-002", {"tag":tag,"base_cores":base,"reserve_percent":reserve}, {"cores":cores}, ["configured reserve applied"] if known else ["core count unavailable"], float(mapped if known else unknown)),
            Decision("CBL-003", {"tag":tag,"subsystem":subsystem}, {"segregation_group":group}, ["ESD/SIS and DCS assigned to distinct groups"], float(mapped if known and subsystem else unknown)),
            Decision("CBL-004", {"tag":tag,"length_m":length}, {"length_m":length}, ["caller supplied length"] if length is not None else ["length missing; not estimated"], float(mapped if known and length is not None else unknown)),
            Decision("CBL-005", {"tag":tag,"length_m":length}, {"size":size,"needs_review":review}, ["size selected from configured table"] if size else ["insufficient sizing data; review required"], float(unknown if not known else mapped if size else review_conf)),
        ])
    return cables, decisions
