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
