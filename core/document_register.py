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


# Built-in catalogue-backed project document register. The upload-register API above is unchanged.
from core.config import DOC_CATALOGUE
from core.document_catalogue import instantiate
import uuid

def _project_exists_for_documents(db, project_id):
    _project_exists(db, project_id)

def seed_from_catalogue(project_id, selected_sections=None):
    records = instantiate(selected_sections)
    with store._connect() as db:
        _project_exists_for_documents(db, project_id)
        before = db.total_changes
        db.executemany(
            """INSERT OR IGNORE INTO project_documents(
                id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            [(str(uuid.uuid4()), project_id, row["family_code"], row["family_en"], row["family_fa"],
              row["discipline"], row["preparable_class"], row["layer"], row["status"], row["notes"],
              datetime.now(timezone.utc).isoformat()) for row in records],
        )
        inserted = db.total_changes - before
        total = db.execute("SELECT COUNT(*) FROM project_documents WHERE project_id=?", (project_id,)).fetchone()[0]
    return {"inserted": inserted, "total": total}

def seed_project(project_id, selected_sections=None):
    return seed_from_catalogue(project_id, selected_sections)["inserted"]

def list_documents(project_id):
    from core.document_catalogue import sections
    with store._connect() as db:
        _project_exists(db, project_id)
        rows = [dict(row) for row in db.execute(
            """SELECT id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at
               FROM project_documents WHERE project_id=?""", (project_id,)
        ).fetchall()]
    order = {section["code"]: index for index, section in enumerate(sections())}
    return sorted(rows, key=lambda row: (order[row["discipline"]], row["family_en"].casefold()))

def summary(project_id):
    from core.document_catalogue import sections
    rows = list_documents(project_id)
    return [{"code": section["code"], "name_en": section["name_en"], "name_fa": section["name_fa"],
             "families": sum(row["discipline"] == section["code"] for row in rows),
             "preparable": sum(row["discipline"] == section["code"] and bool(row["preparable_class"]) for row in rows),
             "manual": sum(row["discipline"] == section["code"] and not row["preparable_class"] for row in rows)}
            for section in sections()]

def set_status(project_id, family_code, status, notes=None):
    if status not in DOC_CATALOGUE["STATUSES"]:
        raise ValueError("Invalid document status")
    with store._connect() as db:
        _project_exists(db, project_id)
        cursor = db.execute(
            "UPDATE project_documents SET status=?,notes=COALESCE(?,notes) WHERE project_id=? AND family_code=?",
            (status, notes, project_id, family_code))
        if not cursor.rowcount:
            return None
        row = db.execute(
            """SELECT id,project_id,family_code,family_en,family_fa,discipline,preparable_class,layer,status,notes,created_at
               FROM project_documents WHERE project_id=? AND family_code=?""", (project_id, family_code)).fetchone()
        return dict(row)

def clear_project(project_id):
    with store._connect() as db:
        _project_exists(db, project_id)
        return db.execute("DELETE FROM project_documents WHERE project_id=?", (project_id,)).rowcount
