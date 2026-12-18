from core.engineering_rules.hookup_selector import select_hookup
from core.models import Instrument


def pick(ds, rule):
    return next(d for d in ds if d.rule_id == rule)


def test_hok_001_phase_orientation():
    hookup, ds = select_hookup(Instrument(tag="PT1",instrument_type="PT",service="steam"))
    assert hookup.connections["tapping_orientation"] == "top" and pick(ds,"HOK-001").confidence > 0


def test_hok_002_manifold_threshold():
    low, ld = select_hookup(Instrument(tag="DP1",instrument_type="DPT",attributes={"design_pressure":10}))
    high, hd = select_hookup(Instrument(tag="DP2",instrument_type="DPT",attributes={"design_pressure":100}))
    assert low.connections["manifold"] == "3-valve" and high.connections["manifold"] == "5-valve"
    assert pick(ld,"HOK-002").confidence > 0 and pick(hd,"HOK-002").confidence > 0


def test_hok_003_air_table():
    hookup, ds = select_hookup(Instrument(tag="XV1",instrument_type="XV"))
    assert hookup.connections["air_required"] and hookup.connections["air_consumption"] is not None
    assert pick(ds,"HOK-003").confidence > 0


def test_hok_004_mounting_type():
    hookup, ds = select_hookup(Instrument(tag="PT4",instrument_type="PT",service="gas"))
    assert hookup.connections["mounting_type"] is not None and pick(ds,"HOK-004").confidence > 0


def test_unknown_input_no_typical_or_guessed_values():
    hookup, ds = select_hookup(Instrument(tag="ZZ1",instrument_type="ZZ",service="unknown"))
    assert hookup.attributes["typical_ref"] is None and hookup.hookup_type == ""
    assert hookup.connections["tapping_orientation"] is None and hookup.connections["mounting_type"] is None
    assert pick(ds,"HOK-001").confidence == 0.0 and pick(ds,"HOK-004").confidence == 0.0

def test_unknown_instrument_zero_confidence_even_with_known_service():
    hookup, ds = select_hookup(Instrument(tag="ZZ2", instrument_type="ZZ", service="gas"))
    assert hookup.attributes["typical_ref"] is None
    assert hookup.connections["air_required"] is None
    assert all(d.confidence == 0.0 for d in ds)
