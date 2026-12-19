import ezdxf
import pytest
from core.config import template_fingerprint
from core.dxf_writer import LAYERS
from core.models.cable import Cable
from core.models.hookup import Hookup
from core.models.instrument import Instrument
from core.models.signal import Signal
from core.templates_engine.dxf_renderer import render_hookup_dxf, render_loop_dxf, validate_template, default_template_fingerprint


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



def _make_template(path):
    doc = ezdxf.new("R2010")
    for name in ("BUBBLE", "JB_TERMINAL", "CABLE_ENTRY", "TITLE_BLOCK"):
        block = doc.blocks.new(name=name)
        text = block.add_text("{{TAG}}|{{SERVICE}}|{{CABLE_NO}}|{{CORE_COUNT}}|{{SIGNAL_KIND}}|{{LOOP_NO}}|{{PANEL}}|{{DOC_NO}}|{{REV}}")
        text.dxf.layer = "ANNOTATIONS"
    title = doc.blocks["TITLE_BLOCK"]
    title.add_text("{{DOC_NO}}").dxf.layer = "ANNOTATIONS"
    doc.saveas(path)


def test_template_blocks_clone_and_replace_placeholders(tmp_path):
    template, output = tmp_path / "template.dxf", tmp_path / "rendered.dxf"
    _make_template(template)
    instruments = [
        Instrument(tag="PT-101", instrument_type="PT", service="Pressure",
                   attributes={"junction_boxes": ["JB-01"], "loop_no": "L-101", "panel": "DCS", "doc_no": "DWG-1", "rev": "A"}),
        Instrument(tag="TT-102", instrument_type="TT", service="Temperature",
                   attributes={"junction_boxes": ["JB-02"], "loop_no": "L-102"}),
    ]
    signals = [Signal(kind="AI", protocol="HART", parameters={"tag": "PT-101"})]
    cables = [
        Cable(tag="CB-101", cores=2, from_location="JB-01", to_location="DCS",
              attributes={"junction_box": "JB-01"}),
        Cable(tag="CB-102", cores=4, from_location="JB-02", to_location="DCS",
              attributes={"junction_box": "JB-02"}),
    ]
    render_loop_dxf(instruments, signals, cables, str(output), str(template))
    doc = ezdxf.readfile(output)
    names = [item.dxf.name for item in doc.modelspace().query("INSERT")]
    assert sum(name.startswith("_RENDER_BUBBLE_") for name in names) == 2
    assert sum(name.startswith("_RENDER_JB_TERMINAL_") for name in names) == 2
    assert sum(name.startswith("_RENDER_CABLE_ENTRY_") for name in names) == 2
    assert names.count("TITLE_BLOCK") == 1
    texts = []
    for block in doc.blocks:
        texts.extend(entity.dxf.text for entity in block if entity.dxftype() == "TEXT")
    texts.extend(entity.dxf.text for entity in doc.modelspace().query("TEXT"))
    texts.extend(entity.text for entity in doc.modelspace().query("MTEXT"))
    texts.extend(entity.text for block in doc.blocks for entity in block if entity.dxftype() == "MTEXT")
    assert any("PT-101" in value and "Pressure" in value for value in texts)
    assert any("NEEDS REVIEW" in value for value in texts)
    assert not any("{{" in value for value in texts)
    first_count = len(list(doc.modelspace()))
    second = tmp_path / "rendered-again.dxf"
    render_loop_dxf(instruments, signals, cables, str(second), str(template))
    assert len(list(ezdxf.readfile(second).modelspace())) == first_count


def test_template_hookup_clones_rows_and_template_none_stays_supported(tmp_path):
    template, output = tmp_path / "hookup-template.dxf", tmp_path / "hookup-template-output.dxf"
    _make_template(template)
    hookups = [
        Hookup(tag="PT-201", hookup_type="HK-PT",
               connections={"junction_boxes": ["JB-20"], "cables": [{"tag": "CB-20", "cores": 2}]}),
        Hookup(tag="PT-202", hookup_type="HK-PT"),
    ]
    render_hookup_dxf(hookups, str(output), str(template))
    doc = ezdxf.readfile(output)
    names = [item.dxf.name for item in doc.modelspace().query("INSERT")]
    assert sum(name.startswith("_RENDER_BUBBLE_") for name in names) == 2
    assert sum(name.startswith("_RENDER_JB_TERMINAL_") for name in names) == 1
    assert sum(name.startswith("_RENDER_CABLE_ENTRY_") for name in names) == 1
    assert names.count("TITLE_BLOCK") == 1
    plain = tmp_path / "plain.dxf"
    render_hookup_dxf(hookups[0], str(plain), None)
    assert plain.exists()



def test_template_fingerprint_is_eight_hex_chars(tmp_path):
    path = tmp_path / "fingerprint.dxf"
    doc = ezdxf.new("R2010")
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "0"})
    doc.saveas(path)
    fingerprint = template_fingerprint(str(path))
    assert len(fingerprint) == 8
    assert all(character in "0123456789abcdef" for character in fingerprint)


def test_template_fingerprint_ignores_file_mtime_and_volatile_metadata(tmp_path):
    first_path, second_path = tmp_path / "first.dxf", tmp_path / "second.dxf"
    doc = ezdxf.new("R2010")
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "0"})
    doc.saveas(first_path)
    doc.saveas(second_path)
    import os
    os.utime(first_path, (1_600_000_000, 1_600_000_000))
    os.utime(second_path, (1_700_000_000, 1_700_000_000))
    assert template_fingerprint(str(first_path)) == template_fingerprint(str(second_path))


def test_template_fingerprint_changes_when_geometry_changes(tmp_path):
    path = tmp_path / "geometry.dxf"
    doc = ezdxf.new("R2010")
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "0"})
    doc.saveas(path)
    original = template_fingerprint(str(path))
    changed = ezdxf.readfile(path)
    changed.modelspace().add_line((0, 0), (20, 0), dxfattribs={"layer": "0"})
    changed.saveas(path)
    assert template_fingerprint(str(path)) != original


def test_template_validation_rejects_missing_reserved_block(tmp_path):
    path = tmp_path / "missing-bubble.dxf"
    doc = ezdxf.new("R2010")
    for name in ("JB_TERMINAL", "CABLE_ENTRY", "TITLE_BLOCK"):
        doc.blocks.new(name=name)
    doc.saveas(path)
    problems = validate_template(str(path))
    assert any("Missing reserved block: BUBBLE" in problem for problem in problems)
    with pytest.raises(ValueError, match="BUBBLE"):
        render_hookup_dxf({}, str(tmp_path / "rejected.dxf"), str(path))


def test_template_validation_reports_unknown_annotation_placeholder(tmp_path):
    path = tmp_path / "unknown-placeholder.dxf"
    _make_template(path)
    doc = ezdxf.readfile(path)
    doc.blocks["BUBBLE"].add_text(
        "{{UNKNOWN_FIELD}}", dxfattribs={"layer": "ANNOTATIONS"}
    )
    doc.saveas(path)
    problems = validate_template(str(path))
    assert any("{{UNKNOWN_FIELD}}" in problem for problem in problems)



def test_default_dxf_template_fingerprint_is_stable():
    assert default_template_fingerprint() == default_template_fingerprint()



def test_template_validation_reports_unknown_modelspace_annotation_placeholder(tmp_path):
    path = tmp_path / "unknown-modelspace-placeholder.dxf"
    _make_template(path)
    doc = ezdxf.readfile(path)
    doc.modelspace().add_text(
        "{{UNKNOWN_MODELSPACE_FIELD}}", dxfattribs={"layer": "ANNOTATIONS"}
    )
    doc.saveas(path)
    problems = validate_template(str(path))
    assert any("{{UNKNOWN_MODELSPACE_FIELD}}" in problem for problem in problems)
