from afa.memory.db import SQLiteStore
from afa.memory.schema import REQUIRED_TABLES, SCHEMA_VERSION


def test_sqlite_initialization_and_pragmas(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        assert REQUIRED_TABLES <= db.table_names()
        assert db.connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert db.connection.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert db.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        version = db.connection.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]
        assert int(version) == SCHEMA_VERSION == 1

