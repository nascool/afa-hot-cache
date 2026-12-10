"""Deterministic compatibility evaluation without provider-name branching."""

from dataclasses import dataclass
from enum import StrEnum

from .requirements import ComputeCapabilities, ComputeRequirement, ResourceThresholds


class CompatibilityState(StrEnum):
    COMPATIBLE = "COMPATIBLE"
    COMPATIBLE_WITH_WARNINGS = "COMPATIBLE_WITH_WARNINGS"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class CompatibilityResult:
    state: CompatibilityState
    requirement_id: str
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]


def _observed(capabilities: ComputeCapabilities, field: str) -> float | int | None:
    if field == "single_gpu_vram_gib":
        return capabilities.largest_single_gpu_vram_gib
    return getattr(capabilities, field)


def _compare(thresholds: ResourceThresholds, capabilities: ComputeCapabilities) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    unknowns: list[str] = []
    for field in ("ram_gib", "cpu_logical", "local_scratch_gib", "single_gpu_vram_gib"):
        required = getattr(thresholds, field)
        if required is None:
            continue
        value = _observed(capabilities, field)
        if value is None:
            unknowns.append(f"{field}=UNKNOWN (requires >= {required})")
        elif value < required:
            failures.append(f"{field}={value} below minimum {required}")
    return failures, unknowns


def evaluate_compatibility(requirement: ComputeRequirement, capabilities: ComputeCapabilities) -> CompatibilityResult:
    if not capabilities.evidence:
        return CompatibilityResult(CompatibilityState.UNKNOWN, requirement.requirement_id, ("no measured evidence",), ())
    if requirement.requires_gpu and capabilities.gpu_count < 1:
        return CompatibilityResult(CompatibilityState.INCOMPATIBLE, requirement.requirement_id, ("GPU required but not detected",), ())
    failures, unknowns = _compare(requirement.minimum, capabilities)
    if failures:
        return CompatibilityResult(CompatibilityState.INCOMPATIBLE, requirement.requirement_id, tuple(failures), tuple(unknowns))
    if unknowns:
        return CompatibilityResult(CompatibilityState.COMPATIBLE_WITH_WARNINGS, requirement.requirement_id, ("known minimums satisfied",), tuple(unknowns))
    preferred_failures, preferred_unknowns = _compare(requirement.preferred, capabilities)
    if preferred_failures or preferred_unknowns:
        return CompatibilityResult(
            CompatibilityState.COMPATIBLE_WITH_WARNINGS,
            requirement.requirement_id,
            ("all minimum requirements satisfied",),
            tuple(preferred_failures + preferred_unknowns),
        )
    return CompatibilityResult(CompatibilityState.COMPATIBLE, requirement.requirement_id, ("all preferred requirements satisfied",), ())

