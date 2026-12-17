"""Full authenticated revision lifecycle smoke test."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api import main
from core import store
from tests.make_synthetic_pid import make_pid


@pytest.mark.slow
def test_authenticated_revision_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("PID_SECRET_KEY", "smoke-test-secret-key")
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "smoke.db"))
    monkeypatch.setattr(store, "_DB_PATH", None)

    notifications = []
    monkeypatch.setattr(main, "notify_all", lambda *args, **kwargs: notifications.append(args))

    tags_a = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
    tags_b = ["PT-1001", "FT-2005", "LSHH-401", "FCV-121", "TT-3002", "PDT-900", "AIT-777"]
    pdf_a = make_pid(str(tmp_path / "revision_a.pdf"), tags_a, revision="A")
    pdf_b = make_pid(str(tmp_path / "revision_b.pdf"), tags_b, revision="B")

    # Use the same real OCR/diff pipeline as the end-to-end fixture, at its
    # proven 400-DPI setting. Only the API's default arguments are adapted.
    from scan2cad import run_diff as real_run_diff

    def run_diff_400(old_pdf, new_pdf, output_dir):
        return real_run_diff(old_pdf, new_pdf, output_dir, dpi=400, ocr_mode="tesseract")

    monkeypatch.setattr("scan2cad.run_diff", run_diff_400)

    with TestClient(main.app) as client:
        registered = client.post(
            "/api/auth/register",
            json={"email": "smoke-owner@example.com", "password": "smoke-password-123"},
        )
        assert registered.status_code == 200
        login = client.post(
            "/api/auth/login",
            json={"email": "smoke-owner@example.com", "password": "smoke-password-123"},
        )
        assert login.status_code == 200
        owner_headers = {"Authorization": f"Bearer {login.json()['token']}"}

        project = client.post(
            "/api/projects", json={"name": "Smoke Plant"}, headers=owner_headers
        )
        assert project.status_code == 200
        project_id = project.json()["project_id"]

        with open(pdf_a, "rb") as old_file, open(pdf_b, "rb") as new_file:
            created = client.post(
                "/api/revisions",
                data={"project_id": project_id, "rev": "B"},
                files={
                    "old_pdf": ("revision_a.pdf", old_file, "application/pdf"),
                    "new_pdf": ("revision_b.pdf", new_file, "application/pdf"),
                },
                headers=owner_headers,
            )
        assert created.status_code == 200, created.text
        result = created.json()
        revision_id = result["revision_id"]
        assert result["status"] == "pending"
        assert result["summary"]["total_changes"] >= 1
        assert notifications == []

        approved = client.post(
            f"/api/revisions/{revision_id}/approve", headers=owner_headers
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert len(notifications) == 1

        changes = client.get(
            f"/api/revisions/{revision_id}/changes", headers=owner_headers
        )
        assert changes.status_code == 200
        assert len(changes.json()) >= 1

        second = client.post(
            "/api/auth/register",
            json={"email": "smoke-other@example.com", "password": "smoke-password-456"},
        )
        assert second.status_code == 200
        second_login = client.post(
            "/api/auth/login",
            json={"email": "smoke-other@example.com", "password": "smoke-password-456"},
        )
        assert second_login.status_code == 200
        other_headers = {"Authorization": f"Bearer {second_login.json()['token']}"}
        forbidden = client.get(
            f"/api/revisions/{revision_id}/changes", headers=other_headers
        )
        assert forbidden.status_code in (403, 404)
