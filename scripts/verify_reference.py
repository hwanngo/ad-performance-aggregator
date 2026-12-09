"""Cross-check the reports against a plain, single-threaded stdlib implementation.

Slow on purpose (no DuckDB, no parallelism): it exists only to confirm that the
fast path produces exactly the same output.

Usage: python scripts/verify_reference.py data/ad_data.csv results/
"""

import csv
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ad_aggregator.cli import CPA_REPORT, CTR_REPORT
from ad_aggregator.metrics import CampaignStats
from ad_aggregator.ranking import top_by_cpa, top_by_ctr
from ad_aggregator.report import write_report


def aggregate_reference(path: Path) -> list[CampaignStats]:
    totals: dict[str, list] = {}
    with path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            entry = totals.setdefault(row["campaign_id"], [0, 0, Decimal(0), 0])
            entry[0] += int(row["impressions"])
            entry[1] += int(row["clicks"])
            entry[2] += Decimal(row["spend"])
            entry[3] += int(row["conversions"])
    return [CampaignStats(campaign_id, *values) for campaign_id, values in totals.items()]


def main() -> int:
    input_path, results_dir = Path(sys.argv[1]), Path(sys.argv[2])
    campaigns = aggregate_reference(input_path)

    all_match = True
    with tempfile.TemporaryDirectory() as scratch:
        expected_dir = Path(scratch)
        write_report(expected_dir / CTR_REPORT, top_by_ctr(campaigns, 10))
        write_report(expected_dir / CPA_REPORT, top_by_cpa(campaigns, 10))
        for name in (CTR_REPORT, CPA_REPORT):
            matches = (expected_dir / name).read_bytes() == (results_dir / name).read_bytes()
            print(f"{name}: {'MATCH' if matches else 'MISMATCH'}")
            all_match = all_match and matches
    return 0 if all_match else 1


if __name__ == "__main__":
    sys.exit(main())
