from __future__ import annotations

from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

from core import store
from core.extraction_bridge import extract_from_pdf, extract_for_revision


def _vector_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "12-PT-101", fontsize=12)
    page.insert_text((72, 100), "13-TT-102", fontsize=12)
    page.insert_text((72, 128), "14-FT-103", fontsize=12)
    page.insert_text((180, 72), "Pressure service")
    page.insert_text((180, 100), "Temperature service")
    document.save(path)
    document.close()


def test_vector_pdf_extracts_three_tags_with_type_and_unit(tmp_path):
    path = tmp_path / "vector.pdf"
    _vector_pdf(path)
    result = extract_from_pdf(str(path))
    assert result["extraction_method"] == "vector"
    assert [row["tag"] for row in result["tags"]] == ["12-PT-101", "13-TT-102", "14-FT-103"]
    assert [row["type"] for row in result["tags"]] == ["PT", "TT", "FT"]
    assert [row["unit"] for row in result["tags"]] == ["12", "13", "14"]
    assert all("signal_kind" in row for row in result["tags"])
    assert all(row["source_page"] == 1 for row in result["tags"])


def test_pdf_without_text_layer_returns_empty_text_records_and_note(tmp_path):
    path = tmp_path / "blank.pdf"
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()
    result = extract_from_pdf(str(path))
    assert result["tags"] == []
    assert result["lines"] == []
    assert result["equipment"] == []
    assert result["extraction_method"] == "none"
    assert any("no native text layer" in note.lower() for note in result["notes"])


def test_extract_for_revision_unknown_revision_raises_store_not_found(tmp_path):
    store.init_db(tmp_path / "extract-unknown.db")
    with pytest.raises(LookupError, match="Project revision not found"):
        extract_for_revision("missing-project", "missing-revision")


def test_generate_endpoint_without_extracted_uses_bridge_and_supplied_data_is_unchanged(tmp_path, monkeypatch):
    from api import main as api_main
    from core.config import DOC_CATALOGUE

    store.init_db(tmp_path / "extract-api.db")
    monkeypatch.setenv("PID_SECRET_KEY", "extraction-bridge-test-secret")
    with TestClient(api_main.app) as client:
        user = client.post("/api/auth/register", json={
            "email": "extract-bridge@example.com", "password": "extract-bridge-password"
        }).json()
        client.headers.update({"X-API-Key": user["api_key"]})
        project_id = client.post("/api/projects", json={"name": "Extraction"}).json()["project_id"]
        revision_id = store.add_revision(project_id, "A", "extract-sha", [], status="approved")
        pdf = tmp_path / "stored.pdf"
        _vector_pdf(pdf)
        store.save_pdf(revision_id, str(pdf), str(tmp_path / "pdfs"))
        code = next(item["code"] for item in DOC_CATALOGUE["FAMILIES"] if item["family_en"] == "Instrument Index")
        extracted_response = client.post(f"/api/projects/{project_id}/deliverables/extract",
                                          json={"revision_id": revision_id})
        assert extracted_response.status_code == 200
        assert extracted_response.json()["tag_count"] == 3
        response = client.post(f"/api/projects/{project_id}/deliverables/generate", json={
            "family_code": code, "revision_id": revision_id
        })
        assert response.status_code == 200
        assert len(response.json()["rows"]) == 3
        supplied = {"tags": [{"tag": "PT-777", "type": "PT", "service": "Supplied"}],
                    "lines": [], "equipment": [], "source_document": "explicit.json"}
        monkeypatch.setattr(api_main, "_extract_revision_payload", lambda *args: pytest.fail("bridge must not run"))
        supplied_response = client.post(f"/api/projects/{project_id}/deliverables/generate", json={
            "family_code": code, "revision_id": revision_id, "extracted": supplied
        })
        assert supplied_response.status_code == 200
        assert supplied_response.json()["rows"][0]["service"] == "Supplied"


def test_extraction_does_not_create_revision_or_change_revision_changes(tmp_path):
    store.init_db(tmp_path / "extract-readonly.db")
    project_id = store.create_project("Read-only")
    revision_id = store.add_revision(project_id, "A", "extract-readonly-sha", [
        {"tag": "PT-101", "change_type": "added", "field": "tag"}
    ], status="approved")
    pdf = tmp_path / "readonly.pdf"
    _vector_pdf(pdf)
    store.save_pdf(revision_id, str(pdf), str(tmp_path / "pdfs"))
    before_revisions = store.list_revisions(project_id)
    before_changes = store.get_changes(revision_id)
    extract_for_revision(project_id, revision_id)
    assert store.list_revisions(project_id) == before_revisions
    assert store.get_changes(revision_id) == before_changes
