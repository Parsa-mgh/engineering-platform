from __future__ import annotations

from datetime import timedelta
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from core import auth, store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "security.db"))
    monkeypatch.setenv("PID_SECRET_KEY", "security-test-secret-key")
    with TestClient(main.app) as test_client:
        yield test_client


def _token(client: TestClient) -> str:
    registered = client.post(
        "/api/auth/register",
        json={"email": "security@example.com", "password": "secure-password"},
    )
    assert registered.status_code == 200
    logged_in = client.post(
        "/api/auth/login",
        json={"email": "security@example.com", "password": "secure-password"},
    )
    assert logged_in.status_code == 200
    return logged_in.json()["token"]


def test_uploaded_traversal_filename_is_replaced_with_generated_temp_name(
    client, monkeypatch, tmp_path
):
    import scan2cad

    captured = {}

    def fake_run(pdf_path, output_dir):
        captured["pdf_path"] = Path(pdf_path)
        captured["output_dir"] = Path(output_dir)
        return [], []

    monkeypatch.setattr(scan2cad, "run", fake_run)
    token = _token(client)
    response = client.post(
        "/api/extract",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("../../evil.pdf", b"%PDF-1.7\n", "application/pdf")},
    )

    assert response.status_code == 200, response.text
    assert captured["pdf_path"].name == "input.pdf"
    assert captured["pdf_path"].parent.name.startswith("scan2cad_api_extract_")
    assert captured["pdf_path"].parent == captured["output_dir"].parent
    assert not (tmp_path.parent / "evil.pdf").exists()


def test_oversized_pdf_upload_returns_413(client):
    token = _token(client)
    oversized_pdf = b"%PDF-" + b"x" * main.MAX_FILE_SIZE
    response = client.post(
        "/api/extract",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("large.pdf", oversized_pdf, "application/pdf")},
    )
    assert response.status_code == 413
    assert response.json()["detail"] == "File exceeds 50 MB limit"


def test_expired_token_is_rejected(client, monkeypatch):
    token = _token(client)
    real_datetime = auth.datetime

    class FutureDatetime:
        @staticmethod
        def now(tz=None):
            return real_datetime.now(tz) + timedelta(hours=13)

    monkeypatch.setattr(auth, "datetime", FutureDatetime)
    response = client.get(
        "/api/projects", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


def test_tampered_token_signature_is_rejected(client):
    token = _token(client)
    replacement = "0" if token[-1] != "0" else "1"
    tampered = token[:-1] + replacement
    response = client.get(
        "/api/projects", headers={"Authorization": f"Bearer {tampered}"}
    )
    assert response.status_code == 401


def test_protected_route_without_credentials_returns_401(client):
    response = client.get("/api/projects")
    assert response.status_code == 401
