"""Metadata-only artifact registry."""

from datetime import datetime, timezone
import json
from typing import Any

from afa.core.ids import new_id
from .db import SQLiteStore


class ArtifactRegistry:
    def __init__(self, db: SQLiteStore):
        self.db = db

    def register(self, *, artifact_type: str, logical_role: str, uri: str, sha256: str,
                 size_bytes: int, producer_type: str, validation_status: str,
                 producer_id: str | None = None, task_id: str | None = None,
                 attempt_id: str | None = None, metadata: dict[str, Any] | None = None,
                 artifact_id: str | None = None) -> dict[str, Any]:
        if size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        actual_id = artifact_id or new_id("ART")
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO artifacts(artifact_id,artifact_type,logical_role,uri,sha256,size_bytes,created_at,producer_type,producer_id,task_id,attempt_id,validation_status,metadata_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (actual_id, artifact_type, logical_role, uri, sha256, size_bytes, created_at, producer_type, producer_id, task_id, attempt_id, validation_status, json.dumps(metadata or {}, sort_keys=True)),
            )
        return self.get(actual_id)

    def get(self, artifact_id: str) -> dict[str, Any]:
        row = self.db.connection.execute("SELECT * FROM artifacts WHERE artifact_id=?", (artifact_id,)).fetchone()
        if row is None:
            raise KeyError(artifact_id)
        result = dict(row)
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result
