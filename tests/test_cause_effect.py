import pytest

from core.models.instrument import Instrument
from core.models.signal import Signal
from core.models.cause_effect import CauseEffectMatrix
from core.engineering_rules.cause_effect_engine import build_cause_effect


def test_ce_001_detects_alarm_and_safety_trip_causes():
    instruments = [
        Instrument("PSH-101", "PSH"),
        Instrument("SIS-ESD-201", "PT", subsystem="ESD/SIS"),
    ]
    matrix, decisions = build_cause_effect(instruments, [])
    assert [row.cause_type for row in matrix.rows] == ["alarm", "trip"]
    assert all(any(item.rule_id == "CE-001" for item in row.decisions) for row in matrix.rows)
    assert all(item.confidence == 1.0 for item in decisions if item.rule_id == "CE-001")


def test_ce_002_maps_effect_from_related_equipment():
    instrument = Instrument("PSH-101", "PSH", attributes={"equipment_tag": "P-101"})
    matrix, decisions = build_cause_effect(
        [instrument], [], equipment={"P-101": {"equipment_type": "PUMP"}}
    )
    assert matrix.rows[0].effect == "stop pump"
    assert next(item for item in decisions if item.rule_id == "CE-002").confidence == 1.0


def test_ce_003_uses_tag_prefix_and_returns_none_without_sufficient_data():
    instruments = [
        Instrument("SIS-PSH-101", "PSH", subsystem="ESD/SIS"),
        Instrument("PSH-102", "PSH"),
    ]
    matrix, decisions = build_cause_effect(instruments, [])
    assert [row.sil for row in matrix.rows] == [2, None]
    sil_decisions = [item for item in decisions if item.rule_id == "CE-003"]
    assert [item.confidence for item in sil_decisions] == [1.0, 0.0]


def test_ce_004_selects_logic_from_cause_count():
    instruments = [Instrument("PSH-101", "PSH"), Instrument("LSH-101", "LSH")]
    matrix, decisions = build_cause_effect(instruments, [], equipment={"equipment_type": "ALARM"})
    assert [row.logic for row in matrix.rows] == ["AND", "AND"]
    assert all(item.confidence == 1.0 for item in decisions if item.rule_id == "CE-004")


def test_ce_005_unknown_effect_requires_review_with_zero_confidence():
    matrix, decisions = build_cause_effect([Instrument("PSH-101", "PSH")], [])
    assert matrix.rows[0].effect == "UNKNOWN"
    assert matrix.rows[0].needs_review is True
    decision = next(item for item in decisions if item.rule_id == "CE-005")
    assert decision.confidence == 0.0


def test_cause_effect_matrix_round_trip():
    matrix, _ = build_cause_effect([Instrument("PSH-101", "PSH")], [])
    restored = CauseEffectMatrix.from_dict(matrix.to_dict())
    assert restored.to_dict() == matrix.to_dict()


def test_ce_004_selects_two_out_of_three_for_three_causes():
    instruments = [
        Instrument("PSH-101", "PSH"),
        Instrument("LSH-101", "LSH"),
        Instrument("TSH-101", "TSH"),
    ]
    matrix, _ = build_cause_effect(instruments, [], equipment={"equipment_type": "ALARM"})
    assert [row.logic for row in matrix.rows] == ["2oo3", "2oo3", "2oo3"]
