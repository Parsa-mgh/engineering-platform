import io
from fastapi.testclient import TestClient
from api import main
from core import store

def _pdf(name):
    return (name, io.BytesIO(b"%PDF-1.4 test document"), "application/pdf")

def _mock_diff(old_path, new_path, output_dir):
    return {"summary":{"added":1,"removed":0,"modified":0,"total_changes":1},
            "added":[{"tag":"PT-1001","variable":"P"}],"removed":[],"modified":[]}

def _create_revision(client, monkeypatch):
    monkeypatch.setattr("scan2cad.run_diff", _mock_diff)
    project_id = client.post("/api/projects", json={"name":"Unit 100"}).json()["project_id"]
    response = client.post("/api/revisions", data={"project_id":project_id,"rev":"B"},
        files={"old_pdf":_pdf("old.pdf"),"new_pdf":_pdf("new.pdf")})
    assert response.status_code == 200 and response.json()["status"] == "pending"
    return response.json()["revision_id"]

def test_revision_creation_does_not_notify(tmp_path, monkeypatch):
    store.init_db(tmp_path / "approval.db")
    calls=[]
    monkeypatch.setattr(main, "notify_all", lambda *a, **k: calls.append(a))
    with TestClient(main.app) as client:
        _create_revision(client, monkeypatch)
    assert len(calls) == 0

def test_approval_notifies_and_rejection_does_not(tmp_path, monkeypatch):
    store.init_db(tmp_path / "approval.db")
    calls=[]
    monkeypatch.setattr(main, "notify_all", lambda *a, **k: calls.append(a))
    with TestClient(main.app) as client:
        approved_id = _create_revision(client, monkeypatch)
        response = client.post("/api/revisions/" + approved_id + "/approve")
        assert response.status_code == 200 and response.json()["status"] == "approved"
        assert len(calls) == 1
        rejected_id = _create_revision(client, monkeypatch)
        response = client.post("/api/revisions/" + rejected_id + "/reject")
        assert response.status_code == 200 and response.json()["status"] == "rejected"
        assert len(calls) == 1
