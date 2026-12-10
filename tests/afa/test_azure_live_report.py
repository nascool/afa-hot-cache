import pytest

from afa.providers.azure import AzureCommandPolicy, PolicyViolation
from afa.providers.azure_live import ELIGIBILITY_STATES, allocation_eligibility, normalize_sku_status


def test_sku_states_normalize_without_availability_hallucination():
    assert normalize_sku_status("SKU_PRESENT", []) == "PRESENT_NO_RESTRICTION"
    assert normalize_sku_status("SKU_PRESENT", [{"reason": "restricted"}]) == "PRESENT_RESTRICTED"
    assert normalize_sku_status("SKU_NOT_RETURNED", []) == "NOT_RETURNED"


def test_allocation_outputs_are_exact_contract_states():
    quota = {"required_vcpus": 48, "regional_quota": "UNKNOWN", "family_quota": "UNKNOWN"}
    states = {
        allocation_eligibility("UNKNOWN", quota),
        allocation_eligibility("PRESENT_RESTRICTED", quota),
        allocation_eligibility("NOT_RETURNED", quota),
    }
    assert states <= ELIGIBILITY_STATES
    assert states == {"UNKNOWN", "RESTRICTED", "SKU_NOT_AVAILABLE"}


def test_compute_provider_show_is_read_only_but_registration_is_forbidden():
    policy = AzureCommandPolicy()
    policy.validate(["az", "provider", "show", "--namespace", "Microsoft.Compute"])
    with pytest.raises(PolicyViolation):
        policy.validate(["az", "provider", "register", "--namespace", "Microsoft.CloudShell"])
