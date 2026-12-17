from openpyxl import load_workbook

from core.template import build_default_template, fill_template, find_placeholders


def test_default_template_has_expected_placeholders(tmp_path):
    path = tmp_path / "customer.xlsx"
    build_default_template(str(path))
    placeholders = find_placeholders(str(path))
    assert "{{PROJECT}}" in placeholders
    assert "{{REV}}" in placeholders
    assert "{{DATE}}" in placeholders
    assert "{{TAG_ROWS}}" in placeholders


def test_fill_template_replaces_context_and_expands_rows(tmp_path):
    source = tmp_path / "source.xlsx"
    output = tmp_path / "filled.xlsx"
    build_default_template(str(source))
    rows = [
        {"Tag": f"PT-{number}", "Variable": "Pressure", "IO Type": "AI"}
        for number in range(100, 103)
    ]
    fill_template(str(source), str(output), {"PROJECT": "Unit 100"}, rows=rows)

    workbook = load_workbook(output, data_only=False)
    assert workbook["Cover"]["B2"].value == "Unit 100"
    assert [workbook["Instruments"].cell(row, 1).value for row in (2, 3, 4)] == [
        "PT-100", "PT-101", "PT-102"
    ]
    assert workbook["Instruments"]["B2"].value == "Pressure"
    workbook.close()


def test_unknown_placeholder_is_preserved(tmp_path):
    source = tmp_path / "source.xlsx"
    output = tmp_path / "filled.xlsx"
    build_default_template(str(source))
    workbook = load_workbook(source)
    workbook["Cover"]["C1"] = "{{CUSTOM_UNKNOWN}}"
    workbook.save(source)
    workbook.close()

    fill_template(str(source), str(output), {"PROJECT": "Unit 100"})
    workbook = load_workbook(output, data_only=False)
    assert workbook["Cover"]["C1"].value == "{{CUSTOM_UNKNOWN}}"
    workbook.close()
