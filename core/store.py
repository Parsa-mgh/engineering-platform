"""SQLite-backed project and revision store (stdlib only)."""
from __future__ import annotations
import hashlib, json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_STATUSES = {"draft", "pending", "approved", "rejected"}
_DB_PATH: str | None = None

def _path() -> str:
    return _DB_PATH or os.getenv("PID_DB_PATH", "./data/pid.db")

def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_path(), timeout=30)
    connection.row_factory = sqlite3.Row
    return connection

def init_db(path: str | os.PathLike[str] | None = None) -> None:
    global _DB_PATH
    if path is not None:
        _DB_PATH = str(path)
    db_path = _path()
    Path(db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=30) as connection:
        connection.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS revisions (
          id TEXT PRIMARY KEY, project_id TEXT NOT NULL, rev TEXT NOT NULL,
          pdf_sha256 TEXT NOT NULL,
          status TEXT NOT NULL CHECK(status IN ('draft','pending','approved','rejected')),
          created_at TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id)
        );
        CREATE TABLE IF NOT EXISTS changes (
          id INTEGER PRIMARY KEY AUTOINCREMENT, revision_id TEXT NOT NULL,
          tag TEXT NOT NULL, change_type TEXT NOT NULL, field TEXT NOT NULL,
          old_value TEXT, new_value TEXT,
          FOREIGN KEY(revision_id) REFERENCES revisions(id)
        );
        CREATE INDEX IF NOT EXISTS idx_revisions_project ON revisions(project_id);
        CREATE INDEX IF NOT EXISTS idx_changes_revision ON changes(revision_id);
        """)

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _value(value: Any) -> str | None:
    if value is None: return None
    if isinstance(value, (dict, list, tuple, bool, int, float)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)

def create_project(name: str) -> str:
    init_db()
    project_id = str(uuid.uuid4())
    with _connect() as db:
        db.execute("INSERT INTO projects (id,name,created_at) VALUES (?,?,?)",
                   (project_id, name, _now()))
    return project_id

def add_revision(project_id: str, rev: str, pdf_sha256: str, changes: list[dict]) -> str:
    init_db()
    revision_id = str(uuid.uuid4())
    with _connect() as db:
        db.execute("""INSERT INTO revisions
          (id,project_id,rev,pdf_sha256,status,created_at) VALUES (?,?,?,?,?,?)""",
          (revision_id, project_id, rev, pdf_sha256, "pending", _now()))
        db.executemany("""INSERT INTO changes
          (revision_id,tag,change_type,field,old_value,new_value) VALUES (?,?,?,?,?,?)""",
          [(revision_id, str(x.get("tag","")), str(x.get("change_type","")),
            str(x.get("field","")), _value(x.get("old_value")), _value(x.get("new_value")))
           for x in changes])
    return revision_id

def set_status(revision_id: str, status: str) -> bool:
    if status not in _STATUSES: return False
    init_db()
    with _connect() as db:
        cursor = db.execute("UPDATE revisions SET status=? WHERE id=?", (status, revision_id))
        return cursor.rowcount > 0

def list_revisions(project_id: str) -> list[dict]:
    init_db()
    with _connect() as db:
        rows = db.execute("""SELECT r.id,r.project_id,p.name AS project_name,r.rev,
          r.pdf_sha256,r.status,r.created_at FROM revisions r
          JOIN projects p ON p.id=r.project_id WHERE r.project_id=?
          ORDER BY r.created_at DESC,r.id""", (project_id,)).fetchall()
    return [dict(row) for row in rows]

def list_revisions_for_revision(revision_id: str) -> list[dict]:
    init_db()
    with _connect() as db:
        rows = db.execute("""SELECT r.id,r.project_id,p.name AS project_name,r.rev,
          r.pdf_sha256,r.status,r.created_at FROM revisions r
          JOIN projects p ON p.id=r.project_id WHERE r.id=?""", (revision_id,)).fetchall()
    return [dict(row) for row in rows]

def get_changes(revision_id: str) -> list[dict]:
    init_db()
    with _connect() as db:
        rows = db.execute("""SELECT id,revision_id,tag,change_type,field,old_value,new_value
          FROM changes WHERE revision_id=? ORDER BY id""", (revision_id,)).fetchall()
    return [dict(row) for row in rows]

def sha256_file(path: str | os.PathLike[str]) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
