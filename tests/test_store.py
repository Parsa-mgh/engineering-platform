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
