from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from core import notify, store


@pytest.fixture
def pending_context(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "pending.db"))
    monkeypatch.setenv("PID_STORAGE_DIR", str(tmp_path / "pdfs"))
    monkeypatch.setenv("PID_SECRET_KEY", "pending-notify-test-secret")
    monkeypatch.delenv("PID_NOTIFY_ON_PENDING", raising=False)
    calls = []

    def capture_notification(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(main, "notify_all", capture_notification)
    with TestClient(main.app) as client:
        registered = client.post("/api/auth/register", json={
            "email": "pending-owner@example.com", "password": "secure-password",
        })
        assert registered.status_code == 200, registered.text
        logged_in = client.post("/api/auth/login", json={
            "email": "pending-owner@example.com", "password": "secure-password",
        })
        assert logged_in.status_code == 200, logged_in.text
        headers = {"Authorization": f"Bearer {logged_in.json()['token']}"}
        project = client.post(
            "/api/projects", json={"name": "Pending project"}, headers=headers,
        )
        assert project.status_code == 200, project.text
        yield client, headers, project.json()["project_id"], calls


def _pdf_file(name: str, content: bytes):
    return (name, content, "application/pdf")


def _fake_run_diff(old_path, new_path, output_dir):
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    return {
        "summary": {"added": 1, "removed": 0, "modified": 0, "total_changes": 1},
        "added": [{"tag": "PT-101"}],
        "removed": [],
        "modified": [],
    }


def _create_revision(client, headers, project_id, monkeypatch, rev="A"):
    monkeypatch.setattr("scan2cad.run_diff", _fake_run_diff)
    return client.post(
        "/api/revisions",
        data={"project_id": project_id, "rev": rev},
        files={
            "old_pdf": _pdf_file("old.pdf", b"%PDF-1.7\\nold"),
            "new_pdf": _pdf_file("new.pdf", b"%PDF-1.7\\nnew"),
        },
        headers=headers,
    )


def test_pending_creation_does_not_notify_when_flag_is_unset(pending_context, monkeypatch):
    client, headers, project_id, calls = pending_context
    monkeypatch.delenv("PID_NOTIFY_ON_PENDING", raising=False)

    response = _create_revision(client, headers, project_id, monkeypatch)
    assert response.status_code == 200, response.text
    assert calls == []


def test_pending_creation_sends_distinct_review_message_when_opted_in(pending_context, monkeypatch):
    client, headers, project_id, calls = pending_context
    monkeypatch.setenv("PID_NOTIFY_ON_PENDING", "true")

    response = _create_revision(client, headers, project_id, monkeypatch, "B")
    assert response.status_code == 200, response.text
    assert len(calls) == 1

    args, kwargs = calls[0]
    assert kwargs["message_type"] == "review_requested"
    cfg, summary, diff, project, revision = args[:5]
    review_subject, review_body = notify.build_message(
        summary, diff, project, revision, message_type=kwargs["message_type"],
    )
    approval_subject, approval_body = notify.build_message(
        summary, diff, project, revision,
    )
    assert review_subject.startswith("[REVIEW]")
    assert review_subject != approval_subject
    assert review_body != approval_body


def test_approval_notification_still_fires_once_with_unchanged_message(pending_context, monkeypatch):
    client, headers, project_id, calls = pending_context
    monkeypatch.delenv("PID_NOTIFY_ON_PENDING", raising=False)

    created = _create_revision(client, headers, project_id, monkeypatch, "C")
    assert created.status_code == 200, created.text
    assert calls == []

    approved = client.post(
        f"/api/revisions/{created.json()['revision_id']}/approve", headers=headers,
    )
    assert approved.status_code == 200, approved.text
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert kwargs == {}
    _, summary, diff, project, revision = args[:5]
    subject, body = notify.build_message(summary, diff, project, revision)
    assert subject == f"[P&ID] {project} rev {revision} - 1 added / 0 removed / 0 modified"
    assert "Summary: 1 added, 0 removed, 0 modified" in body


def test_pending_queue_is_owner_scoped_and_includes_change_counts(pending_context):
    client, headers, project_id, _ = pending_context
    own_pending = store.add_revision(
        project_id, "OWN-PENDING", "sha-own-pending",
        [{"tag": "PT-1", "change_type": "added", "field": "tag", "new_value": "PT-1"},
         {"tag": "PT-1", "change_type": "added", "field": "unit", "new_value": "bar"}],
    )
    store.add_revision(project_id, "OWN-APPROVED", "sha-own-approved", [], status="approved")

    other = client.post("/api/auth/register", json={
        "email": "other-owner@example.com", "password": "secure-password",
    })
    assert other.status_code == 200, other.text
    other_id = other.json()["user_id"]
    other_project = store.create_project("Other project", other_id)
    other_pending = store.add_revision(
        other_project, "OTHER-PENDING", "sha-other",
        [{"tag": "FT-2", "change_type": "added", "field": "tag", "new_value": "FT-2"}],
    )

    response = client.get("/api/revisions/pending", headers=headers)
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["id"] for row in rows] == [own_pending]
    assert rows[0]["project_name"] == "Pending project"
    assert rows[0]["rev"] == "OWN-PENDING"
    assert rows[0]["created_at"]
    assert rows[0]["change_count"] == 2
    assert other_pending not in {row["id"] for row in rows}

    unauthenticated = client.get("/api/revisions/pending")
    assert unauthenticated.status_code == 401
