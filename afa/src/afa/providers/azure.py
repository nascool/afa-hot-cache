"""Secret-safe Azure CLI read-only discovery and plan-only lifecycle helpers."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import shutil
import subprocess
from typing import Any, Callable, Sequence

from afa.compute.plan import build_azure_resource_plan
from afa.providers.base import ComputeProvider
from afa.storage.secrets import redact_secrets


class PolicyViolation(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CommandResult:
    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    timestamp: str

    def json(self) -> Any:
        return json.loads(self.stdout)


class AzureCommandPolicy:
    READ_ONLY_PREFIXES = (
        ("az", "version"),
        ("az", "account", "show"),
        ("az", "account", "list"),
        ("az", "account", "list-locations"),
        ("az", "provider", "show"),
        ("az", "vm", "list-usage"),
        ("az", "vm", "list-skus"),
        ("az", "vm", "get-instance-view"),
    )

    def validate(self, command: Sequence[str]) -> None:
        normalized = tuple(str(part).lower() for part in command)
        if not any(normalized[: len(prefix)] == prefix for prefix in self.READ_ONLY_PREFIXES):
            raise PolicyViolation(f"Azure command is not permitted by the read-only policy: {' '.join(command[:3])}")


class AzureCliRunner:
    def __init__(self, policy: AzureCommandPolicy | None = None):
        self.policy = policy or AzureCommandPolicy()

    def run(self, command: Sequence[str]) -> CommandResult:
        self.policy.validate(command)
        completed = subprocess.run(list(command), capture_output=True, text=True, timeout=60, check=False)
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return CommandResult(tuple(command), completed.returncode, completed.stdout, completed.stderr, timestamp)


def parse_subscriptions(payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "subscription_id": item.get("id"),
            "subscription_name": item.get("name"),
            "state": item.get("state"),
            "tenant_id": item.get("tenantId"),
            "is_default": bool(item.get("isDefault", False)),
        }
        for item in payload
    ]


def select_subscription(subscriptions: list[dict[str, Any]]) -> dict[str, Any]:
    defaults = [item for item in subscriptions if item.get("is_default")]
    if len(defaults) == 1:
        return {"status": "SELECTED_CURRENT_DEFAULT", "subscription": defaults[0]}
    if len(subscriptions) == 1:
        return {"status": "SELECTED_ONLY_SUBSCRIPTION", "subscription": subscriptions[0]}
    return {"status": "SUBSCRIPTION_SELECTION_REQUIRED", "subscription": None}


def parse_regions(payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for item in payload:
        name = item.get("name")
        if name:
            result.append({"name": name, "display_name": item.get("displayName"), "regional_display_name": item.get("regionalDisplayName")})
    return sorted(result, key=lambda item: item["name"])


def parse_usage(payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for item in payload:
        name = item.get("name") or {}
        result.append(
            {
                "name": name.get("value"),
                "localized_name": name.get("localizedValue"),
                "current": item.get("currentValue"),
                "limit": item.get("limit"),
                "unit": item.get("unit"),
            }
        )
    return result


def parse_sku(payload: list[dict[str, Any]], target_sku: str) -> dict[str, Any]:
    matches = [item for item in payload if item.get("name") == target_sku]
    if not matches:
        return {"sku": target_sku, "sku_status": "SKU_NOT_RETURNED", "restrictions": [], "family": None, "capabilities": {}}
    item = matches[0]
    restrictions = [
        {
            "type": restriction.get("type"),
            "reason_code": restriction.get("reasonCode"),
            "locations": restriction.get("restrictionInfo", {}).get("locations", []),
            "zones": restriction.get("restrictionInfo", {}).get("zones", []),
        }
        for restriction in item.get("restrictions", [])
    ]
    return {
        "sku": target_sku,
        "sku_status": "SKU_RESTRICTED" if restrictions else "SKU_PRESENT",
        "restrictions": restrictions,
        "family": item.get("family"),
        "capabilities": {cap.get("name"): cap.get("value") for cap in item.get("capabilities", []) if cap.get("name")},
    }


def quota_summary(usage: list[dict[str, Any]], sku_record: dict[str, Any], required_vcpus: int) -> dict[str, Any]:
    regional = next((item for item in usage if str(item.get("name", "")).lower() == "cores" or "total regional" in str(item.get("localized_name", "")).lower()), None)
    family_name = sku_record.get("family")
    family = None
    if family_name:
        normalized_family = str(family_name).replace("_", "").replace(" ", "").lower()
        family = next(
            (item for item in usage if normalized_family in str(item.get("name", "")).replace("_", "").replace(" ", "").lower()),
            None,
        )
    def normalized(item: dict[str, Any] | None) -> dict[str, Any] | str:
        if item is None or item.get("current") is None or item.get("limit") is None:
            return "UNKNOWN"
        return {"current": item["current"], "limit": item["limit"], "headroom": item["limit"] - item["current"]}
    regional_result = normalized(regional)
    family_result = normalized(family)
    if sku_record["sku_status"] != "SKU_PRESENT":
        eligibility = "RESTRICTED_OR_NOT_RETURNED"
    elif regional_result == "UNKNOWN" or family_result == "UNKNOWN":
        eligibility = "NEEDS_MORE_EVIDENCE"
    elif regional_result["headroom"] < required_vcpus or family_result["headroom"] < required_vcpus:
        eligibility = "INSUFFICIENT_QUOTA"
    else:
        eligibility = "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT"
    return {"regional_vcpu": regional_result, "family_vcpu": family_result, "allocation_eligibility": eligibility}


def score_region(sku_record: dict[str, Any], quota: dict[str, Any], preference_index: int) -> int:
    score = max(0, 10 - preference_index)
    if sku_record.get("sku_status") == "SKU_PRESENT":
        score += 50
    if not sku_record.get("restrictions"):
        score += 20
    if quota.get("allocation_eligibility") == "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT":
        score += 30
    return score


def build_deallocate_command(resource_group: str, vm_name: str) -> list[str]:
    return ["az", "vm", "deallocate", "--resource-group", resource_group, "--name", vm_name]


def build_instance_view_command(resource_group: str, vm_name: str) -> list[str]:
    return ["az", "vm", "get-instance-view", "--resource-group", resource_group, "--name", vm_name, "--output", "json"]


def verify_deallocated(instance_view: dict[str, Any]) -> bool:
    statuses = instance_view.get("instanceView", instance_view).get("statuses", [])
    return any(status.get("code") == "PowerState/deallocated" for status in statuses)


class AzureCliProbe:
    def __init__(self, runner: AzureCliRunner | Any | None = None, executable_finder: Callable[[str], str | None] = shutil.which):
        self.runner = runner or AzureCliRunner()
        self.executable_finder = executable_finder

    def cli_status(self) -> dict[str, Any]:
        executable = self.executable_finder("az")
        if not executable:
            return {"status": "NOT_INSTALLED", "executable": None}
        result = self.runner.run(["az", "version"])
        return {"status": "AVAILABLE" if result.returncode == 0 else "ERROR", "executable": executable, "diagnostic": redact_secrets(result.stderr)}

    def account_status(self) -> dict[str, Any]:
        if not self.executable_finder("az"):
            return {"status": "CLI_MISSING", "next_action": "INSTALL_AZURE_CLI_EXPLICITLY"}
        result = self.runner.run(["az", "account", "show", "--output", "json"])
        if result.returncode != 0:
            diagnostic = redact_secrets(result.stderr)
            state = "NOT_AUTHENTICATED" if "login" in diagnostic.lower() else "ERROR"
            return {"status": state, "next_action": "AWAIT_USER_AZ_LOGIN" if state == "NOT_AUTHENTICATED" else "INSPECT_ERROR", "diagnostic": diagnostic}
        account = result.json()
        return {"status": "AUTHENTICATED", "account": parse_subscriptions([account])[0]}

    def subscriptions(self) -> list[dict[str, Any]]:
        result = self.runner.run(["az", "account", "list", "--output", "json"])
        if result.returncode != 0:
            raise RuntimeError(redact_secrets(result.stderr))
        return parse_subscriptions(result.json())

    def regions(self) -> list[dict[str, Any]]:
        result = self.runner.run(["az", "account", "list-locations", "--output", "json"])
        if result.returncode != 0:
            raise RuntimeError(redact_secrets(result.stderr))
        return parse_regions(result.json())


class AzureProvider(ComputeProvider):
    def __init__(self, probe: AzureCliProbe | None = None, mcp_adapter: Any | None = None):
        self.azure_probe = probe or AzureCliProbe()
        self.mcp_adapter = mcp_adapter

    def probe(self) -> dict[str, Any]:
        fallback = {"transport": "CLI", "status": self.azure_probe.cli_status()}
        if self.mcp_adapter is None:
            return {"primary_transport": "MCP", "mcp_health": "SERVER_UNAVAILABLE", "fallback": fallback}
        return {"primary_transport": "MCP", "mcp_health": str(self.mcp_adapter.health()), "fallback": fallback}

    def plan(self, **kwargs: Any) -> dict[str, Any]:
        return build_azure_resource_plan(**kwargs).to_dict()

    def prepare(self, **kwargs: Any) -> None:
        raise PolicyViolation("Azure resource creation is forbidden in P1")

    def status(self) -> dict[str, Any]:
        return self.probe()

    def evacuate(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "status": "PLAN_ONLY",
            "deallocate_command": build_deallocate_command(kwargs["resource_group"], kwargs["vm_name"]),
            "verification_command": build_instance_view_command(kwargs["resource_group"], kwargs["vm_name"]),
            "expected_power_state": "PowerState/deallocated",
        }
