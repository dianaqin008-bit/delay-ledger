"""Tests for choosing files from the portal's resource list. No network needed."""

import pytest

from delay_ledger.download import pick_resources, years_covered

# Trimmed from a real package_show response for "ttc-subway-delay-data".
PACKAGE = {
    "resources": [
        {"name": "ttc-subway-delay-codes", "format": "XLSX", "datastore_active": False, "url": "u/codes.xlsx"},
        {"name": "ttc-subway-delay-data-readme", "format": "XLSX", "datastore_active": False, "url": "u/readme.xlsx"},
        {"name": "ttc-subway-delay-jan-2014-april-2017", "format": "XLSX", "datastore_active": False, "url": "u/a.xlsx"},
        {"name": "ttc-subway-delay-data-2023", "format": "XLSX", "datastore_active": False, "url": "u/2023.xlsx"},
        {"name": "ttc-subway-delay-data-2024", "format": "XLSX", "datastore_active": False, "url": "u/2024.xlsx"},
        {"name": "TTC Subway Delay Data since 2025", "format": "XLSX", "datastore_active": True, "url": "u/dump"},
        {"name": "TTC Subway Delay Data since 2025.csv", "format": "CSV", "datastore_active": False, "url": "u/2025.csv"},
        {"name": "TTC Subway Delay Data since 2025.json", "format": "JSON", "datastore_active": False, "url": "u/2025.json"},
        {"name": "Code Descriptions", "format": "XLSX", "datastore_active": True, "url": "u/dump2"},
        {"name": "Code Descriptions.csv", "format": "CSV", "datastore_active": False, "url": "u/codes.csv"},
    ]
}


@pytest.mark.parametrize(
    "name, expected",
    [
        ("ttc-subway-delay-data-2024", (2024, 2024)),
        ("TTC Subway Delay Data since 2025.csv", (2025, None)),
        ("ttc-subway-delay-jan-2014-april-2017", None),  # two years: skipped
        ("ttc-subway-delay-data-readme", None),
    ],
)
def test_years_covered(name, expected):
    assert years_covered(name) == expected


def test_pick_resources_finds_one_file_per_year_and_both_lookups():
    picked = pick_resources(PACKAGE, [2024, 2025])
    assert {label: r["url"] for label, r in picked.items()} == {
        "delays_2024": "u/2024.xlsx",
        "delays_2025": "u/2025.csv",
        "codes": "u/codes.csv",
        "codes_legacy": "u/codes.xlsx",
    }


def test_open_ended_file_also_covers_later_years():
    picked = pick_resources(PACKAGE, [2026])
    assert picked["delays_2025"]["url"] == "u/2025.csv"
    assert "delays_2024" not in picked


def test_pick_resources_fails_loudly_when_a_year_is_missing():
    with pytest.raises(ValueError, match="2019"):
        pick_resources(PACKAGE, [2019, 2024])
