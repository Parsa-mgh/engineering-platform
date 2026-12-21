from openpyxl import load_workbook
from fastapi.testclient import TestClient

from core import store
from core.config import DOC_CATALOGUE, GENERATION
from core.deliverable_generator import generate, supported_families
from core.models import Instrument
from core.engineering_rules.signal_inference import infer_signal
from core.engineering_rules.cable_calculator import build_cables
from core.engineering_rules.cause_effect_engine import build_cause_effect


def code(title):
    return next(item["code"] for item in DOC_CATALOGUE["FAMILIES"] if item["family_en"] == title)


def test_instrument_index_emits_one_source_linked_row_per_tag():
    extracted = {"tags": [
        {"tag": "PT-101", "type": "PT", "service": "Pressure"},
        {"tag": "TT-102", "type": "TT", "service": "Temperature"},
        {"tag": "FT-103", "type": "FT", "service": "Flow"},
    ]}
    result = generate(code("Instrument Index"), extracted)
    assert len(result["rows"]) == 3
    assert all(row["source"] for row in result["rows"])


def test_missing_required_service_is_reviewed_without_dropping_row():
    result = generate(code("Instrument Index"), {"tags": [{"tag": "PT-101", "type": "PT"}]})
    assert len(result["rows"]) == 1
    assert result["rows"][0]["service"] == GENERATION["UNKNOWN_MARKER"]
    assert result["needs_review"] == 1


def test_io_list_uses_existing_signal_inference():
    tag = {"tag": "PT-101", "type": "PT"}
    result = generate(code("IO List"), {"tags": [tag]})
    expected, _ = infer_signal(Instrument("PT-101", "PT"))
    assert result["rows"][0]["signal_kind"] == expected.kind
    assert result["rows"][0]["protocol"] == expected.protocol


def test_cable_schedule_uses_existing_cable_calculator():
    tag = {"tag": "PT-101", "type": "PT", "from_tag": "PT-101", "to_tag": "JB-01"}
    result = generate(code("Instrument Cable Schedule"), {"tags": [tag]})
    signal, _ = infer_signal(Instrument("PT-101", "PT"))
    signal.parameters["tag"] = "PT-101"
    expected, _ = build_cables([signal])
    assert result["rows"][0]["cable_type"] == expected[0].cable_type
    assert result["rows"][0]["cores"] == expected[0].cores


def test_cause_effect_uses_existing_engine_output():
    tag = {"tag": "PSH-101", "type": "PSH", "subsystem": "ESD/SIS",
           "from_tag": "PSH-101", "to_tag": "SDV-101", "equipment_type": "VALVE"}
    result = generate(code("Cause & Effect"), {"tags": [tag]})
    instrument = Instrument("PSH-101", "PSH", subsystem="ESD/SIS",
                            attributes={"equipment_type": "VALVE"})
    from core.models import Signal
    matrix, _ = build_cause_effect([instrument], [Signal("DI", subsystem="ESD/SIS")])
    assert result["rows"][0]["effect"] == matrix.rows[0].effect
    assert result["rows"][0]["cause_type"] == matrix.rows[0].cause_type


def test_unknown_family_returns_none_and_supported_codes_are_catalogue_codes():
    assert generate("NOT-A-FAMILY", {"tags": []}) is None
    catalogue_codes = {item["code"] for item in DOC_CATALOGUE["FAMILIES"]}
    assert set(supported_families()) <= catalogue_codes
    assert set(supported_families()) == set(GENERATION["DELIVERABLE_FAMILIES"])


def test_generation_api_and_workbook_do_not_create_revisions_or_changes(tmp_path, monkeypatch):
    from api import main as api_main

    store.init_db(tmp_path / "generator-api.db")
    monkeypatch.setenv("PID_SECRET_KEY", "deliverable-generator-test-secret")
    with TestClient(api_main.app) as client:
        user = client.post("/api/auth/register", json={
            "email": "generator@example.com", "password": "generator-password"
        }).json()
        client.headers.update({"X-API-Key": user["api_key"]})
        project_id = client.post("/api/projects", json={"name": "Generator"}).json()["project_id"]
        revision_id = store.add_revision(project_id, "A", "generator-sha", [
            {"tag": "PT-101", "change_type": "added", "field": "tag"}
        ], status="approved")
        before_changes = store.get_changes(revision_id)
        before_revisions = store.list_revisions(project_id)
        extracted = {"tags": [
            {"tag": "PT-101", "type": "PT", "service": "Pressure"},
            {"tag": "TT-102", "type": "TT", "service": "Temperature"},
        ], "lines": [], "equipment": [], "source_document": "synthetic.pdf"}
        monkeypatch.setattr(api_main, "_extract_revision_payload", lambda revision, source=None: extracted)

        supported = client.get("/api/deliverable/supported")
        assert supported.status_code == 200
        unknown = client.post(f"/api/projects/{project_id}/deliverables/generate", json={
            "family_code": "UNKNOWN", "revision_id": revision_id
        })
        assert unknown.status_code == 404

        codes = [code("Instrument Index"), code("IO List")]
        response = client.post(f"/api/projects/{project_id}/deliverables/generate-workbook", json={
            "family_codes": codes, "revision_id": revision_id
        })
        assert response.status_code == 200
        import io
        workbook = load_workbook(io.BytesIO(response.content))
        assert workbook.sheetnames == ["Instrument Index", "IO List"]
        workbook.close()
        assert store.list_revisions(project_id) == before_revisions
        assert store.get_changes(revision_id) == before_changes


def test_generator_marks_missing_cable_endpoints_and_preserves_source():
    result = generate(code("Instrument Cable Schedule"), {
        "tags": [{"tag": "PT-101", "type": "PT"}]
    })
    assert len(result["rows"]) == 1
    assert result["rows"][0]["from_tag"] == GENERATION["UNKNOWN_MARKER"]
    assert result["rows"][0]["to_tag"] == GENERATION["UNKNOWN_MARKER"]
    assert result["rows"][0]["source"] == ["PT-101"]
    assert result["needs_review"] == 1
