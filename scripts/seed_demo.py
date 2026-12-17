"""Create a temporary, ready-to-approve demo P&ID revision."""
from __future__ import annotations

import os
import secrets
import shlex
import tempfile
from pathlib import Path

from core import auth, store
from scan2cad import run_diff
from tests.make_synthetic_pid import make_pid
from api.main import _change_rows

EMAIL = "demo@example.com"
TAGS_A = ["PT-1001", "FT-2005", "LSHH-401", "FCV-120", "TT-3002", "PDT-900"]
TAGS_B = ["PT-1001", "FT-2005", "LSHH-401", "FCV-121", "TT-3002", "PDT-900", "AIT-777"]


def _database_path() -> Path:
    configured = os.environ.get("PID_DB_PATH")
    if not configured:
        raise SystemExit("Set PID_DB_PATH to a persistent SQLite path outside the repository.")
    path = Path(configured).expanduser().resolve()
    repo_root = Path(__file__).resolve().parents[1]
    if path == repo_root or repo_root in path.parents:
        raise SystemExit("PID_DB_PATH must be outside the repository tree.")
    return path


def _get_or_reset_demo_user() -> tuple[str, str, str]:
    existing = auth.get_user_by_email(EMAIL)
    password = secrets.token_urlsafe(18)
    password_hash, salt = auth.hash_password(password)
    api_key = secrets.token_urlsafe(32)
    if existing:
        # Keep the existing identity but rotate credentials so this run can
        # print a usable password and API key without exposing old secrets.
        with store._connect() as db:
            db.execute(
                "UPDATE users SET pw_hash=?, pw_salt=?, api_key=? WHERE id=?",
                (password_hash, salt, api_key, existing["user_id"]),
            )
        return existing["user_id"], password, api_key
    user = auth.create_user(EMAIL, password)
    return user["user_id"], password, user["api_key"]


def main() -> None:
    db_path = _database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    store.init_db(db_path)

    user_id, password, api_key = _get_or_reset_demo_user()
    with store._connect() as db:
        row = db.execute(
            "SELECT id FROM projects WHERE owner_id=? AND name=? ORDER BY created_at LIMIT 1",
            (user_id, "Demo Plant"),
        ).fetchone()
    project_id = row["id"] if row else store.create_project("Demo Plant", user_id)

    with tempfile.TemporaryDirectory(prefix="scan2cad_demo_") as temp_dir:
        root = Path(temp_dir)
        pdf_a = make_pid(str(root / "revision_a.pdf"), TAGS_A, revision="A")
        pdf_b = make_pid(str(root / "revision_b.pdf"), TAGS_B, revision="B")
        report = run_diff(pdf_a, pdf_b, str(root / "diff"), dpi=400, ocr_mode="tesseract")
        if int(report.get("summary", {}).get("total_changes", 0)) < 1:
            raise RuntimeError("Synthetic revisions produced no detected changes.")
        revision_id = store.add_revision(
            project_id, "B", store.sha256_file(pdf_b), _change_rows(report)
        )

    base_url = os.getenv("SCAN2CAD_API_URL", "http://localhost:8000").rstrip("/")
    key = shlex.quote(api_key)
    revision = shlex.quote(revision_id)
    print(f"email={EMAIL}")
    print(f"password={password}")
    print(f"api_key={api_key}")
    print(f"project_id={project_id}")
    print(f"revision_id={revision_id}")
    print("\n# Approve the pending revision (sends configured notifications):")
    print(
        f"curl -X POST {shlex.quote(base_url + '/api/revisions/' + revision_id + '/approve')} "
        f"-H {shlex.quote('X-API-Key: ' + api_key)}"
    )
    print("\n# List the stored changes for this revision:")
    print(
        f"curl {shlex.quote(base_url + '/api/revisions/' + revision_id + '/changes')} "
        f"-H {shlex.quote('X-API-Key: ' + api_key)}"
    )


if __name__ == "__main__":
    main()
