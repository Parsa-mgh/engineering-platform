"""Deterministic signal inference from normalized instrument records."""
from __future__ import annotations

import re

from core.config import RULES
from core.models import Decision, Instrument, Signal


def _instrument_type(instrument: Instrument) -> str:
    explicit = instrument.instrument_type.strip().upper()
    if explicit:
        return explicit
    match = re.match(r"^(?:(?:ESD|SIS)[-_])?([A-Z]+)", instrument.tag.strip().upper())
    return match.group(1) if match else ""


def _subsystem(instrument: Instrument, rules: dict) -> str:
    configured = instrument.subsystem.strip()
    if configured:
        return configured
    tag = instrument.tag.strip().upper()
    prefixes = tuple(rules["safety_prefixes"])
    return rules["safety_subsystem"] if any(tag.startswith(prefix + "-") or tag.startswith(prefix + "_")
                                            for prefix in prefixes) else rules["default_subsystem"]


def infer_signal(instrument: Instrument) -> tuple[Signal, list[Decision]]:
    """Infer signal class and retain an auditable decision for the matched rule."""
    rules = RULES["signal_inference"]
    kind = _instrument_type(instrument)
    subsystem = _subsystem(instrument, rules)
    groups = (
        ("SIG-001", tuple(rules["transmitters"]), rules["transmitter_signal"],
         rules["transmitter_protocol"], (rules["transmitter_signal"],)),
        ("SIG-002", tuple(rules["controllers"]), "+".join(rules["controller_signals"]),
         rules["controller_protocol"], tuple(rules["controller_signals"])),
        ("SIG-003", tuple(rules["switches"]), rules["switch_signal"],
         rules["switch_protocol"], (rules["switch_signal"],)),
        ("SIG-004", tuple(rules["discrete_outputs"]), rules["discrete_output_signal"],
         rules["discrete_output_protocol"], (rules["discrete_output_signal"],)),
        ("SIG-005", tuple(rules["hand_switches"]), rules["hand_switch_signal"],
         rules["hand_switch_protocol"], (rules["hand_switch_signal"],)),
    )
    for rule_id, types, signal_kind, protocol, channels in groups:
        if kind in types:
            signal = Signal(kind=signal_kind, protocol=protocol, subsystem=subsystem,
                            channels=list(channels))
            decision = Decision(
                rule_id=rule_id,
                inputs={"tag": instrument.tag, "instrument_type": kind, "subsystem": subsystem},
                output=signal.to_dict(),
                evidence=[f"instrument type {kind} mapped by {rule_id}"],
                confidence=float(rules["mapped_confidence"]),
            )
            return signal, [decision]

    signal = Signal(kind=rules["unknown_signal"], subsystem=subsystem)
    decision = Decision(
        rule_id="SIG-000",
        inputs={"tag": instrument.tag, "instrument_type": kind, "subsystem": subsystem},
        output=signal.to_dict(),
        evidence=["type not mapped"],
        confidence=float(rules["unknown_confidence"]),
    )
    return signal, [decision]
