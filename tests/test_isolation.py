from __future__ import annotations

import ezdxf
from fastapi.testclient import TestClient

from api.main import app
from core import store


def _template_bytes(path):
    doc = ezdxf.new("R2010")
    doc.saveas(path)
    return path.read_bytes()


def test_project_resources_are_isolated_between_users(tmp_path, monkeypatch):
    store.init_db(tmp_path / "isolation.db")
    monkeypatch.setenv("PID_SECRET_KEY", "isolation-test-secret")
    monkeypatch.setenv("PID_STORAGE_DIR", str(tmp_path / "storage"))
    with TestClient(app) as client:
        user_a = client.post("/api/auth/register", json={
            "email": "isolation-a@example.com", "password": "password-a",
        }).json()
        user_b = client.post("/api/auth/register", json={
            "email": "isolation-b@example.com", "password": "password-b",
        }).json()
        headers_a = {"X-API-Key": user_a["api_key"]}
        headers_b = {"X-API-Key": user_b["api_key"]}
        project_a = client.post("/api/projects", headers=headers_a,
                                json={"name": "A project"}).json()["project_id"]
        project_b = client.post("/api/projects", headers=headers_b,
                                json={"name": "B project"}).json()["project_id"]
        assert project_a and project_b and project_a != project_b

        revision_a = store.add_revision(project_a, "A", "isolation-pdf-sha", [],
                                        status="approved")
        template_path = tmp_path / "isolation.dxf"
        template_data = _template_bytes(template_path)
        created = client.post(
            f"/api/projects/{project_a}/references",
            headers=headers_a,
            data={"kind": "standard"},
            files={"file": ("isolation.dxf", template_data, "application/dxf")},
        )
        assert created.status_code == 200, created.text
        reference_a = created.json()["id"]

        requests = [
            ("GET", f"/api/projects/{project_a}/revisions", {}),
            ("GET", f"/api/projects/{project_a}/references", {}),
            ("POST", f"/api/projects/{project_a}/references", {
                "data": {"kind": "standard"},
                "files": {"file": ("other.dxf", template_data, "application/dxf")},
            }),
            ("GET", f"/api/projects/{project_a}/references/{reference_a}/download", {}),
            ("DELETE", f"/api/projects/{project_a}/references/{reference_a}", {}),
            ("GET", "/api/deliverable/history", {
                "params": {"project_id": project_a, "doc_id": "HOOKUP"},
            }),
            ("POST", "/api/deliverable/drawing", {
                "params": {"project_id": project_a, "revision_id": revision_a,
                           "doc_id": "HOOKUP", "reference_id": reference_a},
            }),
        ]
        for method, url, kwargs in requests:
            response = getattr(client, method.lower())(
                url, headers=headers_b, **kwargs,
            )
            assert response.status_code == 404, (
                f"{method} {url} returned {response.status_code}: {response.text}"
            )
