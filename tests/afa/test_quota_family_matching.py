from afa.providers.azure_live import allocation_eligibility, match_quota_family


def test_family_quota_failure_wins_when_regional_quota_passes():
    usage = [
        {"name": "cores", "localized_name": "Total Regional vCPUs", "current": 0, "limit": 100},
        {"name": "standardEDSv5Family", "localized_name": "EDS v5", "current": 0, "limit": 32},
    ]
    quota = match_quota_family(usage, "standardEDSv5Family", 48)
    assert quota["regional_quota"]["remaining"] == 100
    assert quota["family_quota"]["remaining"] == 32
    assert allocation_eligibility("PRESENT_NO_RESTRICTION", quota) == "INSUFFICIENT_FAMILY_QUOTA"


def test_unproven_family_mapping_stays_unknown():
    usage = [{"name": "cores", "localized_name": "Total Regional vCPUs", "current": 0, "limit": 100}]
    quota = match_quota_family(usage, "standardEDSv5Family", 48)
    assert quota["family_quota"] == "UNKNOWN"
    assert allocation_eligibility("PRESENT_NO_RESTRICTION", quota) == "UNKNOWN"

