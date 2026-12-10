"""Budget policy with explicit provenance for monetary values."""

from dataclasses import dataclass
from enum import StrEnum


class ValueProvenance(StrEnum):
    USER_SUPPLIED = "USER_SUPPLIED"
    EXTERNALLY_OBSERVED = "EXTERNALLY_OBSERVED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class BudgetPolicy:
    paid_compute_requires_approval: bool = True
    unattended_vm_create: bool = False
    max_initial_experiment_hours: int = 1
    idle_guard_minutes: int = 20

