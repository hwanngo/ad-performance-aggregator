"""Per-campaign totals and the ratios derived from them."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CampaignStats:
    """Totals for one campaign.

    Ratios are returned at full precision; rounding is a presentation concern
    handled by the report writer, so rankings are never decided by rounded values.
    """

    campaign_id: str
    impressions: int
    clicks: int
    spend: Decimal
    conversions: int

    @property
    def ctr(self) -> Decimal | None:
        """Click-through rate, or None when the campaign had no impressions."""
        if self.impressions == 0:
            return None
        return Decimal(self.clicks) / Decimal(self.impressions)

    @property
    def cpa(self) -> Decimal | None:
        """Cost per acquisition, or None when the campaign had no conversions."""
        if self.conversions == 0:
            return None
        return self.spend / Decimal(self.conversions)
