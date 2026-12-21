from __future__ import annotations

import copy

from core import store
from core.config import EXTRACTION, GENERATION
from core.deliverable_generator import supported_families
from scripts import audit_contract, run_demo_pipeline


def test_audit_covers_every_supported_family_and_reports_required_keys():
    report = audit_contract.audit_contract(run_demo_pipeline.build_demo_extracted())
    assert set(report["families"]) == set(supported_families())
    for item in report["families"].values():
        assert {"rows", "needs_review", "missing_fields"} <= set(item)


def test_audit_does_not_mutate_generation_or_extraction_config():
    generation_before = copy.deepcopy(GENERATION)
    extraction_before = copy.deepcopy(EXTRACTION)
    audit_contract.audit_contract(run_demo_pipeline.build_demo_extracted())
    assert GENERATION == generation_before
    assert EXTRACTION == extraction_before


def test_audit_does_not_create_revision_or_change_get_changes(tmp_path):
    store.init_db(tmp_path / "contract-audit.db")
    project_id = store.create_project("Contract audit isolation")
    revision_id = store.add_revision(project_id, "A", "contract-audit-sha", [
        {"tag": "PT-101", "change_type": "added", "field": "tag"}
    ], status="approved")
    before_revisions = store.list_revisions(project_id)
    before_changes = store.get_changes(revision_id)

    report = audit_contract.audit_contract(run_demo_pipeline.build_demo_extracted())

    assert report["families"]
    assert store.list_revisions(project_id) == before_revisions
    assert store.get_changes(revision_id) == before_changes
