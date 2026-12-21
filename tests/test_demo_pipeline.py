from __future__ import annotations

import json

from openpyxl import load_workbook

from core import store
from core.deliverable_generator import generate, supported_families
from scripts import run_demo_pipeline


def test_demo_source_has_deliberately_missing_required_fields():
    extracted = run_demo_pipeline.build_demo_extracted()
    assert any("service" not in tag for tag in extracted["tags"])
    assert any("signal_kind" not in tag for tag in extracted["tags"])


def test_every_supported_family_generates_a_result_from_demo_data():
    extracted = run_demo_pipeline.build_demo_extracted()
    for family_code in supported_families():
        result = generate(family_code, extracted)
        assert isinstance(result, dict)
        assert result["family_code"] == family_code


def test_demo_workbook_first_sheet_contains_explicit_marker(tmp_path):
    run_demo_pipeline.main(tmp_path)
    workbook = load_workbook(tmp_path / "demo_workbook.xlsx", read_only=True)
    try:
        first_sheet = workbook[workbook.sheetnames[0]]
        first_row = next(first_sheet.iter_rows(values_only=True))
        assert run_demo_pipeline.DEMO_MARKER in first_row
    finally:
        workbook.close()


def test_demo_run_does_not_create_revision_or_change_get_changes(tmp_path):
    store.init_db(tmp_path / "demo-readonly.db")
    project_id = store.create_project("Demo isolation")
    revision_id = store.add_revision(project_id, "A", "demo-readonly-sha", [
        {"tag": "PT-101", "change_type": "added", "field": "tag"}
    ], status="approved")
    before_revisions = store.list_revisions(project_id)
    before_changes = store.get_changes(revision_id)
    payload = run_demo_pipeline.main(tmp_path / "artifacts")
    assert payload["demo"] is True
    assert store.list_revisions(project_id) == before_revisions
    assert store.get_changes(revision_id) == before_changes
    saved = json.loads((tmp_path / "artifacts" / "demo_deliverables.json").read_text(encoding="utf-8"))
    assert saved["classification"] == run_demo_pipeline.DEMO_MARKER
