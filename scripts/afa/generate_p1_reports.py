"""Generate secret-safe P1 live-state and static-profile reports."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "afa" / "src"))

from afa.compute.requirements import M3_CPU_Q4, WAN_H100  # noqa: E402
from afa.providers.azure import (  # noqa: E402
    AzureCliProbe, parse_sku, parse_usage, quota_summary, score_region, select_subscription,
)
from afa.providers.profiles import AZURE_CANDIDATE_REGIONS, AZURE_TARGET_SKUS, kaggle_profiles  # noqa: E402
from afa.storage.rclone import detect_rclone  # noqa: E402
from afa.storage.secrets import redact_secrets  # noqa: E402

REPORTS = ROOT / "reports" / "afa"


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_json(name: str, payload: object) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / name).write_text(json.dumps(redact_secrets(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def azure_live_report() -> dict[str, object]:
    probe = AzureCliProbe()
    cli = probe.cli_status()
    auth = probe.account_status()
    report: dict[str, object] = {
        "status": "NOT_EXECUTED",
        "reason": "AZURE_CLI_NOT_INSTALLED" if cli["status"] == "NOT_INSTALLED" else "AZURE_AUTH_OR_DISCOVERY_UNAVAILABLE",
        "timestamp": now(),
        "azure_cli": cli,
        "azure_auth": auth,
        "subscription": {"status": "NOT_SELECTED", "value": None},
        "configured_candidate_regions": AZURE_CANDIDATE_REGIONS,
        "target_skus": AZURE_TARGET_SKUS,
        "candidates": [],
        "provenance": {"commands": [], "raw_source_artifact": None},
    }
    if cli["status"] != "AVAILABLE" or auth["status"] != "AUTHENTICATED":
        return report
    subscriptions = probe.subscriptions()
    selection = select_subscription(subscriptions)
    report["subscription"] = selection
    available_regions = {item["name"] for item in probe.regions()}
    report["available_candidate_regions"] = [region for region in AZURE_CANDIDATE_REGIONS if region in available_regions]
    report["status"] = "EXECUTED_READ_ONLY"
    report["reason"] = None
    if selection["subscription"] is None:
        return report
    candidates = []
    for preference, region in enumerate(AZURE_CANDIDATE_REGIONS):
        if region not in available_regions:
            continue
        usage_command = ["az", "vm", "list-usage", "--location", region, "--output", "json"]
        usage_result = probe.runner.run(usage_command)
        report["provenance"]["commands"].append({"command": usage_command, "timestamp": usage_result.timestamp})
        if usage_result.returncode != 0:
            continue
        usage = parse_usage(usage_result.json())
        for sku_meta in AZURE_TARGET_SKUS.values():
            sku = sku_meta["sku"]
            sku_command = ["az", "vm", "list-skus", "--location", region, "--size", sku, "--all", "--output", "json"]
            sku_result = probe.runner.run(sku_command)
            report["provenance"]["commands"].append({"command": sku_command, "timestamp": sku_result.timestamp})
            if sku_result.returncode != 0:
                continue
            sku_record = parse_sku(sku_result.json(), sku)
            quota = quota_summary(usage, sku_record, sku_meta["expected_requirements"]["vcpus"])
            candidates.append({
                "region": region, "sku": sku, **sku_record, **quota,
                "score": score_region(sku_record, quota, preference),
                "expected_requirements": sku_meta["expected_requirements"],
                "cost": "UNKNOWN",
            })
        if sum(item["allocation_eligibility"] == "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT" for item in candidates) >= 3:
            break
    report["candidates"] = sorted(candidates, key=lambda item: (-item["score"], item["region"], item["sku"]))
    return report


def candidates_markdown(report: dict[str, object]) -> str:
    lines = ["# P1 Azure Candidates", "", f"Live probe status: `{report['status']}`", ""]
    candidates = report.get("candidates") or []
    if not candidates:
        lines.extend([
            "No evidence-backed Azure candidate is available from this P1 run.", "",
            f"Reason: `{report.get('reason')}`", "",
            "Quota, restrictions, cost, and allocation eligibility remain `UNKNOWN`.", "",
            "Recommended next action: install/authenticate Azure CLI explicitly, then rerun the read-only probe.",
        ])
    for index, candidate in enumerate(candidates, 1):
        req = candidate["expected_requirements"]
        lines.extend([
            f"## Candidate {index}", "", f"Region: `{candidate['region']}`", "",
            f"SKU: `{candidate['sku']}`", "", f"vCPU: `{req['vcpus']}`", "",
            f"RAM: `{req['ram_gib']} GiB`", "", f"Temp: `{req['temp_disk_gib']} GiB`", "",
            f"Quota: `{candidate['allocation_eligibility']}`", "",
            f"Restriction: `{candidate['sku_status']}`", "", "Cost: `UNKNOWN`", "",
            "Recommended next action: `REQUEST USER APPROVAL FOR P2`", "",
        ])
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    azure = azure_live_report()
    write_json("P1_AZURE_PROBE.json", azure)
    (REPORTS / "P1_AZURE_CANDIDATES.md").write_text(candidates_markdown(azure), encoding="utf-8")
    write_json("P1_COMPUTE_PROFILES.json", {
        "timestamp": now(),
        "requirements": {"M3_CPU_Q4": asdict(M3_CPU_Q4), "WAN_H100": asdict(WAN_H100)},
        "azure_target_skus": AZURE_TARGET_SKUS,
        "kaggle_profiles": kaggle_profiles(),
        "policy": "profile metadata must be re-probed at runtime",
    })
    selected = next((item for item in azure.get("candidates", []) if item["allocation_eligibility"] == "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT"), None)
    subscription = azure.get("subscription", {}).get("subscription") if isinstance(azure.get("subscription"), dict) else None
    write_json("AZURE_RESOURCE_PLAN.json", {
        "status": "PLAN_ONLY",
        "subscription_id": subscription.get("subscription_id") if subscription else "SUBSCRIPTION_SELECTION_REQUIRED",
        "region": selected["region"] if selected else "REGION_REQUIRED",
        "resource_group": "rg-afa-m3-lab",
        "vm_name": "afa-m3-chief-01",
        "sku": selected["sku"] if selected else "Standard_E48d_v5",
        "image": "Ubuntu 22.04 LTS",
        "network": {"m3_api_public": False, "ssh_source": "USER_IP_REQUIRED"},
        "expected_role": "M3_CHIEF_CPU",
        "estimated_cost": "UNKNOWN",
        "allocation_eligibility": selected["allocation_eligibility"] if selected else "NEEDS_MORE_EVIDENCE",
        "requires_user_approval": True,
        "executed": False,
    })
    write_json("P1_DRIVE_STATUS.json", {
        "timestamp": now(),
        "adapter": "RcloneDurableStore",
        "rclone": detect_rclone(),
        "real_drive_test": "NOT_EXECUTED",
        "reason": "REAL_DRIVE_WRITE_NOT_AUTHORIZED_AND_RCLONE_NOT_CONFIGURED",
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

