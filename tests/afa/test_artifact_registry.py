from afa.memory.artifacts import ArtifactRegistry
from afa.memory.db import SQLiteStore


def test_artifact_registry_stores_metadata_not_blob(tmp_path):
    with SQLiteStore(tmp_path / "state.sqlite") as db:
        db.initialize()
        registry = ArtifactRegistry(db)
        artifact = registry.register(
            artifact_type="LOG", logical_role="test evidence", uri="local://logs/test.txt",
            sha256="a" * 64, size_bytes=42, producer_type="TOOL_RUN", producer_id="TRUN_1",
            task_id="TASK_A", validation_status="VERIFIED", metadata={"exit_code": 0}, artifact_id="ART_LOG",
        )
        assert artifact["artifact_id"] == "ART_LOG"
        assert artifact["metadata"] == {"exit_code": 0}
        columns = {row[1] for row in db.connection.execute("PRAGMA table_info(artifacts)")}
        assert "blob" not in columns and "content" not in columns

