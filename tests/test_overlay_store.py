from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main
from core import store


@pytest.fixture
def overlay_client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "overlay.db"))
    storage_dir = tmp_path / "pdfs"
    monkeypatch.setenv("PID_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("PID_SECRET_KEY", "overlay-test-secret")
    with TestClient(main.app) as client:
        registered = client.post("/api/auth/register", json={
            "email": "overlay-owner@example.com", "password": "secure-password",
        })
        assert registered.status_code == 200, registered.text
        logged_in = client.post("/api/auth/login", json={
            "email": "overlay-owner@example.com", "password": "secure-password",
        })
        assert logged_in.status_code == 200, logged_in.text
        headers = {"Authorization": f"Bearer {logged_in.json()['token']}"}
        project = client.post("/api/projects", json={"name": "Overlay project"}, headers=headers)
        assert project.status_code == 200, project.text
        yield client, headers, project.json()["project_id"], storage_dir


def _pdf_file(name: str, content: bytes):
    return (name, content, "application/pdf")


def _fake_run_diff(old_path, new_path, output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(".png", np.zeros((12, 16, 3), dtype=np.uint8))
    assert ok
    (output / "overlay_p1.png").write_bytes(encoded.tobytes())
    return {
        "summary": {"added": 1, "removed": 0, "modified": 0, "total_changes": 1},
        "added": [{"tag": "PT-101"}],
        "removed": [],
        "modified": [],
    }


def _create_revision(client, headers, project_id, rev="A"):
    return client.post(
        "/api/revisions",
        data={"project_id": project_id, "rev": rev},
        files={
            "old_pdf": _pdf_file("old.pdf", b"%PDF-1.7\\nold"),
            "new_pdf": _pdf_file("new.pdf", b"%PDF-1.7\\nnew"),
        },
        headers=headers,
    )


def test_revision_with_changes_persists_overlay_and_endpoint_returns_png(overlay_client, monkeypatch):
    client, headers, project_id, storage_dir = overlay_client
    monkeypatch.setattr("scan2cad.run_diff", _fake_run_diff)

    created = _create_revision(client, headers, project_id)
    assert created.status_code == 200, created.text
    revision_id = created.json()["revision_id"]

    overlay_path = Path(store.get_overlay_path(revision_id))
    assert overlay_path.is_file()
    assert overlay_path.parent == storage_dir.resolve()
    assert overlay_path.name == f"{revision_id}_overlay.png"
    assert "overlay_path" not in created.json()

    response = client.get(f"/api/revisions/{revision_id}/overlay", headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("image/png")
    assert response.content


def test_baseline_revision_has_no_overlay(overlay_client):
    client, headers, project_id, _ = overlay_client
    baseline = client.post(
        f"/api/projects/{project_id}/baseline",
        data={"rev": "BASE"},
        files={"pdf": _pdf_file("baseline.pdf", b"%PDF-1.7\\nbaseline")},
        headers=headers,
    )
    assert baseline.status_code == 200, baseline.text

    response = client.get(
        f"/api/revisions/{baseline.json()['revision_id']}/overlay",
        headers=headers,
    )
    assert response.status_code == 404


def test_another_users_revision_overlay_returns_404(overlay_client, monkeypatch):
    client, owner_headers, _, _ = overlay_client
    monkeypatch.setattr("scan2cad.run_diff", _fake_run_diff)

    registered = client.post("/api/auth/register", json={
        "email": "other-overlay-user@example.com", "password": "secure-password",
    })
    assert registered.status_code == 200, registered.text
    logged_in = client.post("/api/auth/login", json={
        "email": "other-overlay-user@example.com", "password": "secure-password",
    })
    assert logged_in.status_code == 200, logged_in.text
    other_headers = {"Authorization": f"Bearer {logged_in.json()['token']}"}
    project = client.post(
        "/api/projects", json={"name": "Other user's project"}, headers=other_headers,
    )
    assert project.status_code == 200, project.text

    created = _create_revision(client, other_headers, project.json()["project_id"], "OTHER")
    assert created.status_code == 200, created.text
    revision_id = created.json()["revision_id"]

    response = client.get(
        f"/api/revisions/{revision_id}/overlay",
        headers=owner_headers,
    )
    # Cross-user revision access deliberately uses the same 404 as an unknown revision.
    assert response.status_code == 404
