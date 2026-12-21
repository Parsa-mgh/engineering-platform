from openpyxl import load_workbook
from core import store, document_catalogue, document_register
from core.config import DOC_CATALOGUE, TAXONOMY
from core.templates_engine.excel_renderer import render_workbook

def test_catalogue_sections_and_families_are_consistent():
    assert len(DOC_CATALOGUE["SECTIONS"]) == 9
    assert any(s["code"]=="TEL" for s in DOC_CATALOGUE["SECTIONS"])
    assert all(f["discipline"]!="TEL" for f in document_catalogue.families_by_section("ELE"))
    valid={s["code"] for s in TAXONOMY["SECTIONS"]}; layers=set(TAXONOMY["PRECEDENCE"].values())|{"L1 Input / Manual"}
    assert all(f["discipline"] in valid and f["layer"] in layers for f in DOC_CATALOGUE["FAMILIES"])
    assert len({f["code"] for f in DOC_CATALOGUE["FAMILIES"]}) == len(DOC_CATALOGUE["FAMILIES"])
    preparable = {item["class"] for item in TAXONOMY["PREPARABLE"]}
    assert all(f["preparable_class"] == "" or f["preparable_class"] in preparable for f in DOC_CATALOGUE["FAMILIES"])

def test_seed_is_idempotent_and_preserves_status_and_notes(tmp_path):
    store.init_db(tmp_path/"seed.db"); pid=store.create_project("seed")
    assert document_register.seed_project(pid)==len(DOC_CATALOGUE["FAMILIES"])
    first=document_register.list_documents(pid)[0]
    document_register.set_status(pid,first["family_code"],"In Progress","review note")
    assert document_register.seed_project(pid)==0
    saved=next(r for r in document_register.list_documents(pid) if r["family_code"]==first["family_code"])
    assert saved["status"]=="In Progress" and saved["notes"]=="review note"

def test_selected_sections_invalid_status_and_summary(tmp_path):
    store.init_db(tmp_path/"sections.db"); pid=store.create_project("sections")
    assert document_register.seed_project(pid,["TEL","GEN"])==sum(f["discipline"] in {"TEL","GEN"} for f in DOC_CATALOGUE["FAMILIES"])
    rows=document_register.list_documents(pid); assert {r["discipline"] for r in rows}=={"TEL","GEN"}
    assert sum(s["families"] for s in document_register.summary(pid))==len(rows)
    try: document_register.set_status(pid,rows[0]["family_code"],"Bogus")
    except ValueError: pass
    else: raise AssertionError("invalid status accepted")

def test_project_register_workbook_and_no_revision(tmp_path):
    store.init_db(tmp_path/"workbook.db"); pid=store.create_project("workbook")
    empty=tmp_path/"empty.xlsx"
    render_workbook({},str(empty),sheets=["Cover"],project_documents=[],project_document_summary=[])
    wb=load_workbook(empty); assert wb["Document Register"]["A1"].value=="No document register seeded for this project."; wb.close()
    document_register.seed_project(pid,["TEL"])
    rows=document_register.list_documents(pid); summary=document_register.summary(pid)
    revision=store.add_revision(pid,"A","sha",[{"tag":"PT-1","field":"x"}]); before=store.get_changes(revision)
    output=tmp_path/"seeded.xlsx"
    render_workbook({},str(output),sheets=["Cover"],project_documents=rows,project_document_summary=summary)
    wb=load_workbook(output); values=list(wb["Document Register"].values); wb.close()
    assert any(row[1]=="TEL" for row in values if len(row)>1)
    assert store.get_changes(revision)==before and len(store.list_revisions(pid))==1


def test_catalogue_api_workbook_endpoint_seeded_and_empty(tmp_path, monkeypatch):
    import io
    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    from api.main import app

    store.init_db(tmp_path / "api-workbook.db")
    monkeypatch.setenv("PID_SECRET_KEY", "catalogue-workbook-test-secret")
    with TestClient(app) as client:
        user = client.post("/api/auth/register", json={"email": "catalogue@example.com", "password": "catalogue-password"}).json()
        client.headers.update({"X-API-Key": user["api_key"]})
        sections_response = client.get("/api/catalogue/sections")
        assert sections_response.status_code == 200 and len(sections_response.json()) == 9
        project_id = client.post("/api/projects", json={"name": "Catalogue workbook"}).json()["project_id"]
        revision_id = store.add_revision(project_id, "A", "catalogue-sha", [], status="approved")
        before = store.get_changes(revision_id)
        seeded = client.post(f"/api/projects/{project_id}/documents/seed", json={"sections": ["TEL"]})
        assert seeded.status_code == 200 and seeded.json()["inserted"] > 0
        response = client.get("/api/deliverable/workbook", params={"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP", "record": "false"})
        assert response.status_code == 200
        workbook = load_workbook(io.BytesIO(response.content))
        assert "Document Register" in workbook.sheetnames
        values = list(workbook["Document Register"].values)
        assert any(len(row) > 1 and row[1] == "TEL" for row in values)
        workbook.close()
        assert store.get_changes(revision_id) == before
        assert len(store.list_revisions(project_id)) == 1

        empty_project = client.post("/api/projects", json={"name": "Empty catalogue workbook"}).json()["project_id"]
        empty_revision = store.add_revision(empty_project, "A", "empty-sha", [], status="approved")
        empty_response = client.get("/api/deliverable/workbook", params={"project_id": empty_project, "revision_id": empty_revision, "doc_id": "HOOKUP", "record": "false"})
        assert empty_response.status_code == 200
        empty_book = load_workbook(io.BytesIO(empty_response.content))
        assert empty_book["Document Register"]["A1"].value == "No document register seeded for this project."
        empty_book.close()
