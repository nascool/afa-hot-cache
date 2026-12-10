from pathlib import Path

import pytest

from afa.memory.checkpoint import CheckpointManager
from afa.memory.db import SQLiteStore
from afa.memory.events import EventStore
from afa.memory.graph import EvidenceGraph
from afa.storage.local import LocalDurableStore


class ToggleVerifyStore(LocalDurableStore):
    verification_enabled = True

    def verify(self, key: str, expected_sha256: str) -> bool:
        return self.verification_enabled and super().verify(key, expected_sha256)


def initialized(path: Path) -> SQLiteStore:
    store = SQLiteStore(path)
    store.initialize()
    return store


def test_failed_cp2_does_not_replace_verified_cp1_head(tmp_path):
    db = initialized(tmp_path / "active.sqlite")
    events = EventStore(db)
    durable = ToggleVerifyStore(tmp_path / "durable")
    manager = CheckpointManager(db, events, durable, tmp_path / "HEAD.json")
    events.append("CP1_STATE", actor_type="SYSTEM")
    cp1 = manager.create()
    durable.verification_enabled = False
    events.append("CP2_STATE", actor_type="SYSTEM")
    with pytest.raises(RuntimeError, match="verification failed"):
        manager.create()
    assert manager.read_head()["checkpoint_id"] == cp1["checkpoint_id"]
    db.close()


def test_checkpoint_restore_preserves_task_graph_event_and_checkpoint_identity(tmp_path):
    active_path = tmp_path / "active.sqlite"
    db = initialized(active_path)
    with db.transaction() as connection:
        connection.execute("INSERT INTO tasks(task_id,objective,status) VALUES('TASK_X','restore test','RUNNING')")
    graph = EvidenceGraph(db)
    graph.add_node("TASK_X", "TASK", "restore test")
    graph.add_node("ART_X", "ARTIFACT", "restore evidence")
    graph.add_edge("TASK_X", "PRODUCED", "ART_X", source_type="DETERMINISTIC", confidence=1.0)
    events = EventStore(db)
    event = events.append("TASK_RUNNING", actor_type="SYSTEM", task_id="TASK_X")
    durable = LocalDurableStore(tmp_path / "durable")
    head_path = tmp_path / "HEAD.json"
    manager = CheckpointManager(db, events, durable, head_path)
    checkpoint = manager.create({"purpose": "restore-test"})
    db.close()
    active_path.unlink()
    for sidecar in (active_path.with_suffix(".sqlite-wal"), active_path.with_suffix(".sqlite-shm")):
        sidecar.unlink(missing_ok=True)

    restored_db = initialized(active_path)
    restored_events = EventStore(restored_db)
    restored_manager = CheckpointManager(restored_db, restored_events, durable, head_path)
    result = restored_manager.restore()
    task = restored_db.connection.execute("SELECT task_id,status FROM tasks WHERE task_id='TASK_X'").fetchone()
    edge_count = restored_db.connection.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0]
    assert tuple(task) == ("TASK_X", "RUNNING")
    assert edge_count == 1
    assert restored_events.last_seq() == event["seq"] == checkpoint["event_seq"]
    assert result["checkpoint_id"] == checkpoint["checkpoint_id"]
    restored_db.close()

