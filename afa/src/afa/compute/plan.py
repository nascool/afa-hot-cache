"""Plan-only Azure resource description. It never executes Azure commands."""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class AzureResourcePlan:
    status: str
    subscription_id: str
    region: str
    resource_group: str
    vm_name: str
    sku: str
    image: str
    network: dict[str, Any]
    expected_role: str
    estimated_cost: str
    requires_user_approval: bool
    allocation_eligibility: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_azure_resource_plan(*, subscription_id: str, region: str, sku: str,
                              allocation_eligibility: str, ssh_source: str = "USER_IP_REQUIRED") -> AzureResourcePlan:
    if not subscription_id or not region or not sku:
        raise ValueError("subscription_id, region, and sku are required")
    return AzureResourcePlan(
        status="PLAN_ONLY",
        subscription_id=subscription_id,
        region=region,
        resource_group="rg-afa-m3-lab",
        vm_name="afa-m3-chief-01",
        sku=sku,
        image="Ubuntu 22.04 LTS",
        network={"m3_api_public": False, "ssh_source": ssh_source},
        expected_role="M3_CHIEF_CPU",
        estimated_cost="UNKNOWN",
        requires_user_approval=True,
        allocation_eligibility=allocation_eligibility,
    )

