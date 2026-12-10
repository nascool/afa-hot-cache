from afa.providers.azure_live import rank_candidates


def candidate(region, eligibility, price, family_remaining, preference=0):
    return {
        "subscription_state": "Enabled",
        "region": region,
        "sku": "Standard_E48d_v5",
        "allocation_eligibility": eligibility,
        "m3_compatibility": "COMPATIBLE",
        "retail_usd_hour": price,
        "regional_quota": {"remaining": 100},
        "family_quota": {"remaining": family_remaining},
        "region_preference": preference,
    }


def test_eligible_candidate_outranks_cheaper_ineligible_candidate():
    ranked = rank_candidates([
        candidate("cheap-blocked", "INSUFFICIENT_FAMILY_QUOTA", 1.0, 32),
        candidate("eligible", "ELIGIBLE_FOR_ALLOCATION_ATTEMPT", 3.0, 64),
    ])
    assert ranked[0]["region"] == "eligible"


def test_lower_price_then_headroom_determine_eligible_order():
    ranked = rank_candidates([
        candidate("expensive", "ELIGIBLE_FOR_ALLOCATION_ATTEMPT", 4.0, 100),
        candidate("cheap", "ELIGIBLE_FOR_ALLOCATION_ATTEMPT", 3.0, 60),
    ])
    assert [item["region"] for item in ranked] == ["cheap", "expensive"]

