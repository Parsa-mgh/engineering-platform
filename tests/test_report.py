from openpyxl import Workbook, load_workbook
from fastapi.testclient import TestClient
import fitz

from api.main import app
from core import store
from core.report import build_deliverable

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _template(path, include_marker=True):
    workbook = Workbook()
    sheet = workbook.active
    for column, heading in enumerate(("TAG", "CHANGE_TYPE", "FIELD", "OLD_VALUE", "NEW_VALUE"), 1):
        sheet.cell(1, column, heading)
    sheet["A2"] = "{{TAG_ROWS}}" if include_marker else "No rows"
    sheet["G1"] = "{{PROJECT}}"
    sheet["G2"] = "{{REVISION}}"
    workbook.save(path)
    workbook.close()


def test_build_deliverable_fills_meta_and_change_rows(tmp_path):
    template, output = tmp_path / "template.xlsx", tmp_path / "deliverable.xlsx"
    _template(template)
    diff = {
        "added": [{"tag": "101-PT-203", "variable": "Pressure", "io_type": "AI"}],
        "removed": [],
        "modified": [{"tag": "101-FT-204", "changes": {"io_type": ["AI", "AO"]}}],
    }
    build_deliverable(diff, template, output, {"PROJECT": "Demo Plant", "REVISION": "B"})
    workbook = load_workbook(output, data_only=False)
    sheet = workbook.active
    values = [cell.value for row in sheet.iter_rows() for cell in row]
    assert "Demo Plant" in values and "B" in values
    assert sheet["A2"].value == "101-PT-203"
    assert sheet["A4"].value == "101-FT-204"
    assert sum(1 for row in range(2, 10) if sheet.cell(row, 1).value) == 3
    workbook.close()


def test_build_deliverable_requires_tag_rows_marker(tmp_path):
    template = tmp_path / "missing.xlsx"
    _template(template, include_marker=False)
    try:
        build_deliverable({"added": [], "removed": [], "modified": []}, template, tmp_path / "out.xlsx", {})
    except ValueError as exc:
        assert "{{TAG_ROWS}}" in str(exc)
    else:
        raise AssertionError("Expected missing marker ValueError")


def _pdf(path, tag):
    doc = fitz.open()
    page = doc.new_page()
    for index, value in enumerate((tag, "PUMP DISCHARGE", "LINE 101-P-200", "DESIGN 10 BAR", "REVISION A", "SHEET 01")):
        page.insert_text((72, 72 + index * 35), value)
    doc.save(path)
    doc.close()


def test_deliverable_api_returns_xlsx(tmp_path, monkeypatch):
    store.init_db(tmp_path / "deliverable-api.db")
    monkeypatch.setenv("PID_SECRET_KEY", "deliverable-api-test-secret")
    with TestClient(app) as client:
        user = client.post("/api/auth/register", json={"email": "deliverable@example.com", "password": "valid-password"}).json()
        client.headers.update({"X-API-Key": user["api_key"]})
        old_pdf, new_pdf = tmp_path / "old.pdf", tmp_path / "new.pdf"
        _pdf(str(old_pdf), "101-PT-203")
        _pdf(str(new_pdf), "101-PT-204")
        template = tmp_path / "customer.xlsx"
        _template(template)
        response = client.post("/api/deliverable", files={
            "old_pdf": ("old.pdf", old_pdf.read_bytes(), "application/pdf"),
            "new_pdf": ("new.pdf", new_pdf.read_bytes(), "application/pdf"),
            "template": ("customer.xlsx", template.read_bytes(), XLSX_TYPE),
        }, data={"project": "Demo Plant", "revision": "B", "author": "QA"})
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"PK") and len(response.content) > 100
