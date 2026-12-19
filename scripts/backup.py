#!/usr/bin/env python3
"""Create a consistent SQLite and project-storage backup."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import APP_VERSION, rule_set_version


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(db_path: Path, storage_path: Path, out_path: Path) -> dict:
    destination = out_path.expanduser().resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise ValueError(f"--out must be outside the repository: {ROOT}")
    source_db = db_path.expanduser().resolve()
    if not source_db.is_file():
        raise FileNotFoundError(f"SQLite database not found: {source_db}")
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"Backup output directory must be empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)

    backup_db = destination / "pid.db"
    with sqlite3.connect(str(source_db), timeout=30) as source:
        with sqlite3.connect(str(backup_db), timeout=30) as target:
            source.backup(target)

    storage_root = storage_path.expanduser().resolve()
    projects = storage_root / "projects"
    backup_projects = destination / "storage" / "projects"
    if projects.is_dir():
        shutil.copytree(projects, backup_projects, dirs_exist_ok=True)
    else:
        backup_projects.mkdir(parents=True, exist_ok=True)

    files = [backup_db, *[path for path in backup_projects.rglob("*") if path.is_file()]]
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "db_sha256": _sha256(backup_db),
        "file_count": len(files),
        "total_bytes": sum(path.stat().st_size for path in files),
        "app_version": APP_VERSION,
        "rule_set_version": rule_set_version(),
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="Source SQLite database path")
    parser.add_argument("--storage", required=True, help="PID_STORAGE_DIR root")
    parser.add_argument("--out", required=True, help="Backup directory outside the repository")
    args = parser.parse_args(argv)
    try:
        manifest = create_backup(Path(args.db), Path(args.storage), Path(args.out))
    except Exception as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
