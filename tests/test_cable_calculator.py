from core.engineering_rules.cable_calculator import build_cables
from core.models import Signal


def pick(ds, rule):
    return next(d for d in ds if d.rule_id == rule)


def test_cbl_001_type_mapping():
    cables, ds = build_cables([Signal("AI", subsystem="DCS", parameters={"tag":"PT1"})], {"PT1":10})
    assert cables[0].cable_type and pick(ds,"CBL-001").confidence > 0


def test_cbl_002_core_reserve():
    cables, ds = build_cables([Signal("AI", parameters={"tag":"PT2"})], {"PT2":10})
    assert cables[0].cores > 0 and pick(ds,"CBL-002").output["cores"] == cables[0].cores


def test_cbl_003_safety_segregation():
    cables, ds = build_cables([Signal("AI",subsystem="ESD/SIS",parameters={"tag":"S1"}),Signal("AI",subsystem="DCS",parameters={"tag":"D1"})], {"S1":10,"D1":10})
    assert cables[0].attributes["segregation_group"] != cables[1].attributes["segregation_group"]
    assert pick(ds,"CBL-003").confidence > 0


def test_cbl_004_missing_length():
    cables, ds = build_cables([Signal("AI",parameters={"tag":"PT4"})])
    assert cables[0].attributes["length_m"] is None and pick(ds,"CBL-004").confidence == 0.0


def test_cbl_005_missing_size_review():
    cables, ds = build_cables([Signal("AI",parameters={"tag":"PT5"})], {"PT5":10**9})
    assert cables[0].attributes["size"] is None and cables[0].attributes["needs_review"]
    assert pick(ds,"CBL-005").output["needs_review"]


def test_unknown_kind_no_invented_values():
    cables, ds = build_cables([Signal("MYSTERY",parameters={"tag":"X1"})], {"X1":10})
    assert cables[0].attributes["signal_kind"] == "UNKNOWN" and cables[0].cable_type == ""
    assert cables[0].cores == 0 and cables[0].attributes["size"] is None
    assert all(d.confidence == 0.0 for d in ds if d.rule_id in {"CBL-001","CBL-002","CBL-005"})

def test_unknown_kind_zero_confidence_for_every_rule_even_with_length():
    _, ds = build_cables([Signal("MYSTERY", subsystem="DCS", parameters={"tag": "X2"})], {"X2": 10})
    assert all(d.confidence == 0.0 for d in ds)


def test_cable_model_signal_kind_serialization():
    from core.models import Cable

    legacy = Cable.from_dict({"tag": "legacy"})
    assert legacy.signal_kind is None

    explicit = Cable.from_dict({"tag": "explicit", "signal_kind": "AI"})
    assert explicit.signal_kind == "AI"
    assert Cable.from_dict(explicit.to_dict()).to_dict() == explicit.to_dict()
