"""Unit tests for ISA tag parsing."""
from core.ocr import parse_tag


def test_pressure_transmitter_tag():
    parsed = parse_tag("PT-1001")
    assert parsed is not None
    assert parsed["variable"] == "Pressure"
    assert parsed["io_type"] == "AI"


def test_unit_prefix_is_supported():
    parsed = parse_tag("10-FT-2005A")
    assert parsed is not None
    assert parsed["variable"] == "Flow"


def test_high_level_switch_is_discrete_input():
    parsed = parse_tag("LSHH-401")
    assert parsed is not None
    assert parsed["io_type"] == "DI"


def test_invalid_tag_returns_none():
    assert parse_tag("garbage!!") is None


def test_flow_control_valve_is_analog_output():
    parsed = parse_tag("FCV-120")
    assert parsed is not None
    assert parsed["io_type"] == "AO"
