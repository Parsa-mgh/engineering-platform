"""SQLite-backed project and revision store (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.config import SQLITE_PRAGMAS

_STATUSES = {"draft", "pending", "approved", "rejected"}
_DB_PATH: str | None = None


def _path():
    return _DB_PATH or os.getenv("PID_DB_PATH", "./data/pid.db")


def connect_database(path, timeout=30):
    """Open SQLite with the shared durability and integrity pragmas."""
    db_path = Path(path).expanduser()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path), timeout=timeout)
    connection.row_factory = sqlite3.Row
    for pragma in SQLITE_PRAGMAS:
        connection.execute(f"PRAGMA {pragma}")
    return connection


def _connect():
    return connect_database(_path())


def init_db(path=None):
    global _DB_PATH
    if path is not None:
        _DB_PATH = str(path)
    db_path = _path()
    Path(db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    with connect_database(db_path, timeout=30) as db:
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
        CREATE TABLE IF NOT EXISTS generated_documents(
          id TEXT PRIMARY KEY,
          project_id TEXT NOT NULL,
          revision_id TEXT NOT NULL,
          doc_id TEXT NOT NULL,
          filename TEXT NOT NULL,
          rule_set_version TEXT NOT NULL,
          template_fingerprint TEXT NULL,
          created_at TEXT NOT NULL,
          created_by TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id),
          FOREIGN KEY(revision_id) REFERENCES revisions(id)
        );
        CREATE INDEX IF NOT EXISTS idx_generated_documents_project_doc
          ON generated_documents(project_id,doc_id,created_at DESC,id DESC);
        CREATE TABLE IF NOT EXISTS document_register(
          id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, seq INTEGER,
          title TEXT NOT NULL, discipline TEXT, normalised_title TEXT,
          preparable_class TEXT, layer TEXT, unit TEXT, created_at TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id)
        );
        CREATE INDEX IF NOT EXISTS idx_document_register_project_discipline
          ON document_register(project_id, discipline);
        CREATE TABLE IF NOT EXISTS project_documents(
          id TEXT PRIMARY KEY, project_id TEXT NOT NULL, family_code TEXT NOT NULL,
          family_en TEXT NOT NULL, family_fa TEXT NOT NULL, discipline TEXT NOT NULL,
          preparable_class TEXT NOT NULL, layer TEXT NOT NULL, status TEXT NOT NULL,
          notes TEXT, created_at TEXT NOT NULL, UNIQUE(project_id,family_code),
          FOREIGN KEY(project_id) REFERENCES projects(id));
        CREATE INDEX IF NOT EXISTS idx_project_documents_project_discipline ON project_documents(project_id,discipline);
        CREATE TABLE IF NOT EXISTS project_references(
          id TEXT PRIMARY KEY,
          project_id TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('dxf_template','standard','design_basis','other')),
          filename TEXT NOT NULL,
          fingerprint TEXT NOT NULL,
          size_bytes INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          created_by TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id)
        );
        CREATE INDEX IF NOT EXISTS idx_project_references_project
          ON project_references(project_id,created_at DESC,id DESC);
        """)
        generated_columns = {row[1] for row in db.execute("PRAGMA table_info(generated_documents)")}
        if "template_fingerprint" not in generated_columns:
            db.execute("ALTER TABLE generated_documents ADD COLUMN template_fingerprint TEXT NULL")
        revision_columns = {row[1] for row in db.execute("PRAGMA table_info(revisions)")}
        if "pdf_path" not in revision_columns:
            db.execute("ALTER TABLE revisions ADD COLUMN pdf_path TEXT")
        if "compared_to" not in revision_columns:
            db.execute("ALTER TABLE revisions ADD COLUMN compared_to TEXT")
        if "decided_by" not in revision_columns:
            db.execute("ALTER TABLE revisions ADD COLUMN decided_by TEXT")
        if "decided_at" not in revision_columns:
            db.execute("ALTER TABLE revisions ADD COLUMN decided_at TEXT")
        if "overlay_path" not in revision_columns:
            db.execute("ALTER TABLE revisions ADD COLUMN overlay_path TEXT")
        project_columns = {row[1] for row in db.execute("PRAGMA table_info(projects)")}
        if "owner_id" not in project_columns:
            db.execute("ALTER TABLE projects ADD COLUMN owner_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_revisions_compared_to ON revisions(compared_to)")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _value(value):
    if value is None:
        return None
    if isinstance(value, (dict, list, tuple, bool, int, float)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def create_project(name, owner_id=None):
    init_db()
    project_id = str(uuid.uuid4())
    with _connect() as db:
        db.execute(
            "INSERT INTO projects(id,name,created_at,owner_id) VALUES(?,?,?,?)",
            (project_id, name, _now(), owner_id),
        )
    return project_id


def list_projects(owner_id):
    init_db()
    with _connect() as db:
        rows = db.execute("""SELECT p.id AS project_id,p.name,p.created_at,COUNT(r.id) AS revision_count
          FROM projects p LEFT JOIN revisions r ON r.project_id=p.id WHERE p.owner_id=?
          GROUP BY p.id,p.name,p.created_at ORDER BY p.created_at DESC,p.id""", (owner_id,)).fetchall()
    return [dict(row) for row in rows]


def project_belongs_to(project_id, owner_id):
    init_db()
    with _connect() as db:
        return db.execute(
            "SELECT 1 FROM projects WHERE id=? AND owner_id=?", (project_id, owner_id)
        ).fetchone() is not None


def add_revision(project_id, rev, pdf_sha256, changes, compared_to=None, status="pending", user_id=None):
    if status not in _STATUSES:
        raise ValueError("Invalid revision status")
    init_db()
    revision_id = str(uuid.uuid4())
    decided_at = _now() if status in {"approved", "rejected"} and user_id else None
    with _connect() as db:
        db.execute(
            """INSERT INTO revisions(id,project_id,rev,pdf_sha256,status,created_at,compared_to,decided_by,decided_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (revision_id, project_id, rev, pdf_sha256, status, _now(), compared_to, user_id if decided_at else None, decided_at),
        )
        db.executemany(
            """INSERT INTO changes(revision_id,tag,change_type,field,old_value,new_value)
               VALUES(?,?,?,?,?,?)""",
            [
                (
                    revision_id,
                    str(item.get("tag", "")),
                    str(item.get("change_type", "")),
                    str(item.get("field", "")),
                    _value(item.get("old_value")),
                    _value(item.get("new_value")),
                )
                for item in changes
            ],
        )
    return revision_id


def save_pdf(revision_id, src_path, storage_dir):
    """Persist a revision PDF under a generated revision-ID filename."""
    if not revision_id or Path(revision_id).name != revision_id or "/" in revision_id or "\\" in revision_id:
        raise ValueError("Invalid revision ID")
    directory = Path(storage_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    destination = (directory.resolve() / f"{revision_id}.pdf").resolve()
    if destination.parent != directory.resolve():
        raise ValueError("PDF destination escapes storage directory")
    shutil.copyfile(src_path, destination)
    init_db()
    with _connect() as db:
        updated = db.execute(
            "UPDATE revisions SET pdf_path=? WHERE id=?", (str(destination), revision_id)
        ).rowcount
    if not updated:
        destination.unlink(missing_ok=True)
        raise ValueError("Revision not found")
    return str(destination)



def save_overlay(revision_id, src_path, storage_dir):
    """Persist a revision overlay under a generated revision-ID filename."""
    if not revision_id or Path(revision_id).name != revision_id or "/" in revision_id or "\\" in revision_id:
        raise ValueError("Invalid revision ID")
    directory = Path(storage_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    destination = (directory.resolve() / f"{revision_id}_overlay.png").resolve()
    if destination.parent != directory.resolve():
        raise ValueError("Overlay destination escapes storage directory")
    shutil.copyfile(src_path, destination)
    init_db()
    with _connect() as db:
        updated = db.execute(
            "UPDATE revisions SET overlay_path=? WHERE id=?", (str(destination), revision_id)
        ).rowcount
    if not updated:
        destination.unlink(missing_ok=True)
        raise ValueError("Revision not found")
    return str(destination)


def get_overlay_path(revision_id):
    """Return the persisted overlay path, without exposing it through API payloads."""
    init_db()
    with _connect() as db:
        row = db.execute("SELECT overlay_path FROM revisions WHERE id=?", (revision_id,)).fetchone()
    return row["overlay_path"] if row and row["overlay_path"] else None


def get_pdf_path(revision_id):
    init_db()
    with _connect() as db:
        row = db.execute("SELECT pdf_path FROM revisions WHERE id=?", (revision_id,)).fetchone()
    return row["pdf_path"] if row and row["pdf_path"] else None


def latest_approved(project_id):
    init_db()
    with _connect() as db:
        row = db.execute(
            """SELECT id,project_id,rev,pdf_sha256,status,created_at,pdf_path,compared_to
               FROM revisions WHERE project_id=? AND status='approved'
               ORDER BY created_at DESC,id DESC LIMIT 1""",
            (project_id,),
        ).fetchone()
    return dict(row) if row else None


def set_status(revision_id, status, user_id=None):
    if status not in _STATUSES:
        return False
    init_db()
    decided_at = _now() if status in {"approved", "rejected"} else None
    with _connect() as db:
        return db.execute(
            """UPDATE revisions SET status=?, decided_by=?, decided_at=? WHERE id=?""",
            (status, user_id if decided_at else None, decided_at, revision_id),
        ).rowcount > 0


def list_revisions(project_id):
    init_db()
    with _connect() as db:
        rows = db.execute(
            """SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.pdf_sha256,r.status,
                      r.created_at,r.compared_to,previous.rev AS compared_to_rev,
                      r.decided_by,r.decided_at
               FROM revisions r JOIN projects p ON p.id=r.project_id
               LEFT JOIN revisions previous ON previous.id=r.compared_to
               WHERE r.project_id=? ORDER BY r.created_at DESC,r.id""",
            (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]



def list_pending_revisions(owner_id):
    """List only this owner's pending revisions, newest first, with change counts."""
    init_db()
    with _connect() as db:
        rows = db.execute(
            """SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.created_at,
                      COUNT(c.id) AS change_count
               FROM revisions r
               JOIN projects p ON p.id=r.project_id
               LEFT JOIN changes c ON c.revision_id=r.id
               WHERE p.owner_id=? AND r.status='pending'
               GROUP BY r.id,r.project_id,p.name,r.rev,r.created_at
               ORDER BY r.created_at DESC,r.id DESC""",
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_revisions_for_revision(revision_id):
    init_db()
    with _connect() as db:
        rows = db.execute(
            """SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.pdf_sha256,r.status,
                      r.created_at,r.compared_to,r.decided_by,r.decided_at,p.owner_id
               FROM revisions r JOIN projects p ON p.id=r.project_id WHERE r.id=?""",
            (revision_id,),
        ).fetchall()
    return [dict(row) for row in rows]



def get_revision(revision_id):
    """Return one revision, including its decision audit fields."""
    init_db()
    with _connect() as db:
        row = db.execute(
            """SELECT r.id,r.project_id,p.name AS project_name,r.rev,r.pdf_sha256,r.status,
                      r.created_at,r.compared_to,r.decided_by,r.decided_at
               FROM revisions r JOIN projects p ON p.id=r.project_id WHERE r.id=?""",
            (revision_id,),
        ).fetchone()
    return dict(row) if row else None


def get_changes(revision_id):
    init_db()
    with _connect() as db:
        rows = db.execute(
            """SELECT id,revision_id,tag,change_type,field,old_value,new_value
               FROM changes WHERE revision_id=? ORDER BY id""",
            (revision_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def add_generated_document(project_id, revision_id, doc_id, filename, rule_set_version, created_by,
                           template_fingerprint=None):
    """Record a generated deliverable without creating or changing a revision."""
    init_db()
    document_id = str(uuid.uuid4())
    created_at = _now()
    with _connect() as db:
        db.execute(
            """INSERT INTO generated_documents(
                id,project_id,revision_id,doc_id,filename,rule_set_version,
                template_fingerprint,created_at,created_by
            ) VALUES(?,?,?,?,?,?,?,?,?)""",
            (document_id, project_id, revision_id, doc_id, filename,
             rule_set_version, template_fingerprint, created_at, created_by),
        )
    return {
        "id": document_id, "project_id": project_id, "revision_id": revision_id,
        "doc_id": doc_id, "filename": filename, "rule_set_version": rule_set_version,
        "template_fingerprint": template_fingerprint,
        "created_at": created_at, "created_by": created_by,
    }


def list_generated_documents(project_id, doc_id=None):
    """Return project deliverable metadata, optionally filtered by document node."""
    init_db()
    with _connect() as db:
        if doc_id is None:
            rows = db.execute(
                """SELECT id,project_id,revision_id,doc_id,filename,rule_set_version,template_fingerprint,created_at,created_by
                   FROM generated_documents
                   WHERE project_id=?
                   ORDER BY created_at DESC,id DESC""",
                (project_id,),
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT id,project_id,revision_id,doc_id,filename,rule_set_version,template_fingerprint,created_at,created_by
                   FROM generated_documents
                   WHERE project_id=? AND doc_id=?
                   ORDER BY created_at DESC,id DESC""",
                (project_id, doc_id),
            ).fetchall()
    return [dict(row) for row in rows]

 
def add_project_reference(project_id, kind, filename, fingerprint, size_bytes, created_by):
    """Insert metadata for a project-owned reference file."""
    from core.config import REFERENCE_KINDS
    if kind not in REFERENCE_KINDS:
        raise ValueError("Invalid project reference kind")
    init_db()
    reference_id = str(uuid.uuid4())
    created_at = _now()
    with _connect() as db:
        db.execute(
            """INSERT INTO project_references(
                id,project_id,kind,filename,fingerprint,size_bytes,created_at,created_by
            ) VALUES(?,?,?,?,?,?,?,?)""",
            (reference_id, project_id, kind, filename, fingerprint, size_bytes, created_at, created_by),
        )
    return {
        "id": reference_id, "project_id": project_id, "kind": kind,
        "filename": filename, "fingerprint": fingerprint, "size_bytes": size_bytes,
        "created_at": created_at, "created_by": created_by,
    }


def list_project_references(project_id):
    init_db()
    with _connect() as db:
        rows = db.execute(
            """SELECT id,project_id,kind,filename,fingerprint,size_bytes,created_at,created_by
               FROM project_references WHERE project_id=?
               ORDER BY created_at DESC,id DESC""", (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_project_reference(project_id, reference_id):
    init_db()
    with _connect() as db:
        row = db.execute(
            """SELECT id,project_id,kind,filename,fingerprint,size_bytes,created_at,created_by
               FROM project_references WHERE project_id=? AND id=?""",
            (project_id, reference_id),
        ).fetchone()
    return dict(row) if row else None


def delete_project_reference(project_id, reference_id):
    init_db()
    with _connect() as db:
        row = db.execute(
            """SELECT id,project_id,kind,filename,fingerprint,size_bytes,created_at,created_by
               FROM project_references WHERE project_id=? AND id=?""",
            (project_id, reference_id),
        ).fetchone()
        if row is None:
            return None
        db.execute("DELETE FROM project_references WHERE project_id=? AND id=?", (project_id, reference_id))
    return dict(row)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
