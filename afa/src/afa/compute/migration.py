"""Provider-neutral migration manifest; model bytes are never embedded."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class MigrationManifest:
    migration_id: str
    source_node: str
    destination_node: str
    checkpoint_id: str
    event_seq: int
    git_commit: str
    required_artifacts: list[str]
    required_models: list[str]
    task_states: dict[str, str]
    source_shutdown_status: str
    destination_restore_status: str
    created_at: str

    def __post_init__(self) -> None:
        for name in ("migration_id", "source_node", "destination_node", "checkpoint_id", "git_commit", "created_at"):
            if not getattr(self, name):
                raise ValueError(f"{name} is required")
        if self.event_seq < 0:
            raise ValueError("event_seq must be non-negative")
        if any(not isinstance(reference, str) for reference in self.required_models):
            raise ValueError("required_models must contain references only")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
