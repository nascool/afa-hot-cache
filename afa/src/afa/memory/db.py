"""SQLite connection lifecycle and atomic snapshot operations."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

from .schema import SCHEMA_SQL, SCHEMA_VERSION


class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._configure()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._connection

    def _configure(self) -> None:
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA synchronous=FULL")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.execute("PRAGMA busy_timeout=5000")

    def initialize(self) -> None:
        self._connection.executescript(SCHEMA_SQL)
        self._connection.execute(
            "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(SCHEMA_VERSION),),
        )
        self._connection.commit()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._connection
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise

    def flush(self) -> None:
        self._connection.commit()

    def wal_checkpoint(self) -> None:
        self._connection.execute("PRAGMA wal_checkpoint(FULL)").fetchone()

    def backup_to(self, destination: str | Path) -> Path:
        target_path = Path(destination)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(target_path)
        try:
            self._connection.backup(target)
            target.commit()
        finally:
            target.close()
        return target_path

    def restore_from(self, source: str | Path) -> None:
        snapshot = sqlite3.connect(Path(source))
        try:
            snapshot.backup(self._connection)
            self._connection.commit()
        finally:
            snapshot.close()
        self._configure()

    def table_names(self) -> set[str]:
        rows = self._connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {row[0] for row in rows}

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "SQLiteStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
