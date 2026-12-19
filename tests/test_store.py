import sqlite3
from core import store

def test_store_round_trip_and_schema(tmp_path):
    store.init_db(tmp_path / "nested" / "test.db")
    project_id = store.create_project("Unit 'A';")
    revision_id = store.add_revision(project_id, "B", "abc123", [
        {"tag":"PT-1001","change_type":"modified","field":"range",
         "old_value":"0-10","new_value":"0-20"}])
    rows = store.list_revisions(project_id)
    assert rows[0]["id"] == revision_id and rows[0]["status"] == "pending"
    assert rows[0]["project_name"] == "Unit 'A';"
    changes = store.get_changes(revision_id)
    assert len(changes) == 1 and changes[0]["tag"] == "PT-1001"
    assert changes[0]["old_value"] == "0-10" and changes[0]["new_value"] == "0-20"
    assert store.set_status(revision_id, "approved")
    assert not store.set_status(revision_id, "invalid")
    with store._connect() as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"projects","revisions","changes"} <= tables

def test_sql_injection_like_name_is_literal(tmp_path):
    store.init_db(tmp_path / "literal.db")
    name = "Unit'); DROP TABLE projects; --"
    project_id = store.create_project(name)
    with store._connect() as db:
        row = db.execute("SELECT name FROM projects WHERE id=?", (project_id,)).fetchone()
    assert row["name"] == name



def test_generated_document_template_fingerprint_nullable_by_deliverable_type(tmp_path):
    store.init_db(tmp_path / "generated-documents.db")
    project_id = store.create_project("Template provenance")
    revision_id = store.add_revision(project_id, "A", "sha256", [])
    drawing = store.add_generated_document(
        project_id, revision_id, "LOOP_DWG", "loop.dxf", "rules123",
        "user-1", template_fingerprint="a1b2c3d4",
    )
    workbook = store.add_generated_document(
        project_id, revision_id, "IO_LIST", "io.xlsx", "rules123", "user-1"
    )
    rows = {row["doc_id"]: row for row in
            store.list_generated_documents(project_id, "LOOP_DWG") +
            store.list_generated_documents(project_id, "IO_LIST")}
    assert drawing["template_fingerprint"] == "a1b2c3d4"
    assert workbook["template_fingerprint"] is None
    assert rows["LOOP_DWG"]["template_fingerprint"] == "a1b2c3d4"
    assert rows["IO_LIST"]["template_fingerprint"] is None
    with store._connect() as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(generated_documents)")}
    assert "template_fingerprint" in columns



def test_generated_documents_fingerprint_migration_is_additive(tmp_path):
    db_path = tmp_path / "legacy-generated-documents.db"
    with sqlite3.connect(db_path) as db:
        db.execute("""
            CREATE TABLE generated_documents(
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                revision_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                rule_set_version TEXT NOT NULL,
                created_at TEXT NOT NULL,
                created_by TEXT NOT NULL
            )
        """)
        db.execute("""
            INSERT INTO generated_documents(
                id, project_id, revision_id, doc_id, filename,
                rule_set_version, created_at, created_by
            ) VALUES('legacy-id','p','r','IO_LIST','io.xlsx','rules','now','user')
        """)
    store.init_db(db_path)
    with store._connect() as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(generated_documents)")}
        row = db.execute(
            "SELECT id, template_fingerprint FROM generated_documents WHERE id='legacy-id'"
        ).fetchone()
    assert "template_fingerprint" in columns
    assert row["id"] == "legacy-id"
    assert row["template_fingerprint"] is None


def test_project_references_round_trip_and_schema(tmp_path):
    store.init_db(tmp_path / "references.db")
    project_id = store.create_project("Reference project", "owner")
    row = store.add_project_reference(project_id, "standard", "IEC.pdf", "a1b2c3d4", 123, "owner")
    assert row["project_id"] == project_id and row["kind"] == "standard"
    assert store.list_project_references(project_id)[0]["id"] == row["id"]
    assert store.get_project_reference(project_id, row["id"])["fingerprint"] == "a1b2c3d4"
    assert store.delete_project_reference(project_id, row["id"])["id"] == row["id"]
    assert store.get_project_reference(project_id, row["id"]) is None
    with store._connect() as db:
        columns = {r[1] for r in db.execute("PRAGMA table_info(project_references)")}
    assert {"id", "project_id", "kind", "filename", "fingerprint", "size_bytes", "created_at", "created_by"} <= columns
