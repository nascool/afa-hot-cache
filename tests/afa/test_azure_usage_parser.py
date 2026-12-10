from afa.providers.azure import parse_usage, quota_summary


def test_usage_parser_preserves_azure_names_and_computes_headroom():
    raw = [
        {"name": {"value": "cores", "localizedValue": "Total Regional vCPUs"}, "currentValue": 0, "limit": 100, "unit": "Count"},
        {"name": {"value": "standardEDSv5Family", "localizedValue": "Standard EDSv5 Family vCPUs"}, "currentValue": 0, "limit": 64, "unit": "Count"},
    ]
    usage = parse_usage(raw)
    quota = quota_summary(usage, {"sku_status": "SKU_PRESENT", "family": "standardEDSv5Family"}, 48)
    assert quota["regional_vcpu"]["headroom"] == 100
    assert quota["family_vcpu"]["headroom"] == 64
    assert quota["allocation_eligibility"] == "ELIGIBLE_FOR_P2_ALLOCATION_ATTEMPT"


def test_unknown_family_quota_remains_unknown():
    usage = parse_usage([{"name": {"value": "cores", "localizedValue": "Total Regional vCPUs"}, "currentValue": 0, "limit": 100}])
    quota = quota_summary(usage, {"sku_status": "SKU_PRESENT", "family": "unmappedFamily"}, 48)
    assert quota["family_vcpu"] == "UNKNOWN"
    assert quota["allocation_eligibility"] == "NEEDS_MORE_EVIDENCE"

