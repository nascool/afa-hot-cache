"""Append-only event log."""

from datetime import datetime, timezone
import json
from typing import Any

from afa.core.ids import new_id
from .db import SQLiteStore


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class EventStore:
    def __init__(self, db: SQLiteStore):
        self.db = db

    def append(self, event_type: str, *, actor_type: str, actor_id: str | None = None,
               project_id: str | None = None, mission_id: str | None = None,
               task_id: str | None = None, attempt_id: str | None = None,
               session_id: str | None = None, payload: dict[str, Any] | None = None,
               evidence: list[str] | None = None, event_id: str | None = None,
               timestamp_utc: str | None = None) -> dict[str, Any]:
        if not event_type.strip() or not actor_type.strip():
            raise ValueError("event_type and actor_type are required")
        values = (
            event_id or new_id("TRUN"), timestamp_utc or utc_now(), event_type,
            project_id, mission_id, task_id, attempt_id, session_id, actor_type, actor_id,
            json.dumps(payload or {}, sort_keys=True, separators=(",", ":")),
            json.dumps(evidence or [], sort_keys=True, separators=(",", ":")),
        )
        with self.db.transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO events(event_id,timestamp_utc,event_type,project_id,mission_id,task_id,attempt_id,session_id,actor_type,actor_id,payload_json,evidence_json) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", values,
            )
            seq = int(cursor.lastrowid)
        return self.get(seq)

    def get(self, seq: int) -> dict[str, Any]:
        row = self.db.connection.execute("SELECT * FROM events WHERE seq=?", (seq,)).fetchone()
        if row is None:
            raise KeyError(seq)
        return self._decode(row)

    def get_after_seq(self, seq: int) -> list[dict[str, Any]]:
        rows = self.db.connection.execute("SELECT * FROM events WHERE seq>? ORDER BY seq", (seq,)).fetchall()
        return [self._decode(row) for row in rows]

    def get_for_task(self, task_id: str) -> list[dict[str, Any]]:
        rows = self.db.connection.execute("SELECT * FROM events WHERE task_id=? ORDER BY seq", (task_id,)).fetchall()
        return [self._decode(row) for row in rows]

    def last_seq(self) -> int:
        row = self.db.connection.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()
        return int(row[0])

    def flush(self) -> None:
        self.db.flush()

    @staticmethod
    def _decode(row: object) -> dict[str, Any]:
        result = dict(row)  # type: ignore[arg-type]
        result["payload"] = json.loads(result.pop("payload_json"))
        result["evidence"] = json.loads(result.pop("evidence_json"))
        return result

