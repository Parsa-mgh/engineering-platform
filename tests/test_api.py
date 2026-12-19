import io
import ezdxf
from fastapi.testclient import TestClient
from api.main import app
from core import store
from core.template import build_default_template
import pytest

XLSX_TYPE="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

@pytest.fixture
def client(tmp_path,monkeypatch):
    store.init_db(tmp_path/"api.db")
    monkeypatch.setenv("PID_SECRET_KEY","legacy-api-test-secret")
    with TestClient(app) as c:
        user=c.post("/api/auth/register",json={"email":"api-test@example.com","password":"legacy-password"}).json()
        c.headers.update({"X-API-Key":user["api_key"]})
        yield c

def test_health(client):
    response=client.get("/health")
    assert response.status_code==200 and response.json()["status"]=="ok"

def test_extract_rejects_non_pdf(client):
    response=client.post("/api/extract",files={"file":("not-a-pdf.txt",b"plain text","text/plain")})
    assert response.status_code==400

def test_template_endpoint_returns_filled_xlsx(client,tmp_path):
    path=tmp_path/"customer.xlsx"; build_default_template(str(path))
    response=client.post("/api/template",files={"template.xlsx":("customer.xlsx",io.BytesIO(path.read_bytes()),XLSX_TYPE)},
        data={"context":'{"PROJECT":"Unit 100","REV":"B"}'})
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"

def test_default_template_endpoint_returns_xlsx(client):
    response=client.get("/api/template/default")
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"
    assert 'filename="pid_template.xlsx"' in response.headers["content-disposition"]

def test_projects_list_is_owner_scoped(client):
    owner_project = client.post("/api/projects", json={"name":"Owner project"}).json()["project_id"]
    other = client.post("/api/auth/register", json={"email":"other-owner@example.com","password":"other-password"}).json()
    other_project = client.post("/api/projects", json={"name":"Other project"}, headers={"X-API-Key":other["api_key"]}).json()["project_id"]
    response = client.get("/api/projects")
    assert response.status_code == 200
    assert [item["project_id"] for item in response.json()] == [owner_project]
    assert response.json()[0]["name"] == "Owner project"
    assert response.json()[0]["revision_count"] == 0
    assert other_project not in {item["project_id"] for item in response.json()}



def test_dxf_template_validation_endpoint_reports_invalid_template(client, tmp_path):
    path = tmp_path / "invalid-template.dxf"
    doc = ezdxf.new("R2010")
    for name in ("JB_TERMINAL", "CABLE_ENTRY", "TITLE_BLOCK"):
        doc.blocks.new(name=name)
    doc.saveas(path)
    response = client.post(
        "/api/deliverable/template/validate",
        files={"template": ("invalid-template.dxf", path.read_bytes(), "application/dxf")},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert any("Missing reserved block: BUBBLE" in item for item in response.json()["problems"])


def test_dxf_template_validation_endpoint_rejects_server_path_parameter(client):
    response = client.get("/api/deliverable/template/validate", params={"path": "/etc/passwd"})
    assert response.status_code == 405


def _valid_dxf_template(path):
    doc = ezdxf.new("R2010")
    for name in ("BUBBLE", "JB_TERMINAL", "CABLE_ENTRY", "TITLE_BLOCK"):
        doc.blocks.new(name=name)
    doc.saveas(path)
    return path


def test_project_reference_upload_list_download_delete_round_trip(client, tmp_path, monkeypatch):
    from core.config import template_fingerprint
    storage = tmp_path / "external-storage"
    monkeypatch.setenv("PID_STORAGE_DIR", str(storage))
    project_id = client.post("/api/projects", json={"name": "Reference unit"}).json()["project_id"]
    template_path = _valid_dxf_template(tmp_path / "unit-template.dxf")
    data = template_path.read_bytes()
    uploaded = client.post(
        f"/api/projects/{project_id}/references",
        data={"kind": "dxf_template"},
        files={"file": ("unit-template.dxf", data, "application/dxf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    row = uploaded.json()
    assert row["fingerprint"] == template_fingerprint(str(template_path))
    assert row["size_bytes"] == len(data)
    listed = client.get(f"/api/projects/{project_id}/references")
    assert listed.status_code == 200 and listed.json()[0]["id"] == row["id"]
    assert "content" not in listed.json()[0] and "path" not in listed.json()[0]
    stored = storage / "projects" / project_id / "references" / f"{row['id']}_unit-template.dxf"
    assert stored.is_file() and stored.read_bytes() == data
    repo_root = __import__("pathlib").Path(__file__).resolve().parents[1]
    assert repo_root not in stored.resolve().parents
    download = client.get(f"/api/projects/{project_id}/references/{row['id']}/download")
    assert download.status_code == 200 and download.content == data
    deleted = client.delete(f"/api/projects/{project_id}/references/{row['id']}")
    assert deleted.status_code == 200 and not stored.exists()
    assert client.get(f"/api/projects/{project_id}/references").json() == []


def test_project_reference_ownership_enforced_across_projects(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PID_STORAGE_DIR", str(tmp_path / "storage"))
    owner_project = client.post("/api/projects", json={"name": "Owner"}).json()["project_id"]
    other = client.post("/api/auth/register", json={"email": "refs-other@example.com", "password": "other-password"}).json()
    other_project = client.post("/api/projects", json={"name": "Other"}, headers={"X-API-Key": other["api_key"]}).json()["project_id"]
    path = _valid_dxf_template(tmp_path / "ownership.dxf")
    created = client.post(f"/api/projects/{owner_project}/references", data={"kind": "dxf_template"}, files={"file": ("ownership.dxf", path.read_bytes(), "application/dxf")})
    ref_id = created.json()["id"]
    for method, url in (("get", f"/api/projects/{owner_project}/references"),
                        ("get", f"/api/projects/{owner_project}/references/{ref_id}/download"),
                        ("delete", f"/api/projects/{owner_project}/references/{ref_id}")):
        response = getattr(client, method)(url, headers={"X-API-Key": other["api_key"]})
        assert response.status_code == 404
    assert client.get(f"/api/projects/{other_project}/references").status_code == 404


def test_drawing_reference_uses_template_fingerprint_and_invalid_reference_returns_problems(client, tmp_path, monkeypatch):
    from core import store
    from api import main as api_main
    from core.config import template_fingerprint
    monkeypatch.setenv("PID_STORAGE_DIR", str(tmp_path / "external"))
    project_id = client.post("/api/projects", json={"name": "Drawing project"}).json()["project_id"]
    revision_id = store.add_revision(project_id, "A", "pdf-sha", [], status="approved")
    path = _valid_dxf_template(tmp_path / "drawing-template.dxf")
    upload = client.post(f"/api/projects/{project_id}/references", data={"kind": "dxf_template"}, files={"file": ("drawing-template.dxf", path.read_bytes(), "application/dxf")})
    ref_id = upload.json()["id"]
    monkeypatch.setattr(api_main.docgraph, "load_graph", lambda: {"nodes": [{"id": "HOOKUP", "title": "Hook-up", "code": "HK"}], "edges": []})
    response = client.get("/api/deliverable/drawing", params={"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP", "reference_id": ref_id})
    assert response.status_code == 200, response.text
    records = store.list_generated_documents(project_id, "HOOKUP")
    assert records[0]["template_fingerprint"] == template_fingerprint(str(path))
    wrong_kind = store.add_project_reference(project_id, "standard", "standard.pdf", "12345678", 1, "owner")
    invalid = client.get("/api/deliverable/drawing", params={"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP", "reference_id": wrong_kind["id"]})
    assert invalid.status_code == 400
    assert "problems" in invalid.json()["detail"]
    invalid_path = tmp_path / "invalid-template.dxf"
    invalid_doc = ezdxf.new("R2010")
    invalid_doc.blocks.new(name="JB_TERMINAL")
    invalid_doc.saveas(invalid_path)
    invalid_upload = client.post(f"/api/projects/{project_id}/references", data={"kind": "dxf_template"}, files={"file": ("invalid-template.dxf", invalid_path.read_bytes(), "application/dxf")})
    invalid_template = client.get("/api/deliverable/drawing", params={"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP", "reference_id": invalid_upload.json()["id"]})
    assert invalid_template.status_code == 400
    assert invalid_template.json()["detail"]["problems"]
    missing = client.get("/api/deliverable/drawing", params={"project_id": project_id, "revision_id": revision_id, "doc_id": "HOOKUP", "reference_id": "not-a-reference"})
    assert missing.status_code == 400 and "problems" in missing.json()["detail"]


def test_api_startup_rejects_missing_secret(tmp_path, monkeypatch):
    from api.main import startup
    monkeypatch.delenv("PID_SECRET_KEY", raising=False)
    monkeypatch.setattr(store, "init_db", lambda: (_ for _ in ()).throw(AssertionError("database must not initialize")))
    with pytest.raises(RuntimeError, match="PID_SECRET_KEY is missing"):
        startup()


def test_api_startup_rejects_default_secret(tmp_path, monkeypatch):
    from api.main import startup
    monkeypatch.setenv("PID_SECRET_KEY", "replace-with-a-random-secret")
    monkeypatch.setattr(store, "init_db", lambda: (_ for _ in ()).throw(AssertionError("database must not initialize")))
    with pytest.raises(RuntimeError, match="insecure default"):
        startup()


def test_api_version_is_public_and_contains_build_provenance(client):
    import re
    response = client.get("/api/version")
    assert response.status_code == 200
    payload = response.json()
    assert {
        "app_version", "rule_set_version", "template_fingerprint_default",
        "git_sha", "python",
    } == set(payload)
    assert payload["app_version"] == "0.14.0"
    assert re.fullmatch(r"[0-9a-f]{8}", payload["rule_set_version"])
    assert isinstance(payload["template_fingerprint_default"], str)
    assert payload["python"]


def test_response_has_generated_request_id(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")


def test_request_id_header_is_echoed(client):
    response = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert response.headers.get("X-Request-ID") == "abc123"


def test_deliverable_history_pagination_preserves_default_and_returns_total(client, monkeypatch):
    from api import main as api_main
    project_id = client.post("/api/projects", json={"name": "History"}).json()["project_id"]
    revision_id = store.add_revision(project_id, "A", "history-sha", [], status="approved")
    store.add_generated_document(project_id, revision_id, "HOOKUP", "one.dxf", "rules123", "owner")
    store.add_generated_document(project_id, revision_id, "HOOKUP", "two.dxf", "rules123", "owner")
    monkeypatch.setattr(api_main.docgraph, "load_graph", lambda: {
        "nodes": [{"id": "HOOKUP"}], "edges": [],
    })
    default = client.get("/api/deliverable/history", params={
        "project_id": project_id, "doc_id": "HOOKUP",
    })
    assert default.status_code == 200
    assert isinstance(default.json(), list)
    paged = client.get("/api/deliverable/history", params={
        "project_id": project_id, "doc_id": "HOOKUP", "limit": 1,
    })
    assert paged.status_code == 200
    payload = paged.json()
    assert len(payload["items"]) == 1
    assert payload["total"] == 2
    assert payload["limit"] == 1
    assert payload["offset"] == 0
