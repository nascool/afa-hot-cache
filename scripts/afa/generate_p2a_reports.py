"""Generate P2A blocker, subscription, pricing, and candidate reports."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "afa" / "src"))

from afa.providers.azure_live import (  # noqa: E402
    TARGET_REGIONS,
    TARGET_SKUS,
    calculate_runway,
    rank_candidates,
    select_linux_payg_price,
)
from afa.storage.secrets import redact_secrets  # noqa: E402

REPORTS = ROOT / "reports" / "afa"
API_ENDPOINT = "https://prices.azure.com/api/retail/prices"
CLOUD_SHELL_SUBSCRIPTION = "00000000-0000-0000-0000-000000000000"
BLOCKER = "CLOUDSHELL_PROVIDER_REGISTRATION_REQUIRED"


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_json(name: str, payload: object) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / name).write_text(
        json.dumps(redact_secrets(payload), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def retail_query(sku: str, region: str) -> tuple[dict[str, object], str]:
    query = (
        f"serviceName eq 'Virtual Machines' and armSkuName eq '{sku}' "
        f"and armRegionName eq '{region}' and priceType eq 'Consumption'"
    )
    url = API_ENDPOINT + "?" + urlencode({"currencyCode": "USD", "$filter": query})
    observed_at = now()
    request = Request(url, headers={"User-Agent": "afa-p2a-read-only/1.0"})
    try:
        with urlopen(request, timeout=30) as response:  # noqa: S310 - fixed authoritative endpoint
            payload = json.loads(response.read().decode("utf-8"))
        result = select_linux_payg_price(payload, sku, region, observed_at)
        result["query"] = query
        return result, url
    except Exception as exc:  # Network failure must remain explicit, not guessed.
        return {
            "status": "UNKNOWN",
            "sku": sku,
            "region": region,
            "retail_usd_per_hour": "UNKNOWN",
            "observed_at": observed_at,
            "source": "Azure Retail Prices API",
            "query": query,
            "reason": f"API_REQUEST_FAILED:{type(exc).__name__}",
        }, url


def subscription_report(timestamp: str) -> dict[str, object]:
    return {
        "task_id": "AFA-P2A-001",
        "timestamp": timestamp,
        "status": "BLOCKED",
        "reason": BLOCKER,
        "azure_cloud_shell": {
            "status": "BLOCKED",
            "shell": "Bash",
            "storage": "EPHEMERAL_NO_STORAGE",
            "provider_namespace": "Microsoft.CloudShell",
            "provider_registration_state": "NOT_REGISTERED",
            "session_closed": True,
        },
        "cloud_shell_launch_subscription_id": CLOUD_SHELL_SUBSCRIPTION,
        "subscriptions": [],
        "startup_subscription": {"status": "UNKNOWN", "id": None, "name": None},
        "startup_credit": {
            "visible_amount_usd": 200,
            "visible_expiry": "2026-11-27",
            "remaining_balance": "UNKNOWN",
            "evidence": "Microsoft for Startups portal page",
        },
        "commands": [
            {"command": "az version", "status": "NOT_EXECUTED", "reason": "stop condition appeared before terminal was ready"},
            {"command": "az account list (sanitized query)", "status": "NOT_EXECUTED", "reason": BLOCKER},
            {"command": "az provider show Microsoft.Compute", "status": "NOT_EXECUTED", "reason": BLOCKER},
            {"command": "az vm list-skus", "status": "NOT_EXECUTED", "reason": BLOCKER},
            {"command": "az vm list-usage", "status": "NOT_EXECUTED", "reason": BLOCKER},
        ],
        "azure_mutations": [],
    }


def candidate_report(timestamp: str) -> dict[str, object]:
    candidates: list[dict[str, object]] = []
    price_evidence: list[dict[str, object]] = []
    for preference, region in enumerate(TARGET_REGIONS):
        for sku, expected in TARGET_SKUS.items():
            price, url = retail_query(sku, region)
            hourly = price.get("retail_usd_per_hour", "UNKNOWN")
            price_evidence.append({"sku": sku, "region": region, "status": price["status"], "query_url": url})
            compatibility = (
                "COMPATIBLE"
                if expected["ram_gib"] >= 300 and expected["vcpus"] >= 16 and (expected["temp_disk_gib"] or 0) >= 300
                else "COMPATIBLE_WITH_WARNINGS"
                if expected["ram_gib"] >= 300 and expected["vcpus"] >= 16
                else "INCOMPATIBLE"
            )
            candidates.append(
                {
                    "region": region,
                    "region_preference": preference,
                    "sku": sku,
                    "subscription_id": "UNKNOWN",
                    "subscription_state": "UNKNOWN",
                    "sku_family": "UNKNOWN",
                    "vcpus": expected["vcpus"],
                    "ram_gib": expected["ram_gib"],
                    "temp_disk_gib": expected["temp_disk_gib"] if expected["temp_disk_gib"] is not None else "UNKNOWN",
                    "hardware_basis": "P2A task target registry; live SKU capabilities NOT_EXECUTED",
                    "sku_status": "UNKNOWN",
                    "regional_quota": "UNKNOWN",
                    "family_quota": "UNKNOWN",
                    "restrictions": "UNKNOWN",
                    "retail_usd_hour": hourly,
                    "price": price,
                    "runway_for_200_usd": calculate_runway(hourly),
                    "m3_compatibility": compatibility,
                    "allocation_eligibility": "UNKNOWN",
                    "evidence": [
                        "P2A target SKU registry",
                        "Azure Retail Prices API" if price["status"] == "VERIFIED" else "Azure Retail Prices API query failed or ambiguous",
                    ],
                    "blocker": BLOCKER,
                }
            )
    ranked = rank_candidates(candidates)
    eligible = [candidate for candidate in ranked if candidate["allocation_eligibility"] == "ELIGIBLE_FOR_ALLOCATION_ATTEMPT"]
    return {
        "task_id": "AFA-P2A-001",
        "timestamp": timestamp,
        "status": "BLOCKED",
        "reason": BLOCKER,
        "startup_subscription": "UNKNOWN",
        "startup_credit_visible_usd": 200,
        "remaining_balance": "UNKNOWN",
        "primary_candidate": eligible[0] if eligible else None,
        "secondary_candidate": eligible[1] if len(eligible) > 1 else None,
        "candidates": ranked,
        "price_evidence": price_evidence,
        "azure_resources_created": [],
        "azure_mutations": [],
        "models_downloaded": [],
    }


def candidates_markdown(report: dict[str, object]) -> str:
    lines = [
        "# P2A Azure Candidates",
        "",
        f"Status: `{report['status']}`",
        "",
        f"Reason: `{report['reason']}`",
        "",
        "The public retail price may be verified independently, but SKU, quota, restriction, and allocation eligibility remain `UNKNOWN`.",
        "",
        "| Region | SKU | RAM | Temp disk | Regional quota | Family quota | Restriction | $/h | Status |",
        "| ------ | --- | --: | --------: | -------------: | -----------: | ----------- | --: | ------ |",
    ]
    for candidate in report["candidates"]:
        hourly = candidate["retail_usd_hour"]
        price = f"{hourly:g}" if isinstance(hourly, (int, float)) else "UNKNOWN"
        lines.append(
            f"| {candidate['region']} | {candidate['sku']} | {candidate['ram_gib']} GiB | "
            f"{candidate['temp_disk_gib']} | UNKNOWN | UNKNOWN | UNKNOWN | {price} | UNKNOWN |"
        )
    lines.extend(
        [
            "",
            "No primary or secondary candidate is selected. Provider registration requires an Azure mutation and was not performed.",
            "",
            "Next safe action: obtain explicit authorization for `Microsoft.CloudShell` provider registration or supply sanitized read-only CLI output through another approved route.",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    timestamp = now()
    subscriptions = subscription_report(timestamp)
    candidates = candidate_report(timestamp)
    write_json("P2A_AZURE_SUBSCRIPTIONS.json", subscriptions)
    write_json("P2A_AZURE_CANDIDATES.json", candidates)
    (REPORTS / "P2A_AZURE_CANDIDATES.md").write_text(candidates_markdown(candidates), encoding="utf-8")
    print(f"subscriptions: {REPORTS / 'P2A_AZURE_SUBSCRIPTIONS.json'}")
    print(f"candidates: {REPORTS / 'P2A_AZURE_CANDIDATES.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

