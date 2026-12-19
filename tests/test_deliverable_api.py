from pathlib import Path
from io import BytesIO
import re

from openpyxl import load_workbook

from fastapi.testclient import TestClient

from api.main import app
from core import store


XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DXF_TYPE = "application/dxf"
ROOT = Path(__file__).resolve().parents[1]


def _client(tmp_path, monkeypatch):
    store.init_db(tmp_path / "deliverable-api.db")
    monkeypatch.setenv("PID_SECRET_KEY", "deliverable-api-test-secret")
    client = TestClient(app)
    user = client.post(
        "/api/auth/register",
        json={"email": "deliverable-test@example.com", "password": "deliverable-password"},
    ).json()
    client.headers.update({"X-API-Key": user["api_key"]})
    return client


def _project_with_revision(client, tmp_path):
    project_id = client.post("/api/projects", json={"name": "Unit 100"}).json()["project_id"]
    revision_id = store.add_revision(
        project_id, "A", "test-pdf-sha256", [], status="approved",
    )
    source_pdf = tmp_path / "source.pdf"
    source_pdf.write_bytes(b"%PDF-test")
    store.save_pdf(revision_id, source_pdf, tmp_path / "stored-pdfs")
    return project_id, revision_id


def test_workbook_endpoint_returns_404_for_unknown_project(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        response = client.get(
            "/api/deliverable/workbook",
            params={"project_id": "missing-project", "revision_id": "missing-revision",
                    "doc_id": "INST_INDEX"},
        )
    assert response.status_code == 404


def test_workbook_endpoint_streams_xlsx_and_leaves_no_repo_file(tmp_path, monkeypatch):
    import scan2cad

    monkeypatch.setattr(scan2cad, "run", lambda *args, **kwargs: ([], []))
    before = set(ROOT.rglob("*.xlsx"))
    with _client(tmp_path, monkeypatch) as client:
        project_id, revision_id = _project_with_revision(client, tmp_path)
        response = client.get(
            "/api/deliverable/workbook",
            params={"project_id": project_id, "revision_id": revision_id,
                    "doc_id": "INST_INDEX"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content.startswith(b"PK")
    assert len(response.content) > 100
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    try:
        assert workbook["Instrument Index"]["A2"].value == "NEEDS REVIEW"
        assert workbook.sheetnames == ["Instrument Index"]
    finally:
        workbook.close()
    assert 'filename="Unit_100_IN-001_rA.xlsx"' in response.headers["content-disposition"]
    assert set(ROOT.rglob("*.xlsx")) == before
    revisions_before = store.list_revisions(project_id)
    assert len(revisions_before) == 1

    stored = store.list_generated_documents(project_id, "INST_INDEX")
    assert len(stored) == 1
    assert stored[0]["revision_id"] == revision_id
    assert stored[0]["doc_id"] == "INST_INDEX"
    assert re.fullmatch(r"[0-9a-f]{8}", stored[0]["rule_set_version"])

    history = client.get(
        "/api/deliverable/history",
        params={"project_id": project_id, "doc_id": "INST_INDEX"},
    )
    assert history.status_code == 200
    assert history.json()[0]["id"] == stored[0]["id"]
    assert history.json()[0]["filename"] == "Unit_100_IN-001_rA.xlsx"
    assert len(store.list_revisions(project_id)) == len(revisions_before)


def test_drawing_endpoint_records_dxf_and_record_false_does_not_add_row(tmp_path, monkeypatch):
    import scan2cad
    import ezdxf
    monkeypatch.setattr(scan2cad, "run", lambda *args, **kwargs: ([], []))
    before = set(ROOT.rglob("*.dxf"))
    with _client(tmp_path, monkeypatch) as client:
        project_id, revision_id = _project_with_revision(client, tmp_path)
        params = {"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP"}
        response = client.get("/api/deliverable/drawing", params=params)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(DXF_TYPE)
        assert b"SECTION" in response.content[:100]
        assert 'filename="Unit_100_HOOKUP_rA.dxf"' in response.headers["content-disposition"]
        drawing_path = tmp_path / "response.dxf"
        drawing_path.write_bytes(response.content)
        drawing = ezdxf.readfile(drawing_path)
        assert "ANNOTATIONS" in {layer.dxf.name for layer in drawing.layers}
        rows = store.list_generated_documents(project_id, "HOOKUP")
        assert len(rows) == 1 and rows[0]["filename"].endswith(".dxf")
        no_record = client.get("/api/deliverable/drawing", params={**params, "record": "false"})
        assert no_record.status_code == 200
        assert len(store.list_generated_documents(project_id, "HOOKUP")) == 1
        assert len(store.list_revisions(project_id)) == 1
    assert set(ROOT.rglob("*.dxf")) == before


def test_workbook_record_false_skips_history(tmp_path, monkeypatch):
    import scan2cad
    monkeypatch.setattr(scan2cad, "run", lambda *args, **kwargs: ([], []))
    with _client(tmp_path, monkeypatch) as client:
        project_id, revision_id = _project_with_revision(client, tmp_path)
        response = client.get("/api/deliverable/workbook", params={
            "project_id": project_id, "revision_id": revision_id, "doc_id": "INST_INDEX", "record": "false"})
        assert response.status_code == 200
        assert store.list_generated_documents(project_id, "INST_INDEX") == []
