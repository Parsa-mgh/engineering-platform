from openpyxl import load_workbook
from core import store, document_register
from core.templates_engine.excel_renderer import render_workbook


def test_register_replace_summary_clear_and_empty(tmp_path):
    store.init_db(tmp_path / "register.db")
    project = store.create_project("Synthetic register")
    document_register.replace_register(project, ["Telecommunication Cable Drum Allocation Schedule for PIB-2"])
    document_register.replace_register(project, ["Telecom Cable Schedule for PIB-3", "P&ID - Test"])
    rows = document_register.get_register(project)
    assert len(rows) == 2
    assert sum(x["rows"] for x in document_register.register_summary(project)) == 2
    summary = {x["code"]: x["rows"] for x in document_register.register_summary(project)}
    assert summary["TEL"] == 1 and summary["ELE"] == 0
    assert document_register.clear_register(project) == 2
    assert document_register.get_register(project) == []
    assert sum(x["rows"] for x in document_register.register_summary(project)) == 0


def test_register_empty_project_returns_empty(tmp_path):
    store.init_db(tmp_path / "empty.db")
    project = store.create_project("Empty")
    assert document_register.get_register(project) == []


def test_document_register_sheet_with_and_without_register(tmp_path):
    store.init_db(tmp_path / "workbook.db")
    project = store.create_project("Workbook")
    rows = []
    render_workbook({}, str(tmp_path / "empty.xlsx"), sheets=["Cover", "Document Register"],
                    document_register_rows=rows)
    wb = load_workbook(tmp_path / "empty.xlsx")
    assert "Document Register" in wb.sheetnames
    assert wb["Document Register"]["A1"].value == "No document register uploaded for this project."
    wb.close()
    rows = __import__("core.doc_taxonomy", fromlist=["classify_many"]).classify_many(
        ["Telecommunication Cable Schedule for PIB-2"])
    render_workbook({}, str(tmp_path / "with.xlsx"), sheets=["Cover", "Document Register"],
                    document_register_rows=rows)
    wb = load_workbook(tmp_path / "with.xlsx")
    values = list(wb["Document Register"].values)
    assert any(row[0] == "Telecom" and row[1] == "TEL" for row in values if len(row) > 1)
    wb.close()


def test_workbook_generation_does_not_create_revision_or_changes(tmp_path):
    store.init_db(tmp_path / "audit.db")
    project = store.create_project("No revision")
    revision = store.add_revision(project, "A", "sha", [{"tag": "PT-1", "field": "x"}])
    before = store.get_changes(revision)
    render_workbook({}, str(tmp_path / "audit.xlsx"), sheets=["Cover", "Document Register"],
                    document_register_rows=[])
    assert store.get_changes(revision) == before
    assert len(store.list_revisions(project)) == 1
