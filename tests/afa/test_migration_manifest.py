from afa.compute.migration import MigrationManifest


def test_migration_manifest_references_models_without_embedding_bytes():
    manifest = MigrationManifest(
        migration_id="MIG_1", source_node="NODE_A", destination_node="NODE_B",
        checkpoint_id="CP_1", event_seq=42, git_commit="abc123",
        required_artifacts=["ART_STATE"], required_models=["MODEL_M3_Q4", "MANIFEST_M3_Q4"],
        task_states={"TASK_X": "RUNNING"}, source_shutdown_status="PENDING",
        destination_restore_status="PENDING", created_at="2026-08-29T00:00:00Z",
    )
    payload = manifest.to_dict()
    assert payload["checkpoint_id"] == "CP_1"
    assert payload["required_models"] == ["MODEL_M3_Q4", "MANIFEST_M3_Q4"]
    assert not any(isinstance(value, bytes) for value in payload.values())

