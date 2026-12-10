"""Decision-only budget guard; it cannot create resources."""

from dataclasses import dataclass

from .policy import BudgetPolicy, ValueProvenance


@dataclass(frozen=True, slots=True)
class BudgetDecision:
    allowed: bool
    status: str
    reason: str


class BudgetGuard:
    def __init__(self, policy: BudgetPolicy):
        self.policy = policy

    def evaluate_vm_create(self, *, user_approved: bool, estimated_cost: float | None,
                           cost_provenance: ValueProvenance = ValueProvenance.UNKNOWN,
                           approved_despite_unknown_cost: bool = False,
                           unattended: bool = False) -> BudgetDecision:
        if unattended and not self.policy.unattended_vm_create:
            return BudgetDecision(False, "DENIED", "unattended VM creation is disabled")
        if self.policy.paid_compute_requires_approval and not user_approved:
            return BudgetDecision(False, "APPROVAL_REQUIRED", "paid compute requires user approval")
        if estimated_cost is None or cost_provenance is ValueProvenance.UNKNOWN:
            if not approved_despite_unknown_cost:
                return BudgetDecision(False, "COST_UNKNOWN", "authoritative cost is unknown")
        elif estimated_cost < 0:
            return BudgetDecision(False, "DENIED", "estimated cost cannot be negative")
        return BudgetDecision(True, "ALLOWED", "explicit approval and cost policy satisfied")
