from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from core import store


@pytest.fixture
def setup_client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "chain.db"))
    storage_dir = tmp_path / "pdfs"
    monkeypatch.setenv("PID_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("PID_SECRET_KEY", "revision-chain-test-secret")
    with TestClient(main.app) as client:
        registered = client.post("/api/auth/register", json={
            "email": "chain@example.com", "password": "secure-password",
        })
        assert registered.status_code == 200, registered.text
        logged_in = client.post("/api/auth/login", json={
            "email": "chain@example.com", "password": "secure-password",
        })
        assert logged_in.status_code == 200, logged_in.text
        headers = {"Authorization": f"Bearer {logged_in.json()['token']}"}
        project = client.post("/api/projects", json={"name": "Revision chain"}, headers=headers)
        assert project.status_code == 200, project.text
        yield client, headers, project.json()["project_id"], storage_dir, tmp_path


def _pdf_file(name: str, content: bytes):
    return (name, content, "application/pdf")


def test_project_revision_without_approved_base_returns_409(setup_client):
    client, headers, project_id, _, _ = setup_client
    response = client.post(
        f"/api/projects/{project_id}/revisions",
        data={"rev": "B"},
        files={"new_pdf": _pdf_file("new.pdf", b"%PDF-1.7\nnew")},
        headers=headers,
    )
    assert response.status_code == 409
    assert "no approved revision to compare against" in response.json()["detail"]


def test_approved_revision_chain_stores_pdf_and_uses_generated_filename(setup_client, monkeypatch):
    client, headers, project_id, storage_dir, tmp_path = setup_client
    calls = []

    def fake_run_diff(old_path, new_path, output_dir):
        calls.append((Path(old_path), Path(new_path)))
        return {
            "summary": {"added": 1, "removed": 0, "modified": 0, "total_changes": 1},
            "added": [{"tag": "PT-101"}], "removed": [], "modified": [],
        }

    monkeypatch.setattr("scan2cad.run_diff", fake_run_diff)
    first = client.post(
        "/api/revisions",
        data={"project_id": project_id, "rev": "A"},
        files={
            "old_pdf": _pdf_file("old.pdf", b"%PDF-1.7\nold"),
            "new_pdf": _pdf_file("first.pdf", b"%PDF-1.7\nrevision-a"),
        },
        headers=headers,
    )
    assert first.status_code == 200, first.text
    first_id = first.json()["revision_id"]
    first_path = Path(store.get_pdf_path(first_id))
    assert first_path.is_file()
    assert first_path.parent == storage_dir.resolve()

    approved = client.post(f"/api/revisions/{first_id}/approve", headers=headers)
    assert approved.status_code == 200, approved.text
    latest = store.latest_approved(project_id)
    assert latest and latest["rev"] == "A"

    second = client.post(
        f"/api/projects/{project_id}/revisions",
        data={"rev": "B"},
        files={"new_pdf": _pdf_file("../../x.pdf", b"%PDF-1.7\nrevision-b")},
        headers=headers,
    )
    assert second.status_code == 200, second.text
    result = second.json()
    assert result["status"] == "pending"
    assert result["compared_to"] == "A"
    second_id = result["revision_id"]
    stored_path = Path(store.get_pdf_path(second_id))
    assert stored_path.is_file()
    assert stored_path.parent == storage_dir.resolve()
    assert stored_path.name == f"{second_id}.pdf"
    assert not (tmp_path / "x.pdf").exists()
    assert calls[-1][0] == first_path

    revisions = client.get(f"/api/projects/{project_id}/revisions", headers=headers)
    assert revisions.status_code == 200
    row_b = next(row for row in revisions.json() if row["id"] == second_id)
    assert row_b["compared_to_rev"] == "A"
    assert "pdf_path" not in row_b


def test_existing_database_migrates_revision_pdf_columns(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as db:
        db.executescript("""
            CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL,owner_id TEXT);
            CREATE TABLE revisions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,rev TEXT NOT NULL,
                pdf_sha256 TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
        """)
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(db_path))
    store.init_db()
    with sqlite3.connect(db_path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(revisions)")}
    assert {"pdf_path", "compared_to"} <= columns
