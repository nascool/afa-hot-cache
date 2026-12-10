"""P2A live Azure evidence normalization without Azure mutations."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


TARGET_REGIONS = (
    "southeastasia",
    "japaneast",
    "eastasia",
    "australiaeast",
    "eastus",
    "eastus2",
    "centralus",
)

TARGET_SKUS = {
    "Standard_E48d_v5": {"vcpus": 48, "ram_gib": 384, "temp_disk_gib": 1800},
    "Standard_M16ms": {"vcpus": 16, "ram_gib": 437.5, "temp_disk_gib": None},
    "Standard_E64d_v5": {"vcpus": 64, "ram_gib": 512, "temp_disk_gib": 2400},
}

ELIGIBILITY_STATES = frozenset(
    {
        "ELIGIBLE_FOR_ALLOCATION_ATTEMPT",
        "RESTRICTED",
        "INSUFFICIENT_REGIONAL_QUOTA",
        "INSUFFICIENT_FAMILY_QUOTA",
        "SKU_NOT_AVAILABLE",
        "UNKNOWN",
    }
)


def _normalized_name(value: object) -> str:
    return "".join(character for character in str(value or "").lower() if character.isalnum())


def _quota_value(item: dict[str, Any] | None) -> dict[str, int] | str:
    if item is None or item.get("current") is None or item.get("limit") is None:
        return "UNKNOWN"
    current = int(item["current"])
    limit = int(item["limit"])
    return {"current": current, "limit": limit, "remaining": limit - current}


def match_quota_family(
    usage: Iterable[dict[str, Any]], sku_family: str | None, required_vcpus: int
) -> dict[str, Any]:
    """Match the exact Azure SKU family to its quota record and evaluate both gates."""

    records = list(usage)
    regional_record = next(
        (
            item
            for item in records
            if _normalized_name(item.get("name")) == "cores"
            or "totalregionalvcpu" in _normalized_name(item.get("localized_name"))
        ),
        None,
    )
    family_record = None
    if sku_family:
        expected = _normalized_name(sku_family)
        family_record = next(
            (item for item in records if _normalized_name(item.get("name")) == expected),
            None,
        )
    regional = _quota_value(regional_record)
    family = _quota_value(family_record)
    return {
        "required_vcpus": required_vcpus,
        "regional_quota": regional,
        "family_quota": family,
        "family_mapping": sku_family if family_record is not None else "UNKNOWN",
    }


def normalize_sku_status(sku_status: str | None, restrictions: Iterable[object] = ()) -> str:
    restrictions = list(restrictions)
    if sku_status in {"SKU_PRESENT", "PRESENT_NO_RESTRICTION"} and not restrictions:
        return "PRESENT_NO_RESTRICTION"
    if sku_status in {"SKU_RESTRICTED", "PRESENT_RESTRICTED"} or restrictions:
        return "PRESENT_RESTRICTED"
    if sku_status in {"SKU_NOT_RETURNED", "NOT_RETURNED"}:
        return "NOT_RETURNED"
    return "UNKNOWN"


def allocation_eligibility(sku_status: str, quota: dict[str, Any]) -> str:
    """Return exactly one P2A eligibility state without inferring missing evidence."""

    if sku_status == "PRESENT_RESTRICTED":
        return "RESTRICTED"
    if sku_status == "NOT_RETURNED":
        return "SKU_NOT_AVAILABLE"
    if sku_status != "PRESENT_NO_RESTRICTION":
        return "UNKNOWN"
    regional = quota.get("regional_quota")
    family = quota.get("family_quota")
    required = quota.get("required_vcpus")
    if regional == "UNKNOWN" or family == "UNKNOWN" or required is None:
        return "UNKNOWN"
    if regional["remaining"] < required:
        return "INSUFFICIENT_REGIONAL_QUOTA"
    if family["remaining"] < required:
        return "INSUFFICIENT_FAMILY_QUOTA"
    return "ELIGIBLE_FOR_ALLOCATION_ATTEMPT"


def _is_linux_payg_primary(item: dict[str, Any], sku: str, region: str) -> bool:
    product = str(item.get("productName", "")).lower()
    meter = str(item.get("meterName", "")).lower()
    sku_name = str(item.get("skuName", "")).lower()
    price_type = item.get("type", item.get("priceType"))
    rejected_markers = ("windows", "spot", "low priority", "dev/test", "devtest")
    return all(
        (
            item.get("serviceName") == "Virtual Machines",
            item.get("armSkuName") == sku,
            item.get("armRegionName") == region,
            price_type == "Consumption",
            item.get("unitOfMeasure") == "1 Hour",
            item.get("currencyCode", "USD") == "USD",
            item.get("isPrimaryMeterRegion") is True,
            not item.get("reservationTerm"),
            not any(marker in product or marker in meter or marker in sku_name for marker in rejected_markers),
        )
    )


def select_linux_payg_price(
    payload: dict[str, Any], sku: str, region: str, observed_at: str | None = None
) -> dict[str, Any]:
    """Select one authoritative Linux PAYG primary hourly meter or keep it unknown."""

    matches = [item for item in payload.get("Items", []) if _is_linux_payg_primary(item, sku, region)]
    priced: list[tuple[Decimal, dict[str, Any]]] = []
    for item in matches:
        try:
            priced.append((Decimal(str(item["retailPrice"])), item))
        except (KeyError, InvalidOperation):
            continue
    unique_prices = sorted({price for price, _ in priced})
    if len(unique_prices) != 1:
        return {
            "status": "UNKNOWN" if not unique_prices else "AMBIGUOUS",
            "sku": sku,
            "region": region,
            "retail_usd_per_hour": "UNKNOWN",
            "candidate_meter_count": len(priced),
            "source": "Azure Retail Prices API",
        }
    price = unique_prices[0]
    item = sorted(
        (entry for entry_price, entry in priced if entry_price == price),
        key=lambda entry: (str(entry.get("meterId", "")), str(entry.get("skuId", ""))),
    )[0]
    timestamp = observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "status": "VERIFIED",
        "sku": sku,
        "region": region,
        "currency": "USD",
        "price_type": "Consumption",
        "retail_usd_per_hour": float(price),
        "meter_name": item.get("meterName"),
        "product_name": item.get("productName"),
        "meter_id": item.get("meterId"),
        "observed_at": timestamp,
        "source": "Azure Retail Prices API",
    }


def calculate_runway(hourly_rate: float | int | str) -> dict[str, float] | str:
    if hourly_rate == "UNKNOWN":
        return "UNKNOWN"
    rate = Decimal(str(hourly_rate))
    if rate <= 0:
        return "UNKNOWN"
    return {
        "one_hour_cost_usd": float(rate),
        "three_hour_cost_usd": float(rate * 3),
        "six_hour_cost_usd": float(rate * 6),
        "hours_for_200_usd": round(float(Decimal("200") / rate), 4),
    }


def rank_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank only from proven eligibility, compatibility, price, quota headroom and preference."""

    def key(candidate: dict[str, Any]) -> tuple[Any, ...]:
        eligible = candidate.get("allocation_eligibility") == "ELIGIBLE_FOR_ALLOCATION_ATTEMPT"
        subscription_enabled = candidate.get("subscription_state") == "Enabled"
        compatible = candidate.get("m3_compatibility") == "COMPATIBLE"
        price = candidate.get("retail_usd_hour")
        price_known = isinstance(price, (int, float))
        regional = candidate.get("regional_quota")
        family = candidate.get("family_quota")
        headroom = min(
            regional.get("remaining", -1) if isinstance(regional, dict) else -1,
            family.get("remaining", -1) if isinstance(family, dict) else -1,
        )
        return (
            not subscription_enabled,
            not eligible,
            not compatible,
            not price_known,
            float(price) if price_known else float("inf"),
            -headroom,
            int(candidate.get("region_preference", 999)),
            str(candidate.get("region", "")),
            str(candidate.get("sku", "")),
        )

    return sorted((dict(candidate) for candidate in candidates), key=key)

