"""CSV output of ranked campaigns."""

import csv
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ad_aggregator.metrics import CampaignStats

HEADER = (
    "campaign_id",
    "total_impressions",
    "total_clicks",
    "total_spend",
    "total_conversions",
    "CTR",
    "CPA",
)

MONEY = Decimal("0.01")
RATE = Decimal("0.0001")


def _round(value: Decimal | None, step: Decimal) -> str:
    if value is None:
        return ""
    return str(value.quantize(step, rounding=ROUND_HALF_UP))


def format_row(campaign: CampaignStats) -> list[str]:
    """Render a campaign as CSV fields; an undefined CTR or CPA is left empty."""
    return [
        campaign.campaign_id,
        str(campaign.impressions),
        str(campaign.clicks),
        _round(campaign.spend, MONEY),
        str(campaign.conversions),
        _round(campaign.ctr, RATE),
        _round(campaign.cpa, MONEY),
    ]


def write_report(path: Path, campaigns: Iterable[CampaignStats]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(format_row(campaign) for campaign in campaigns)
