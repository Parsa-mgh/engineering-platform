import pytest

from core.models import Instrument
from core.engineering_rules.signal_inference import infer_signal


@pytest.mark.parametrize(("instrument_type", "rule_id", "kind", "channels"), [
    ("PT", "SIG-001", "AI", ["AI"]),
    ("FIC", "SIG-002", "AI+AO", ["AI", "AO"]),
    ("PSH", "SIG-003", "DI", ["DI"]),
    ("SOV", "SIG-004", "DO", ["DO"]),
    ("HS", "SIG-005", "DI", ["DI"]),
])
def test_signal_rule_mapping(instrument_type, rule_id, kind, channels):
    signal, decisions = infer_signal(Instrument("101-" + instrument_type + "-1001", instrument_type))
    assert signal.kind == kind
    assert signal.channels == channels
    assert decisions[0].rule_id == rule_id
    assert decisions[0].confidence == 1.0


def test_safety_prefixed_tag_is_assigned_to_safety_subsystem():
    signal, _ = infer_signal(Instrument("SIS-PT-1001", "PT"))
    assert signal.subsystem == "ESD/SIS"


def test_unknown_type_is_not_guessed():
    signal, decisions = infer_signal(Instrument("ZZ-1001", "ZZ"))
    assert signal.kind == "UNKNOWN"
    assert decisions[0].confidence == 0.0
    assert decisions[0].evidence == ["type not mapped"]
