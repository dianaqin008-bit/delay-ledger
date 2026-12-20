"""Download TTC subway delay files from the City of Toronto Open Data portal.

The portal runs CKAN, an open-source data catalogue with a JSON API. A dataset
is called a "package" and each file inside it is a "resource". We ask the API
what resources exist instead of hard-coding file links, because the City adds
a new file each year and renames things now and then.

Docs: https://open.toronto.ca/dataset/ttc-subway-delay-data/
No API key is needed.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import requests

API_URL = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"
PACKAGE_ID = "ttc-subway-delay-data"
USER_AGENT = "portfolio-research-client"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# TODO(you): stretch goal 1. The bus and streetcar delay data live in two more
# packages with the same yearly-file layout: "ttc-bus-delay-data" and
# "ttc-streetcar-delay-data". Pass a different package id to fetch_package(),
# check what their columns are called (they differ from the subway files:
# "Route" and "Location" instead of "Line" and "Station"), and add a `mode`
# column in clean.py so all three can share one table.


def fetch_package(package_id: str = PACKAGE_ID, timeout: float = 30) -> dict:
    """Ask the portal to describe a dataset: its licence and its list of files."""
    response = requests.get(
        f"{API_URL}/package_show",
        params={"id": package_id},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["result"]


def years_covered(resource_name: str) -> tuple[int, int | None] | None:
    """Work out which years a delay file holds from its name.

    Returns (first_year, last_year). last_year is None for an open-ended file
    such as "TTC Subway Delay Data since 2025", which the City appends to
    every month. Returns None when the name is not a single-year or "since"
    file (for example the 2014 to 2017 archive, which this project skips).
    """
    name = resource_name.lower()
    since = re.search(r"since[ -](20\d{2})", name)
    if since:
        return int(since.group(1)), None
    years = re.findall(r"20\d{2}", name)
    if len(years) == 1:
        return int(years[0]), int(years[0])
    return None


def pick_resources(package: dict, years: list[int]) -> dict[str, dict]:
    """Choose the files we need from a package's resource list.

    Returns a dict of label -> resource. Labels are "delays_<first year>" for
    each delay file that overlaps the years asked for, "codes" for the current
    code lookup and "codes_legacy" for the older lookup spreadsheet.
    """
    picked = {}
    years_found = set()
    for resource in package["resources"]:
        name = resource["name"].lower()
        file_format = resource["format"].upper()
        # "datastore_active" entries are database views of the same data, not
        # files. Skip them so nothing is downloaded twice.
        if resource.get("datastore_active"):
            continue

        if name.startswith("code descriptions") and file_format == "CSV":
            picked["codes"] = resource
        elif "delay-codes" in name:
            picked["codes_legacy"] = resource
        elif file_format in ("CSV", "XLSX"):
            covered = years_covered(name)
            if covered is None:
                continue  # the readme, or the multi-year 2014 to 2017 archive
            first, last = covered
            wanted = [y for y in years if y >= first and (last is None or y <= last)]
            if wanted:
                picked[f"delays_{first}"] = resource
                years_found.update(wanted)

    missing = sorted(set(years) - years_found)
    if missing:
        raise ValueError(f"No delay file found on the portal for year(s) {missing}")
    if "codes" not in picked:
        raise ValueError("No delay-code lookup found on the portal")
    return picked


def download_file(url: str, folder: Path = RAW_DIR, refresh: bool = False) -> Path:
    """Download one file into `folder` unless it is already there.

    Cached files are reused so the portal is not hit again on every run. Pass
    refresh=True to fetch a newer copy of the open-ended "since" file.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / url.rsplit("/", 1)[-1]
    if path.exists() and not refresh:
        return path

    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120)
    response.raise_for_status()
    path.write_bytes(response.content)
    time.sleep(1)  # be polite: at most one download a second
    return path


def download_all(years: list[int], refresh: bool = False) -> tuple[dict[str, Path], dict]:
    """Download every file needed for `years`.

    Returns (paths, package): a dict of label -> local file path, and the
    package description (which carries the licence and last-refreshed date).
    """
    package = fetch_package()
    resources = pick_resources(package, years)
    paths = {
        label: download_file(resource["url"], refresh=refresh)
        for label, resource in resources.items()
    }
    return paths, package
