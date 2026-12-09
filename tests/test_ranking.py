from decimal import Decimal

from ad_aggregator.metrics import CampaignStats
from ad_aggregator.ranking import top_by_cpa, top_by_ctr


def stats(campaign_id: str, impressions: int, clicks: int, spend: str, conversions: int):
    return CampaignStats(campaign_id, impressions, clicks, Decimal(spend), conversions)


def ids(campaigns: list[CampaignStats]) -> list[str]:
    return [campaign.campaign_id for campaign in campaigns]


def test_top_by_ctr_orders_by_highest_ctr():
    campaigns = [
        stats("LOW", 1000, 10, "1", 1),
        stats("HIGH", 1000, 90, "1", 1),
        stats("MID", 1000, 50, "1", 1),
    ]
    assert ids(top_by_ctr(campaigns, limit=10)) == ["HIGH", "MID", "LOW"]


def test_top_by_ctr_respects_limit():
    campaigns = [stats(f"C{i:02d}", 1000, i, "1", 1) for i in range(20)]
    result = top_by_ctr(campaigns, limit=10)
    assert ids(result) == [f"C{i:02d}" for i in range(19, 9, -1)]


def test_top_by_ctr_breaks_ties_by_campaign_id():
    campaigns = [stats("B", 100, 5, "1", 1), stats("A", 200, 10, "1", 1)]
    assert ids(top_by_ctr(campaigns, limit=10)) == ["A", "B"]


def test_top_by_ctr_skips_campaigns_without_impressions():
    campaigns = [stats("NONE", 0, 0, "1", 1), stats("SOME", 100, 1, "1", 1)]
    assert ids(top_by_ctr(campaigns, limit=10)) == ["SOME"]


def test_top_by_ctr_ranks_on_unrounded_values():
    # Both round to 0.3333 but the first is strictly higher.
    campaigns = [stats("LOWER", 30000, 9999, "1", 1), stats("HIGHER", 3, 1, "1", 1)]
    assert ids(top_by_ctr(campaigns, limit=10)) == ["HIGHER", "LOWER"]


def test_top_by_cpa_orders_by_lowest_cpa():
    campaigns = [
        stats("EXPENSIVE", 100, 1, "100.00", 1),
        stats("CHEAP", 100, 1, "10.00", 1),
        stats("MID", 100, 1, "50.00", 1),
    ]
    assert ids(top_by_cpa(campaigns, limit=10)) == ["CHEAP", "MID", "EXPENSIVE"]


def test_top_by_cpa_excludes_zero_conversions():
    campaigns = [stats("ZERO", 100, 1, "0.01", 0), stats("ONE", 100, 1, "50.00", 1)]
    assert ids(top_by_cpa(campaigns, limit=10)) == ["ONE"]


def test_top_by_cpa_breaks_ties_by_campaign_id():
    campaigns = [stats("Z", 100, 1, "20.00", 2), stats("Y", 100, 1, "10.00", 1)]
    assert ids(top_by_cpa(campaigns, limit=10)) == ["Y", "Z"]


def test_rankings_of_empty_input_are_empty():
    assert top_by_ctr([], limit=10) == []
    assert top_by_cpa([], limit=10) == []
