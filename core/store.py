"""SQLite-backed project and revision store (stdlib only)."""
from __future__ import annotations
import hashlib, json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
_STATUSES={"draft","pending","approved","rejected"}
_DB_PATH: str | None=None
def _path(): return _DB_PATH or os.getenv("PID_DB_PATH","./data/pid.db")
def _connect():
    connection=sqlite3.connect(_path(),timeout=30); connection.row_factory=sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON"); return connection
def init_db(path=None):
    global _DB_PATH
    if path is not None: _DB_PATH=str(path)
    db_path=_path(); Path(db_path).expanduser().parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(db_path,timeout=30) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS revisions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,rev TEXT NOT NULL,
          pdf_sha256 TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('draft','pending','approved','rejected')),
          created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id));
        CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY AUTOINCREMENT,revision_id TEXT NOT NULL,
          tag TEXT NOT NULL,change_type TEXT NOT NULL,field TEXT NOT NULL,old_value TEXT,new_value TEXT,
          FOREIGN KEY(revision_id) REFERENCES revisions(id));
        CREATE INDEX IF NOT EXISTS idx_revisions_project ON revisions(project_id);
        CREATE INDEX IF NOT EXISTS idx_changes_revision ON changes(revision_id);
        """)
        columns={r[1] for r in db.execute("PRAGMA table_info(projects)")}
        if "owner_id" not in columns: db.execute("ALTER TABLE projects ADD COLUMN owner_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_id)")
def _now(): return datetime.now(timezone.utc).isoformat()
def _value(value):
    if value is None: return None
    if isinstance(value,(dict,list,tuple,bool,int,float)): return json.dumps(value,ensure_ascii=False)
    return str(value)
def create_project(name,owner_id=None):
    init_db(); project_id=str(uuid.uuid4())
    with _connect() as db: db.execute("INSERT INTO projects(id,name,created_at,owner_id) VALUES(?,?,?,?)",(project_id,name,_now(),owner_id))
    return project_id
def list_projects(owner_id):
    init_db()
    with _connect() as db:
        rows=db.execute("""SELECT p.id AS project_id,p.name,p.created_at,COUNT(r.id) AS revision_count
          FROM projects p LEFT JOIN revisions r ON r.project_id=p.id WHERE p.owner_id=?
          GROUP BY p.id,p.name,p.created_at ORDER BY p.created_at DESC,p.id""",(owner_id,)).fetchall()
    return [dict(r) for r in rows]
def project_belongs_to(project_id,owner_id):
    init_db()
    with _connect() as db: return db.execute("SELECT 1 FROM projects WHERE id=? AND owner_id=?",(project_id,owner_id)).fetchone() is not None
def add_revision(project_id,rev,pdf_sha256,changes):
    init_db(); revision_id=str(uuid.uuid4())
    with _connect() as db:
        db.execute("INSERT INTO revisions(id,project_id,rev,pdf_sha256,status,created_at) VALUES(?,?,?,?,?,?)",(revision_id,project_id,rev,pdf_sha256,"pending",_now()))
        db.executemany("INSERT INTO changes(revision_id,tag,change_type,field,old_value,new_value) VALUES(?,?,?,?,?,?)",
          [(revision_id,str(x.get("tag","")),str(x.get("change_type","")),str(x.get("field","")),_value(x.get("old_value")),_value(x.get("new_value"))) for x in changes])
    return revision_id
def set_status(revision_id,status):
    if status not in _STATUSES: return False
    init_db()
    with _connect() as db: return db.execute("UPDATE revisions SET status=? WHERE id=?",(status,revision_id)).rowcount>0
def list_revisions(project_id):
    init_db()
    with _connect() as db:
        rows=db.execute("""SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.pdf_sha256,r.status,r.created_at
          FROM revisions r JOIN projects p ON p.id=r.project_id WHERE r.project_id=? ORDER BY r.created_at DESC,r.id""",(project_id,)).fetchall()
    return [dict(r) for r in rows]
def list_revisions_for_revision(revision_id):
    init_db()
    with _connect() as db:
        rows=db.execute("""SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.pdf_sha256,r.status,r.created_at,p.owner_id
          FROM revisions r JOIN projects p ON p.id=r.project_id WHERE r.id=?""",(revision_id,)).fetchall()
    return [dict(r) for r in rows]
def get_changes(revision_id):
    init_db()
    with _connect() as db:
        rows=db.execute("SELECT id,revision_id,tag,change_type,field,old_value,new_value FROM changes WHERE revision_id=? ORDER BY id",(revision_id,)).fetchall()
    return [dict(r) for r in rows]
def sha256_file(path):
    digest=hashlib.sha256()
    with open(path,"rb") as source:
        for chunk in iter(lambda:source.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
