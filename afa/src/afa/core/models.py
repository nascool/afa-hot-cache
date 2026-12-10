"""Serializable deterministic contracts used by the P0 control plane."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


@dataclass(slots=True)
class AcceleratorProfile:
    kind: str
    vendor: str | None
    name: str | None
    status: str
    memory_total_bytes: int | None = None
    evidence: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DiskProfile:
    mount: str
    total_bytes: int
    free_bytes: int
    filesystem: str | None = None
    device: str | None = None


@dataclass(slots=True)
class ComputeProfile:
    provider: str
    hostname: str
    os_name: str
    os_version: str
    architecture: str
    cpu_physical: int | None
    cpu_logical: int | None
    ram_total_bytes: int | None
    accelerators: list[AcceleratorProfile]
    disks: list[DiskProfile]
    internet_status: str | None
    observed_at: str
    evidence: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KnowledgeType(StrEnum):
    OBSERVED = "OBSERVED"
    INFERRED = "INFERRED"
    HYPOTHESIS = "HYPOTHESIS"
    UNKNOWN = "UNKNOWN"
    DIRECTIVE = "DIRECTIVE"
    DECISION = "DECISION"


@dataclass(slots=True)
class KnowledgeRecord:
    classification: KnowledgeType
    statement: str
    evidence: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.statement.strip():
            raise ValueError("statement must not be empty")
        if self.classification is KnowledgeType.OBSERVED and not self.evidence:
            raise ValueError("OBSERVED knowledge requires at least one evidence reference")

