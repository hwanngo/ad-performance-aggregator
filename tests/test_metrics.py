from decimal import Decimal

from ad_aggregator.metrics import CampaignStats


def make_stats(**overrides) -> CampaignStats:
    values = {
        "campaign_id": "CMP001",
        "impressions": 1000,
        "clicks": 50,
        "spend": Decimal("100.00"),
        "conversions": 4,
    }
    values.update(overrides)
    return CampaignStats(**values)


def test_ctr_is_clicks_over_impressions():
    assert make_stats(impressions=1000, clicks=50).ctr == Decimal("0.05")


def test_ctr_is_none_when_no_impressions():
    assert make_stats(impressions=0, clicks=0).ctr is None


def test_cpa_is_spend_over_conversions():
    assert make_stats(spend=Decimal("100.00"), conversions=4).cpa == Decimal("25")


def test_cpa_is_none_when_no_conversions():
    assert make_stats(conversions=0).cpa is None


def test_ratios_keep_full_precision_for_ranking():
    stats = make_stats(impressions=3, clicks=1, spend=Decimal("10.00"), conversions=3)
    assert stats.ctr == Decimal(1) / Decimal(3)
    assert stats.cpa == Decimal("10.00") / Decimal(3)
