from afa.providers.azure import parse_regions, parse_sku, score_region


def test_region_discovery_normalizes_and_sorts():
    regions = parse_regions([
        {"name": "westus2", "displayName": "West US 2"},
        {"name": "eastus", "displayName": "East US"},
    ])
    assert [region["name"] for region in regions] == ["eastus", "westus2"]


def test_sku_presence_restriction_and_not_returned_are_distinct():
    present = parse_sku([{
        "name": "Standard_E48d_v5", "family": "standardEDSv5Family", "restrictions": [],
        "capabilities": [{"name": "vCPUs", "value": "48"}],
    }], "Standard_E48d_v5")
    restricted = parse_sku([{
        "name": "Standard_E48d_v5", "family": "standardEDSv5Family",
        "restrictions": [{"type": "Location", "reasonCode": "NotAvailableForSubscription", "restrictionInfo": {"locations": ["eastus"]}}],
    }], "Standard_E48d_v5")
    missing = parse_sku([], "Standard_E48d_v5")
    assert present["sku_status"] == "SKU_PRESENT"
    assert restricted["sku_status"] == "SKU_RESTRICTED"
    assert missing["sku_status"] == "SKU_NOT_RETURNED"
    assert score_region(present, {"allocation_eligibility": "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT"}, 0) > score_region(restricted, {}, 0)

