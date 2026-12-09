"""Top-N selections over campaign totals.

Ties are broken by campaign_id so the output is deterministic across runs.
"""

import heapq
from collections.abc import Iterable

from ad_aggregator.metrics import CampaignStats


def top_by_ctr(campaigns: Iterable[CampaignStats], limit: int) -> list[CampaignStats]:
    """Campaigns with the highest CTR; campaigns without impressions are skipped."""
    rated = (campaign for campaign in campaigns if campaign.ctr is not None)
    return heapq.nsmallest(limit, rated, key=lambda c: (-c.ctr, c.campaign_id))


def top_by_cpa(campaigns: Iterable[CampaignStats], limit: int) -> list[CampaignStats]:
    """Campaigns with the lowest CPA; campaigns without conversions are excluded."""
    rated = (campaign for campaign in campaigns if campaign.cpa is not None)
    return heapq.nsmallest(limit, rated, key=lambda c: (c.cpa, c.campaign_id))
