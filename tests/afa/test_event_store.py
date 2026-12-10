import sqlite3

import pytest

from afa.memory.db import SQLiteStore
from afa.memory.events import EventStore


def test_event_append_read_queries_and_sequence(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        events = EventStore(db)
        first = events.append("TASK_CREATED", actor_type="USER", task_id="TASK_A", payload={"status": "PENDING"}, evidence=["DIR_1"])
        second = events.append("TASK_STARTED", actor_type="AGENT", actor_id="AGENT_1", task_id="TASK_A")
        assert first["seq"] == 1
        assert second["seq"] == 2
        assert events.get(1)["payload"] == {"status": "PENDING"}
        assert events.get_after_seq(1)[0]["event_type"] == "TASK_STARTED"
        assert len(events.get_for_task("TASK_A")) == 2
        assert events.last_seq() == 2


def test_events_cannot_be_updated_or_deleted(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        events = EventStore(db)
        event = events.append("IMMUTABLE", actor_type="SYSTEM")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            db.connection.execute("UPDATE events SET event_type='CHANGED' WHERE seq=?", (event["seq"],))
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            db.connection.execute("DELETE FROM events WHERE seq=?", (event["seq"],))

