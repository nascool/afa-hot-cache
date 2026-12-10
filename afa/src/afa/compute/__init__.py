"""Provider-neutral compute requirements, planning, and migration."""

from .compatibility import CompatibilityResult, CompatibilityState, evaluate_compatibility
from .migration import MigrationManifest
from .plan import AzureResourcePlan, build_azure_resource_plan
from .requirements import ComputeCapabilities, ComputeRequirement, M3_CPU_Q4, WAN_H100

__all__ = [
    "AzureResourcePlan", "CompatibilityResult", "CompatibilityState", "ComputeCapabilities",
    "ComputeRequirement", "M3_CPU_Q4", "MigrationManifest", "WAN_H100",
    "build_azure_resource_plan", "evaluate_compatibility",
]

