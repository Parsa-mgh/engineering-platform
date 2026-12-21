"""Per-project persistence for inferred document registers."""
from __future__ import annotations
from datetime import datetime, timezone
from core import store
from core.doc_taxonomy import classify_many, summarise, families


def _project_exists(db, project_id):
    if db.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone() is None:
        raise ValueError("Project not found")


def replace_register(project_id, titles) -> dict:
    classified = classify_many(titles)
    created_at = datetime.now(timezone.utc).isoformat()
    with store._connect() as db:
        _project_exists(db, project_id)
        db.execute("DELETE FROM document_register WHERE project_id=?", (project_id,))
        db.executemany(
            """INSERT INTO document_register(
                project_id,seq,title,discipline,normalised_title,preparable_class,layer,unit,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?)""",
            [(project_id, i + 1, row["title"], row["discipline"], row["normalised_title"],
              row["preparable_class"], row["layer"], row["unit"], created_at)
             for i, row in enumerate(classified)],
        )
    return summarise(classified)


def get_register(project_id) -> list[dict]:
    with store._connect() as db:
        _project_exists(db, project_id)
        rows = db.execute(
            """SELECT seq,title,discipline,normalised_title,preparable_class,layer,unit
               FROM document_register WHERE project_id=? ORDER BY seq,id""", (project_id,)
        ).fetchall()
    return [dict(row) for row in rows]


def register_summary(project_id) -> list[dict]:
    return summarise(get_register(project_id))


def register_families(project_id, code) -> list:
    return families(get_register(project_id), code)


def clear_register(project_id) -> int:
    with store._connect() as db:
        _project_exists(db, project_id)
        cursor = db.execute("DELETE FROM document_register WHERE project_id=?", (project_id,))
        return cursor.rowcount


# Built-in catalogue-backed project document register (separate from uploaded title registers).
import uuid
from core.config import DOC_CATALOGUE
from core.document_catalogue import instantiate

def _project_exists_for_documents(db, project_id):
    if db.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone() is None:
        raise ValueError("Project not found")

def seed_project(project_id, selected_sections=None):
    records=instantiate(project_id,selected_sections)
    with store._connect() as db:
        _project_exists_for_documents(db,project_id); before=db.total_changes
        db.executemany("""INSERT OR IGNORE INTO project_documents(id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
          [(str(uuid.uuid4()),r["project_id"],r["family_code"],r["family_en"],r["family_fa"],r["discipline"],r["preparable_class"],r["layer"],r["status"],r["notes"],r["created_at"]) for r in records])
        return db.total_changes-before

def list_documents(project_id):
    with store._connect() as db:
        _project_exists_for_documents(db,project_id)
        rows=[dict(r) for r in db.execute("SELECT id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at FROM project_documents WHERE project_id=?",(project_id,)).fetchall()]
    order={s["code"]:s["order"] for s in DOC_CATALOGUE["SECTIONS"]}
    return sorted(rows,key=lambda r:(order[r["discipline"]],r["family_code"]))

def summary(project_id):
    rows=list_documents(project_id)
    return [{**s,"families":sum(r["discipline"]==s["code"] for r in rows),"preparable":sum(r["discipline"]==s["code"] and bool(r["preparable_class"]) for r in rows),"manual":sum(r["discipline"]==s["code"] and not r["preparable_class"] for r in rows)} for s in DOC_CATALOGUE["SECTIONS"]]

def set_status(project_id,family_code,status,notes=None):
    if status not in DOC_CATALOGUE["STATUSES"]: raise ValueError("Invalid document status")
    with store._connect() as db:
        _project_exists_for_documents(db,project_id)
        cur=db.execute("UPDATE project_documents SET status=?,notes=COALESCE(?,notes) WHERE project_id=? AND family_code=?",(status,notes,project_id,family_code))
        if not cur.rowcount:return None
        row=db.execute("SELECT id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at FROM project_documents WHERE project_id=? AND family_code=?",(project_id,family_code)).fetchone()
        return dict(row)

def clear_project(project_id):
    with store._connect() as db:
        _project_exists_for_documents(db,project_id)
        return db.execute("DELETE FROM project_documents WHERE project_id=?",(project_id,)).rowcount
