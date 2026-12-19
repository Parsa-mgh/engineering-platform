from openpyxl import load_workbook

from core.templates_engine.excel_renderer import render_workbook


SHEETS = (
    "Cover", "Instrument Index", "IO List", "Cause & Effect",
    "Cable Schedule", "Hook-up", "Alarm & Trip", "Line List",
    "Equipment List", "Document Graph", "Decisions", "Revision Log", "Guide",
)


def _fake_model():
    return {
        "metadata": {"PROJECT": "Unit 100", "REV": "A"},
        "instruments": [{"tag": "PT-101", "instrument_type": "PT", "variable": "Pressure",
                         "service": "Fuel gas", "subsystem": "DCS"}],
        "signals": [{"kind": "AI", "protocol": "4-20mA HART", "subsystem": "DCS",
                     "channels": ["AI"]}],
        "cables": [{"tag": "PT-101", "cable_type": "Instrument pair", "cores": 2,
                    "pairs": 1, "length_m": 120.5, "attributes": {"size": "1.0 mm2"}}],
        "hookups": [{"tag": "PT-101", "hookup_type": "HK-PT-TYP",
                     "connections": {"tapping_orientation": "side"}}],
        "cause_effect": {"rows": [{"cause_tag": "PSH-101", "cause_type": "alarm",
                                   "effect": "alarm only", "logic": "OR", "sil": None}]},
        "docgraph": {"nodes": [{"id": "INST_INDEX", "code": "PR-001", "title": "Instrument Index"}],
                     "edges": [{"from": "INST_INDEX", "to": "IO_LIST", "rel": "derives"}]},
        "lines": [{"line_number": "6-PG-101-A1", "service": "Process gas", "size": 6}],
        "equipment": [{"tag": "P-101", "equipment_type": "PUMP", "description": "Feed pump"}],
        "decisions": [
            {"rule_id": "SIG-001", "inputs": {"tag": "PT-101"},
             "output": {"kind": "AI"}, "evidence": ["Mapped from type"],
             "confidence": 1.0},
            {"rule_id": "CE-001", "inputs": {"cause_tag": "PSH-101"},
             "output": {"cause_type": "alarm"}, "evidence": ["Cause tag mapping"],
             "confidence": 1.0},
            {"rule_id": "CE-001", "inputs": {"cause_tag": "PSH-101"},
             "output": {"cause_type": "alarm"}, "evidence": ["Cause tag mapping"],
             "confidence": 1.0},
        ],
        "revisions": [{"revision_id": "REV-001", "revision": "A", "status": "issued"}],
    }


def test_render_workbook_creates_all_sheets_and_preserves_input_row_counts(tmp_path):
    model = _fake_model()
    path = tmp_path / "engineering.xlsx"
    render_workbook(model, str(path))

    workbook = load_workbook(path, data_only=False)
    try:
        assert set(workbook.sheetnames) == set(SHEETS)
        expected = {
            "Cover": len(model["metadata"]),
            "Instrument Index": len(model["instruments"]),
            "IO List": len(model["signals"]),
            "Cause & Effect": len(model["cause_effect"]["rows"]),
            "Cable Schedule": len(model["cables"]),
            "Hook-up": len(model["hookups"]),
            "Alarm & Trip": len(model["cause_effect"]["rows"]),
            "Line List": len(model["lines"]),
            "Equipment List": len(model["equipment"]),
            "Document Graph": len(model["docgraph"]["nodes"]) + len(model["docgraph"]["edges"]),
            "Decisions": len(model["decisions"]),
            "Revision Log": len(model["revisions"]),
            "Guide": 6,
        }
        for name, count in expected.items():
            sheet = workbook[name]
            assert sheet.cell(1, 1).value is not None
            assert sheet.max_row == count + 1
            assert sheet.freeze_panes == "A2"
            assert sheet.auto_filter.ref is not None
    finally:
        workbook.close()


def test_missing_values_render_as_needs_review_and_decisions_match_input(tmp_path):
    model = _fake_model()
    model["instruments"][0]["variable"] = None
    path = tmp_path / "review.xlsx"
    render_workbook(model, str(path))

    workbook = load_workbook(path, data_only=False)
    try:
        assert workbook["Instrument Index"]["C2"].value == "NEEDS REVIEW"
        assert workbook["Cause & Effect"]["E2"].value == "NEEDS REVIEW"
        assert workbook["Decisions"].max_row == len(model["decisions"]) + 1
        assert workbook["Decisions"]["A2"].value == model["decisions"][0]["rule_id"]
        assert workbook["Decisions"].max_row == len(model["decisions"]) + 1
        decision_ids = [workbook["Decisions"].cell(row, 1).value
                        for row in range(2, workbook["Decisions"].max_row + 1)]
        assert decision_ids.count("CE-001") == 2
        guide_notes = " ".join(
            str(workbook["Guide"].cell(row, 2).value)
            for row in range(2, workbook["Guide"].max_row + 1)
        )
        for table_name in (
            "cause_effect.cause_detection", "cause_effect.effect_mapping",
            "cause_effect.sil_mapping", "cause_effect.logic_selection",
        ):
            assert table_name in guide_notes
        assert "NOT an execution basis" in guide_notes
        assert "Design Basis" in guide_notes
    finally:
        workbook.close()


def test_sheets_subset_renders_only_selected_sheets(tmp_path):
    output = tmp_path / "subset.xlsx"
    render_workbook(_fake_model(), str(output), sheets=["Instrument Index", "IO List"])
    workbook = load_workbook(output, data_only=False)
    try:
        assert workbook.sheetnames == ["Instrument Index", "IO List"]
        assert workbook["Instrument Index"]["A2"].value == "PT-101"
    finally:
        workbook.close()


def test_doc_id_selects_configured_sheets_when_sheets_is_none(tmp_path):
    output = tmp_path / "hookup.xlsx"
    render_workbook(_fake_model(), str(output), doc_id="HOOKUP")
    workbook = load_workbook(output, data_only=False)
    try:
        assert workbook.sheetnames == ["Hook-up"]
    finally:
        workbook.close()


def test_template_mode_uses_existing_placeholder_convention(tmp_path):
    from core.template import build_default_template

    template = tmp_path / "template.xlsx"
    output = tmp_path / "filled.xlsx"
    build_default_template(str(template))
    model = _fake_model()
    render_workbook(model, str(output), str(template))

    workbook = load_workbook(output, data_only=False)
    try:
        assert workbook["Cover"]["B2"].value == "Unit 100"
        assert workbook["Instruments"]["A2"].value == "PT-101"
        assert workbook["Instruments"]["B2"].value == "PT"
    finally:
        workbook.close()
