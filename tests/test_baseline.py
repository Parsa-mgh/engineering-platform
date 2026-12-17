from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from core import store


@pytest.fixture
def baseline_client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "baseline.db"))
    storage_dir = tmp_path / "pdfs"
    monkeypatch.setenv("PID_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("PID_SECRET_KEY", "baseline-test-secret")
    with TestClient(main.app) as client:
        registered = client.post("/api/auth/register", json={
            "email": "baseline@example.com", "password": "secure-password",
        })
        assert registered.status_code == 200, registered.text
        logged_in = client.post("/api/auth/login", json={
            "email": "baseline@example.com", "password": "secure-password",
        })
        assert logged_in.status_code == 200, logged_in.text
        headers = {"Authorization": f"Bearer {logged_in.json()['token']}"}
        project = client.post("/api/projects", json={"name": "Baseline project"}, headers=headers)
        assert project.status_code == 200, project.text
        yield client, headers, project.json()["project_id"], storage_dir


def _pdf_file(name: str, content: bytes):
    return (name, content, "application/pdf")


def test_baseline_upload_approves_without_notification(baseline_client, monkeypatch):
    client, headers, project_id, storage_dir = baseline_client
    notify = pytest.MonkeyPatch()
    notify.setattr(main, "notify_all", lambda *args, **kwargs: pytest.fail("baseline must not notify"))
    try:
        response = client.post(
            f"/api/projects/{project_id}/baseline",
            data={"rev": "A"},
            files={"pdf": _pdf_file("baseline.pdf", b"%PDF-1.7\\nbaseline")},
            headers=headers,
        )
    finally:
        notify.undo()

    assert response.status_code in (200, 201), response.text
    result = response.json()
    assert result["status"] == "approved"
    assert result["rev"] == "A"
    assert result["revision_id"]
    revisions = client.get(f"/api/projects/{project_id}/revisions", headers=headers)
    assert revisions.status_code == 200
    assert len(revisions.json()) == 1
    row = revisions.json()[0]
    assert row["status"] == "approved"
    assert store.get_changes(result["revision_id"]) == []
    stored_pdf = Path(store.get_pdf_path(result["revision_id"]))
    assert stored_pdf.is_file()
    assert stored_pdf.parent == storage_dir.resolve()


def test_second_baseline_for_project_returns_409(baseline_client):
    client, headers, project_id, _ = baseline_client
    first = client.post(
        f"/api/projects/{project_id}/baseline",
        data={"rev": "A"},
        files={"pdf": _pdf_file("baseline.pdf", b"%PDF-1.7\\nfirst")},
        headers=headers,
    )
    assert first.status_code in (200, 201), first.text

    second = client.post(
        f"/api/projects/{project_id}/baseline",
        data={"rev": "B"},
        files={"pdf": _pdf_file("second.pdf", b"%PDF-1.7\\nsecond")},
        headers=headers,
    )
    assert second.status_code == 409
    assert "use" in second.json()["detail"].lower()
    assert "revisions" in second.json()["detail"]


def test_new_revision_compares_against_baseline(baseline_client, monkeypatch):
    client, headers, project_id, storage_dir = baseline_client

    baseline = client.post(
        f"/api/projects/{project_id}/baseline",
        data={"rev": "BASE"},
        files={"pdf": _pdf_file("baseline.pdf", b"%PDF-1.7\\nbaseline")},
        headers=headers,
    )
    assert baseline.status_code in (200, 201), baseline.text

    calls = []

    def fake_run_diff(old_path, new_path, output_dir):
        calls.append((Path(old_path), Path(new_path)))
        return {
            "summary": {"added": 1, "removed": 0, "modified": 0, "total_changes": 1},
            "added": [{"tag": "PT-101"}],
            "removed": [],
            "modified": [],
        }

    monkeypatch.setattr("scan2cad.run_diff", fake_run_diff)
    response = client.post(
        f"/api/projects/{project_id}/revisions",
        data={"rev": "B"},
        files={"new_pdf": _pdf_file("revision-b.pdf", b"%PDF-1.7\\nrevision-b")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "pending"
    assert result["compared_to"] == "BASE"
    assert calls
    assert calls[0][0] == Path(store.get_pdf_path(baseline.json()["revision_id"]))
    revision_pdf = Path(store.get_pdf_path(result["revision_id"]))
    assert revision_pdf.is_file()
    assert revision_pdf.parent == storage_dir.resolve()
