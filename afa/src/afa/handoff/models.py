"""Validated P0 handoff state contract."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class HandoffState:
    handoff_id: str
    project: str
    phase: str
    verified_git_commit: str | None
    completed: list[str]
    verified: list[str]
    current_task: str | None
    remaining: list[str]
    known_failures: list[str]
    unknowns: list[str]
    locked_decisions: list[str]
    files_changed: list[str]
    tests: dict[str, Any]
    next_exact_action: str
    do_not_change: list[str]
    created_at: str
    updated_at: str

    def __post_init__(self) -> None:
        required = {
            "handoff_id": self.handoff_id,
            "project": self.project,
            "phase": self.phase,
            "next_exact_action": self.next_exact_action,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        missing = [name for name, value in required.items() if not value or not value.strip()]
        if missing:
            raise ValueError(f"missing handoff fields: {', '.join(missing)}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HandoffState":
        return cls(**data)

