from core.store import connect_database


def test_shared_sqlite_connection_applies_production_pragmas(tmp_path):
    db_path = tmp_path / "nested" / "pragmas.db"
    with connect_database(db_path) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA synchronous").fetchone()[0] == 1
