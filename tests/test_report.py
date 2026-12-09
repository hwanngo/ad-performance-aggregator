from decimal import Decimal

from ad_aggregator.metrics import CampaignStats
from ad_aggregator.report import HEADER, format_row, write_report


def test_format_row_rounds_half_up_to_fixed_decimals():
    stats = CampaignStats("CMP042", 125000, 6250, Decimal("12500.50"), 625)
    assert format_row(stats) == [
        "CMP042",
        "125000",
        "6250",
        "12500.50",
        "625",
        "0.0500",
        "20.00",
    ]


def test_format_row_rounds_ratios_half_up():
    # CTR = 0.00005 -> 0.0001, CPA = 0.125 -> 0.13
    stats = CampaignStats("CMP001", 20000, 1, Decimal("0.25"), 2)
    row = format_row(stats)
    assert row[5] == "0.0001"
    assert row[6] == "0.13"


def test_format_row_leaves_cpa_empty_without_conversions():
    stats = CampaignStats("CMP001", 100, 1, Decimal("5.00"), 0)
    assert format_row(stats)[6] == ""


def test_format_row_leaves_ctr_empty_without_impressions():
    stats = CampaignStats("CMP001", 0, 0, Decimal("5.00"), 1)
    assert format_row(stats)[5] == ""


def test_write_report_writes_header_and_rows(tmp_path):
    path = tmp_path / "out.csv"
    write_report(path, [CampaignStats("CMP001", 1000, 25, Decimal("10.5"), 3)])
    assert path.read_text() == (",".join(HEADER) + "\n" + "CMP001,1000,25,10.50,3,0.0250,3.50\n")


def test_write_report_with_no_rows_writes_only_header(tmp_path):
    path = tmp_path / "out.csv"
    write_report(path, [])
    assert path.read_text() == ",".join(HEADER) + "\n"
