"""Build everything from scratch: download, clean, load into DuckDB, export.

Run with:  python -m delay_ledger.build
Add --refresh to download the files again instead of using the cached copies.
"""

from __future__ import annotations

import argparse

import pandas as pd

from delay_ledger import clean, database, download

# The most recent complete calendar year on the portal, and the one before it
# for comparison. The "since 2025" file also holds part of 2026; a part-year
# is left out so that yearly totals compare like with like.
YEARS = [2024, 2025]


def check_years_are_complete(delays: pd.DataFrame, years: list[int]) -> None:
    """Stop if a year is missing a month, so a part-year is never ranked."""
    for year in years:
        months = set(delays.loc[delays["year"] == year, "month"])
        if months != set(range(1, 13)):
            raise ValueError(
                f"{year} only has data for months {sorted(months)}. "
                "Remove it from YEARS in build.py or wait for the full year."
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download raw files")
    args = parser.parse_args()

    print("Downloading (cached files are reused)...")
    paths, package = download.download_all(YEARS, refresh=args.refresh)
    for label, path in paths.items():
        print(f"  {label:<14} {path.name}")
    print(f"  licence: {package.get('license_title')}")
    print(f"  portal last refreshed: {package.get('last_refreshed')}")

    delay_paths = [path for label, path in sorted(paths.items()) if label.startswith("delays_")]
    raw = pd.concat([clean.read_delay_file(path) for path in delay_paths], ignore_index=True)
    codes = clean.read_code_lookup(paths["codes"], paths.get("codes_legacy"))
    print(f"  code lookup: {len(codes)} codes ({codes['source'].value_counts().to_dict()})")

    delays, report = clean.clean_delays(raw, set(codes["code"]), YEARS)
    check_years_are_complete(delays, YEARS)

    print("\nCleaning report")
    print(clean.format_report(report))

    database.write_database(delays, codes)
    database.export_files()
    report.to_csv(database.REPORT_CSV, index=False)

    print(f"\nWrote {database.DB_PATH.relative_to(database.PROJECT_DIR)}")
    for path in (database.CLEAN_PARQUET, database.CLEAN_CSV, database.CODES_CSV, database.REPORT_CSV):
        size_kb = path.stat().st_size / 1024
        print(f"Wrote {path.relative_to(database.PROJECT_DIR)} ({size_kb:,.0f} KB)")


if __name__ == "__main__":
    main()
