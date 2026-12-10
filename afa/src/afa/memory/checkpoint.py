"""Verified atomic checkpoint creation and restoration."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tarfile
import tempfile
import threading
from typing import Any

from afa.core.ids import new_id
from afa.storage.base import DurableStore
from .db import SQLiteStore
from .events import EventStore
from .schema import SCHEMA_VERSION


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class CheckpointManager:
    def __init__(self, db: SQLiteStore, events: EventStore, durable_store: DurableStore, head_path: str | Path):
        self.db = db
        self.events = events
        self.durable_store = durable_store
        self.head_path = Path(head_path)
        self._lock = threading.RLock()

    def read_head(self) -> dict[str, Any] | None:
        if not self.head_path.exists():
            return None
        return json.loads(self.head_path.read_text(encoding="utf-8"))

    def create(self, required_metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock, tempfile.TemporaryDirectory(prefix="afa-checkpoint-") as temporary_dir:
            temporary = Path(temporary_dir)
            previous = self.read_head()
            checkpoint_id = new_id("CP")
            created_at = utc_now()
            self.events.flush()
            self.db.wal_checkpoint()
            snapshot = self.db.backup_to(temporary / "afa.sqlite")
            metadata = {
                "checkpoint_id": checkpoint_id,
                "created_at": created_at,
                "event_seq": self.events.last_seq(),
                "previous_checkpoint": previous["checkpoint_id"] if previous else None,
                "schema_version": SCHEMA_VERSION,
                "required_metadata": required_metadata or {},
            }
            manifest = {
                **metadata,
                "files": {"afa.sqlite": {"sha256": sha256_file(snapshot), "size_bytes": snapshot.stat().st_size}},
            }
            manifest_path = temporary / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
            archive = temporary / f"{checkpoint_id}.tar.gz"
            with tarfile.open(archive, "w:gz") as package:
                package.add(snapshot, arcname="afa.sqlite")
                package.add(manifest_path, arcname="manifest.json")
            digest = sha256_file(archive)
            storage_key = f"checkpoints/{archive.name}"
            self.durable_store.put(storage_key, archive)
            if not self.durable_store.verify(storage_key, digest):
                raise RuntimeError("checkpoint storage verification failed; HEAD unchanged")
            head = {
                "checkpoint_id": checkpoint_id,
                "sha256": digest,
                "created_at": created_at,
                "event_seq": metadata["event_seq"],
                "previous_checkpoint": metadata["previous_checkpoint"],
                "schema_version": SCHEMA_VERSION,
                "storage_key": storage_key,
            }
            self._write_head_atomic(head)
            with self.db.transaction() as connection:
                connection.execute(
                    "INSERT INTO checkpoints(checkpoint_id,sha256,created_at,event_seq,previous_checkpoint,schema_version,storage_key,manifest_json) VALUES(?,?,?,?,?,?,?,?)",
                    (checkpoint_id, digest, created_at, metadata["event_seq"], metadata["previous_checkpoint"], SCHEMA_VERSION, storage_key, json.dumps(manifest, sort_keys=True)),
                )
            return head

    def restore(self, head: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock, tempfile.TemporaryDirectory(prefix="afa-restore-") as temporary_dir:
            selected = head or self.read_head()
            if selected is None:
                raise RuntimeError("no checkpoint HEAD available")
            payload = self.durable_store.get(selected["storage_key"])
            if not isinstance(payload, bytes):
                payload = Path(payload).read_bytes()
            archive = Path(temporary_dir) / "checkpoint.tar.gz"
            archive.write_bytes(payload)
            if sha256_file(archive) != selected["sha256"]:
                raise RuntimeError("checkpoint archive hash mismatch")
            with tarfile.open(archive, "r:gz") as package:
                names = set(package.getnames())
                if names != {"afa.sqlite", "manifest.json"}:
                    raise RuntimeError("unexpected checkpoint package contents")
                db_member = package.extractfile("afa.sqlite")
                manifest_member = package.extractfile("manifest.json")
                if db_member is None or manifest_member is None:
                    raise RuntimeError("checkpoint package is incomplete")
                snapshot = Path(temporary_dir) / "afa.sqlite"
                snapshot.write_bytes(db_member.read())
                manifest = json.loads(manifest_member.read().decode("utf-8"))
            if sha256_file(snapshot) != manifest["files"]["afa.sqlite"]["sha256"]:
                raise RuntimeError("checkpoint database hash mismatch")
            self.db.restore_from(snapshot)
            if self.events.last_seq() != selected["event_seq"]:
                raise RuntimeError("restored event sequence does not match HEAD")
            return {"checkpoint_id": selected["checkpoint_id"], "event_seq": selected["event_seq"]}

    def _write_head_atomic(self, head: dict[str, Any]) -> None:
        self.head_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.head_path.with_suffix(self.head_path.suffix + ".tmp")
        temporary.write_text(json.dumps(head, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(temporary, self.head_path)

