import json
import sqlite3
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_backup_script_copies_database_and_project_storage(tmp_path):
    db_path = tmp_path / "source" / "pid.db"
    db_path.parent.mkdir()
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
        db.execute("INSERT INTO sample(value) VALUES('durable')")
    storage = tmp_path / "storage"
    project_file = storage / "projects" / "project-1" / "references" / "spec.pdf"
    project_file.parent.mkdir(parents=True)
    project_file.write_bytes(b"reference-content")
    output = tmp_path / "backup"

    result = subprocess.run([
        sys.executable, str(ROOT / "scripts" / "backup.py"),
        "--db", str(db_path), "--storage", str(storage), "--out", str(output),
    ], cwd=ROOT, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    manifest = json.loads((output / "manifest.json").read_text())
    assert {
        "created_at", "db_sha256", "file_count", "total_bytes",
        "app_version", "rule_set_version",
    } <= manifest.keys()
    assert manifest["app_version"] == "0.14.0"
    assert manifest["file_count"] == 2
    assert (output / "storage" / "projects" / "project-1" / "references" / "spec.pdf").read_bytes() == b"reference-content"
    with sqlite3.connect(output / "pid.db") as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT value FROM sample").fetchone()[0] == "durable"


def test_backup_refuses_repository_output(tmp_path):
    db_path = tmp_path / "source.db"
    with sqlite3.connect(db_path):
        pass
    result = subprocess.run([
        sys.executable, str(ROOT / "scripts" / "backup.py"),
        "--db", str(db_path), "--storage", str(tmp_path),
        "--out", str(ROOT / "should-not-be-created"),
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert "outside the repository" in result.stderr
