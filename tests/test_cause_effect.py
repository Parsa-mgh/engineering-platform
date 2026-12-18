import json

from core.engineering_rules.cause_effect_engine import build_cause_effect
from core.models.cause_effect import CauseEffectMatrix
from core.models.instrument import Instrument
from core.models.signal import Signal


PROVISIONAL_EVIDENCE = "provisional value from RULES"


def _assert_decision_contract(matrix, decisions):
    flattened = []
    for row in matrix.rows:
        assert row.decisions
        flattened.extend(row.decisions)
    keys = [json.dumps(item.to_dict(), sort_keys=True) for item in decisions]
    assert len(keys) == len(set(keys))
    assert {json.dumps(item.to_dict(), sort_keys=True) for item in flattened} == set(keys)
    assert all(PROVISIONAL_EVIDENCE in evidence
               for item in decisions for evidence in item.evidence)


def test_ce_001_detects_alarm_and_safety_trip_causes():
    instruments = [
        Instrument("PSH-101", "PSH"),
        Instrument("SIS-PT-201", "PT"),
    ]
    signals = [Signal("DI"), Signal("AI", subsystem="SIS")]
    matrix, decisions = build_cause_effect(instruments, signals)
    assert [row.cause_type for row in matrix.rows] == ["alarm", "trip"]
    assert all(any(item.rule_id == "CE-001" for item in row.decisions) for row in matrix.rows)
    _assert_decision_contract(matrix, decisions)


def test_ce_002_maps_effect_from_related_equipment_and_subsystem():
    instrument = Instrument("PSH-101", "PSH", attributes={"equipment_tag": "P-101"})
    matrix, decisions = build_cause_effect(
        [instrument], [], equipment={"P-101": {"equipment_type": "PUMP"}}
    )
    assert matrix.rows[0].effect == "stop pump"
    assert next(item for item in decisions if item.rule_id == "CE-002").confidence == 1.0
    trip = Instrument("SIS-PSH-102", "PSH", subsystem="SIS")
    subsystem_matrix, _ = build_cause_effect([trip], [])
    assert subsystem_matrix.rows[0].effect == "close valve"
    _assert_decision_contract(matrix, decisions)


def test_ce_003_uses_tag_prefix_and_returns_none_without_sufficient_data():
    instruments = [
        Instrument("SIS-PSH-101", "PSH", subsystem="SIS"),
        Instrument("PSH-102", "PSH"),
    ]
    matrix, decisions = build_cause_effect(instruments, [])
    assert [row.sil for row in matrix.rows] == [2, None]
    sil_decisions = [item for item in decisions if item.rule_id == "CE-003"]
    assert [item.confidence for item in sil_decisions] == [1.0, 0.0]
    _assert_decision_contract(matrix, decisions)


def test_ce_004_selects_or_and_and_2oo3_from_cause_count():
    def build(count):
        instruments = [
            Instrument(f"{kind}-{index:03d}", kind)
            for index, kind in enumerate(("PSH", "LSH", "TSH")[:count], start=1)
        ]
        return build_cause_effect(instruments, [], equipment={"equipment_type": "ALARM"})

    one, one_decisions = build(1)
    two, two_decisions = build(2)
    three, three_decisions = build(3)
    assert [row.logic for row in one.rows] == ["OR"]
    assert [row.logic for row in two.rows] == ["AND", "AND"]
    assert [row.logic for row in three.rows] == ["2oo3"] * 3
    for matrix, decisions in ((one, one_decisions), (two, two_decisions), (three, three_decisions)):
        _assert_decision_contract(matrix, decisions)
        assert any(item.rule_id == "CE-004" for item in decisions)


def test_ce_005_unknown_effect_requires_review_with_zero_confidence():
    matrix, decisions = build_cause_effect([Instrument("PSH-101", "PSH")], [])
    row = matrix.rows[0]
    assert row.effect == "UNKNOWN"
    assert row.needs_review is True
    decision = next(item for item in decisions if item.rule_id == "CE-005")
    assert decision.confidence == 0.0
    assert next(item for item in decisions if item.rule_id == "CE-002").confidence == 0.0
    _assert_decision_contract(matrix, decisions)


def test_cause_effect_matrix_round_trip():
    matrix, _ = build_cause_effect(
        [Instrument("PSH-101", "PSH")], [],
        equipment={"equipment_type": "ALARM"},
    )
    restored = CauseEffectMatrix.from_dict(matrix.to_dict())
    assert restored.to_dict() == matrix.to_dict()
