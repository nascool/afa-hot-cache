"""Evidence-driven task requirements and observed capabilities."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ResourceThresholds:
    ram_gib: float | None = None
    cpu_logical: int | None = None
    local_scratch_gib: float | None = None
    single_gpu_vram_gib: float | None = None


@dataclass(frozen=True, slots=True)
class ComputeRequirement:
    requirement_id: str
    minimum: ResourceThresholds
    preferred: ResourceThresholds
    requires_gpu: bool = False


@dataclass(frozen=True, slots=True)
class ComputeCapabilities:
    provider: str
    ram_gib: float | None
    cpu_logical: int | None
    local_scratch_gib: float | None
    gpu_count: int = 0
    per_gpu_vram_gib: tuple[float, ...] = field(default_factory=tuple)
    pooled_single_model_vram: bool = False
    evidence: tuple[str, ...] = field(default_factory=tuple)

    @property
    def aggregate_vram_gib(self) -> float:
        return sum(self.per_gpu_vram_gib)

    @property
    def largest_single_gpu_vram_gib(self) -> float | None:
        return max(self.per_gpu_vram_gib) if self.per_gpu_vram_gib else None


M3_CPU_Q4 = ComputeRequirement(
    requirement_id="M3_CPU_Q4",
    minimum=ResourceThresholds(ram_gib=300, cpu_logical=16, local_scratch_gib=300),
    preferred=ResourceThresholds(ram_gib=350, cpu_logical=32, local_scratch_gib=350),
    requires_gpu=False,
)

WAN_H100 = ComputeRequirement(
    requirement_id="WAN_H100",
    minimum=ResourceThresholds(ram_gib=32, cpu_logical=8, local_scratch_gib=100, single_gpu_vram_gib=80),
    preferred=ResourceThresholds(ram_gib=64, cpu_logical=16, local_scratch_gib=200, single_gpu_vram_gib=80),
    requires_gpu=True,
)

