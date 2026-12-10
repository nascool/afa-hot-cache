from afa.budget.guard import BudgetGuard
from afa.budget.policy import BudgetPolicy, ValueProvenance
from afa.compute.plan import build_azure_resource_plan


def test_budget_guard_requires_approval_and_authoritative_cost():
    guard = BudgetGuard(BudgetPolicy())
    assert guard.evaluate_vm_create(user_approved=False, estimated_cost=1.0).status == "APPROVAL_REQUIRED"
    assert guard.evaluate_vm_create(user_approved=True, estimated_cost=None).status == "COST_UNKNOWN"
    assert guard.evaluate_vm_create(user_approved=True, estimated_cost=None, approved_despite_unknown_cost=True).allowed is True
    assert guard.evaluate_vm_create(user_approved=True, estimated_cost=1.0, cost_provenance=ValueProvenance.EXTERNALLY_OBSERVED).allowed is True


def test_resource_plan_is_non_public_plan_only_and_cost_unknown():
    plan = build_azure_resource_plan(subscription_id="sub", region="eastus", sku="Standard_E48d_v5", allocation_eligibility="ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT")
    assert plan.status == "PLAN_ONLY"
    assert plan.network["m3_api_public"] is False
    assert plan.estimated_cost == "UNKNOWN"
    assert plan.requires_user_approval is True

