from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from api import main
from core import store


@pytest.fixture
def audit_context(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "audit.db"))
    monkeypatch.setenv("PID_SECRET_KEY", "revision-audit-test-secret")
    notifications = []
    monkeypatch.setattr(main, "notify_all", lambda *args, **kwargs: notifications.append(args))

    with TestClient(main.app) as client:
        users = {}
        for label in ("a", "b"):
            email = f"user-{label}@example.com"
            registered = client.post(
                "/api/auth/register",
                json={"email": email, "password": "secure-password"},
            )
            assert registered.status_code == 200, registered.text
            logged_in = client.post(
                "/api/auth/login",
                json={"email": email, "password": "secure-password"},
            )
            assert logged_in.status_code == 200, logged_in.text
            users[label] = {
                "id": registered.json()["user_id"],
                "email": email,
                "headers": {"Authorization": f"Bearer {logged_in.json()['token']}"},
            }

        project_ids = {}
        revision_ids = {}
        for label in ("a", "b"):
            project_ids[label] = store.create_project(f"Project {label}", users[label]["id"])
            revision_ids[label] = store.add_revision(
                project_ids[label], "A", f"sha-{label}", [], status="pending"
            )

        yield client, users, project_ids, revision_ids, notifications


def test_approve_records_authenticated_user_and_utc_timestamp(audit_context):
    client, users, project_ids, revision_ids, notifications = audit_context
    revision_id = revision_ids["a"]

    pending = store.get_revision(revision_id)
    assert pending["status"] == "pending"
    assert pending["decided_by"] is None
    assert pending["decided_at"] is None

    response = client.post(
        f"/api/revisions/{revision_id}/approve",
        headers=users["a"]["headers"],
    )
    assert response.status_code == 200, response.text

    revision = store.get_revision(revision_id)
    assert revision["status"] == "approved"
    assert revision["decided_by"] == users["a"]["id"]
    parsed = datetime.fromisoformat(revision["decided_at"])
    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0

    listed = client.get(
        f"/api/projects/{project_ids['a']}/revisions",
        headers=users["a"]["headers"],
    )
    assert listed.status_code == 200
    row = listed.json()[0]
    assert row["decided_by"] == users["a"]["id"]
    assert row["decided_by_email"] == users["a"]["email"]
    assert row["decided_at"] == revision["decided_at"]
    assert len(notifications) == 1


def test_reject_records_authenticated_user_b(audit_context):
    client, users, project_ids, revision_ids, notifications = audit_context
    revision_id = revision_ids["b"]

    response = client.post(
        f"/api/revisions/{revision_id}/reject",
        headers=users["b"]["headers"],
    )
    assert response.status_code == 200, response.text

    revision = store.get_revision(revision_id)
    assert revision["status"] == "rejected"
    assert revision["decided_by"] == users["b"]["id"]
    parsed = datetime.fromisoformat(revision["decided_at"])
    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0
    assert notifications == []


def test_revision_audit_columns_migrate_existing_database(tmp_path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "legacy-audit.db"
    with sqlite3.connect(db_path) as db:
        db.executescript("""
            CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE revisions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,rev TEXT NOT NULL,
                pdf_sha256 TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
        """)
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(db_path))
    store.init_db()
    with sqlite3.connect(db_path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(revisions)")}
    assert {"decided_by", "decided_at"} <= columns
