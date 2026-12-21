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
