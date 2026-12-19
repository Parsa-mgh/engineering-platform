import ezdxf
from core.dxf_writer import LAYERS
from core.models.cable import Cable
from core.models.hookup import Hookup
from core.models.instrument import Instrument
from core.models.signal import Signal
from core.templates_engine.dxf_renderer import render_hookup_dxf, render_loop_dxf


def test_hookup_dxf_has_layers_and_missing_field_note(tmp_path):
    path = tmp_path / "hookup.dxf"
    hookup = Hookup(tag="PT-101", hookup_type="", materials=["SS316"], connections={
        "process": "1/2 in", "geometry": [{"type": "line", "start": [0, 0], "end": [100, 0]}]})
    render_hookup_dxf(hookup, str(path))
    doc = ezdxf.readfile(path)
    assert set(LAYERS).issubset({layer.dxf.name for layer in doc.layers})
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    assert "hookup_type: NEEDS REVIEW" in texts
    assert len(list(doc.modelspace())) >= 2


def test_loop_dxf_is_valid_and_deterministic_by_entity_count(tmp_path):
    first, second = tmp_path / "loop-a.dxf", tmp_path / "loop-b.dxf"
    instrument = Instrument(tag="PT-101", instrument_type="PT")
    signals = [Signal(kind="AI", protocol="4-20mA HART", parameters={"tag": "PT-101"})]
    cables = [Cable(tag="PT-101", from_location="JB-01", to_location="DCS-MARSH")]
    render_loop_dxf(instrument, signals, cables, str(first))
    render_loop_dxf(instrument, signals, cables, str(second))
    a, b = ezdxf.readfile(first), ezdxf.readfile(second)
    assert set(LAYERS).issubset({layer.dxf.name for layer in a.layers})
    assert set(LAYERS).issubset({layer.dxf.name for layer in b.layers})
    assert len(list(a.modelspace())) == len(list(b.modelspace()))
    assert "instrument.geometry: NEEDS REVIEW" in [e.dxf.text for e in a.modelspace().query("TEXT")]


def test_geometry_uses_scan2cad_scale_and_y_inversion(tmp_path):
    path = tmp_path / "coordinates.dxf"
    hookup = Hookup(tag="PT-101", hookup_type="HK-PT", attributes={
        "geometry": [{"type": "line", "start": [0, 10], "end": [100, 20]}]})
    render_hookup_dxf(hookup, str(path))
    doc = ezdxf.readfile(path)
    line = next(iter(doc.modelspace().query("LINE")))
    assert line.dxf.start.x == 0
    assert line.dxf.start.y < 0
    assert line.dxf.end.x > line.dxf.start.x
    assert line.dxf.end.y < line.dxf.start.y
