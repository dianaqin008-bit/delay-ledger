"""Tests for the cleaning rules.

Every table in this file is SYNTHETIC: a handful of made-up rows, each one
written to trigger exactly one rule, so the expected counts can be checked by
reading the rows. No real TTC data is used here.
"""

import pandas as pd
import pytest

from delay_ledger.clean import (
    clean_delays,
    clean_description,
    clean_line,
    clean_station,
    is_single_station,
    parse_legacy_codes,
    parse_time,
    repair_encoding,
    standardize_columns,
    tidy_station_name,
)

COLUMNS = ["Date", "Time", "Day", "Station", "Code", "Min Delay", "Min Gap", "Bound", "Line", "Vehicle"]

# One synthetic row per situation. The comment says which rule it is for.
SYNTHETIC_ROWS = [
    # --- clean rows
    ["2025-03-03", "08:15", "Monday", "BLOOR STATION", "AAA", "5", "9", "N", "YU", "5001"],
    ["2025-03-03", "17:40", "Monday", "KIPLING STATION", "BBB", "10", "14", "W", "BD", "5002"],
    # --- dropped
    ["2025-03-04", "25:10", "Tuesday", "BLOOR STATION", "AAA", "4", "8", "N", "YU", "5003"],  # impossible time
    ["not a date", "09:00", "Tuesday", "BLOOR STATION", "AAA", "4", "8", "N", "YU", "5004"],  # bad date
    ["2023-06-01", "09:00", "Thursday", "BLOOR STATION", "AAA", "7", "11", "N", "YU", "5005"],  # other year
    ["2025-03-05", "09:00", "Wednesday", "BLOOR STATION", "AAA", "-3", "0", "N", "YU", "5006"],  # negative
    ["2025-03-05", "09:30", "Wednesday", None, "AAA", "6", "10", "N", "YU", "5007"],  # no station
    ["2025-03-03", "08:15", "Monday", "BLOOR STATION", "AAA", "5", "9", "N", "YU", "5001"],  # duplicate of row 1
    # --- fixed
    ["2025-03-06", "10:00", "Friday", "FINCH STATION", "AAA", "3", "7", "S", "YU", "5008"],  # 6 March 2025 is a Thursday
    ["2025-03-07", "11:00", "Friday", "PIONEER VILLAGE STATIO", "AAA", "2", "6", "S", "YU", "5009"],  # cut off
    ["2025-03-07", "12:00", "Friday", "FINCH STATION - PLATFORM 2", "AAA", "8", "12", "S", "YU", "5010"],  # note
    ["2025-03-07", "13:00", "Friday", "DUNDAS STATION", "AAA", "4", "8", "S", "YUS", "5011"],  # old name, old line label
    # --- flagged
    ["2025-03-08", "14:00", "Saturday", "UNION STATION TO KING", "AAA", "20", "24", "N", "YU", "5012"],  # stretch
    ["2025-03-08", "15:00", "Saturday", "GREENWOOD YARD", "AAA", "0", "0", None, None, "0"],  # yard, no line, zero
    ["2025-03-08", "16:00", "Saturday", "KEELE STATION", "ZZZ", "6", "10", "E", "BD", "5013"],  # unknown code
    ["2025-03-09", "01:05", "Sunday", "KEELE STATION", "BBB", "0", "0", "E", "BD", "5014"],  # zero minutes
]


@pytest.fixture
def cleaned():
    raw = pd.DataFrame(SYNTHETIC_ROWS, columns=COLUMNS, dtype=str)
    return clean_delays(raw, known_codes={"AAA", "BBB"}, years=[2025])


def rows_for(report: pd.DataFrame, text: str) -> int:
    """Row count on the report line whose step contains `text`."""
    matches = report[report["step"].str.contains(text, regex=False)]
    assert len(matches) == 1, f"expected one report line containing {text!r}"
    return int(matches["rows"].iloc[0])


def test_report_counts_every_dropped_row(cleaned):
    tidy, report = cleaned
    assert rows_for(report, "Rows in the raw files") == 16
    assert rows_for(report, "Date or time missing or impossible") == 2
    assert rows_for(report, "Outside the years analysed") == 1
    assert rows_for(report, "Delay minutes missing or negative") == 1
    assert rows_for(report, "Station missing") == 1
    assert rows_for(report, "Exact duplicate") == 1
    # 16 rows in, 6 dropped, 10 left
    assert rows_for(report, "Rows in the clean table") == 10
    assert len(tidy) == 10


def test_report_counts_every_fix_and_flag(cleaned):
    _, report = cleaned
    assert rows_for(report, "Day of week did not match") == 1
    assert rows_for(report, "Station name cut off") == 2
    assert rows_for(report, "Old or alternative station name") == 1
    assert rows_for(report, "Line label was an older spelling") == 1
    assert rows_for(report, "Location is not a single station") == 2
    assert rows_for(report, "Line is blank") == 1
    assert rows_for(report, "Delay code is not in either code lookup") == 1
    assert rows_for(report, "Zero-minute entry") == 2


def test_delay_minutes_survive_cleaning(cleaned):
    tidy, report = cleaned
    # kept rows carry 5 + 10 + 3 + 2 + 8 + 4 + 20 + 0 + 6 + 0 minutes
    assert tidy["min_delay"].sum() == 58
    end = report[report["step"] == "Rows in the clean table"].iloc[0]
    assert end["delay_minutes"] == 58


def test_fixed_values_are_what_we_expect(cleaned):
    tidy, _ = cleaned
    by_vehicle = tidy.set_index("vehicle")
    assert by_vehicle.loc["5008", "day_of_week"] == "Thursday"
    assert by_vehicle.loc["5008", "day_number"] == 4
    assert by_vehicle.loc["5009", "station"] == "PIONEER VILLAGE STATION"
    assert by_vehicle.loc["5010", "station"] == "FINCH STATION"
    assert by_vehicle.loc["5011", "station"] == "TMU STATION"
    assert by_vehicle.loc["5011", "line"] == "YU"
    assert by_vehicle.loc["5011", "station_raw"] == "DUNDAS STATION"  # original kept
    assert not by_vehicle.loc["5012", "is_station"]
    assert by_vehicle.loc["0", "line"] == "OTHER"
    assert by_vehicle.loc["5014", "hour"] == 1
    assert by_vehicle.loc["5002", "month"] == 3 and by_vehicle.loc["5002", "year"] == 2025


def test_zero_minute_rows_are_kept(cleaned):
    tidy, _ = cleaned
    assert (tidy["min_delay"] == 0).sum() == 2


def test_dates_in_two_formats_both_parse():
    # The Excel files give a timestamp and the CSV gives a plain date. Mixing
    # them once turned a whole file into missing dates; this guards that fix.
    rows = [
        ["2024-05-01 00:00:00", "08:00", "Wednesday", "BLOOR STATION", "AAA", "5", "9", "N", "YU", "1"],
        ["2025-05-01", "08:00", "Thursday", "BLOOR STATION", "AAA", "5", "9", "N", "YU", "2"],
    ]
    raw = pd.DataFrame(rows, columns=COLUMNS, dtype=str)
    tidy, report = clean_delays(raw, {"AAA"}, [2024, 2025])
    assert len(tidy) == 2
    assert rows_for(report, "Date or time missing or impossible") == 0


def test_standardize_columns_ignores_case_and_extra_columns():
    raw = pd.DataFrame([[1] + SYNTHETIC_ROWS[0]], columns=["_id"] + [c.upper() for c in COLUMNS])
    tidy = standardize_columns(raw)
    assert "min_delay" in tidy.columns and "_id" not in tidy.columns


def test_standardize_columns_names_the_missing_column():
    raw = pd.DataFrame(SYNTHETIC_ROWS, columns=COLUMNS).drop(columns="Min Delay")
    with pytest.raises(ValueError, match="min delay"):
        standardize_columns(raw)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("07:05", "07:05"),
        ("7:05", "07:05"),
        ("23:59:00", "23:59"),
        ("00:00", "00:00"),
        ("24:00", None),
        ("12:75", None),
        ("noon", None),
        (None, None),
    ],
)
def test_parse_time(raw, expected):
    assert parse_time(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Bloor Station", "BLOOR STATION"),
        ("ST. CLAIR  STATION", "ST CLAIR STATION"),
        ("PIONEER VILLAGE STATIO", "PIONEER VILLAGE STATION"),
        ("NORTH YORK CENTRE STAT", "NORTH YORK CENTRE STATION"),
        ("KENNEDY BD STATION - P", "KENNEDY BD STATION"),
        ("FINCH STATION (PLATFOR", "FINCH STATION"),
        ("UNION STATION TO KING", "UNION STATION TO KING"),  # a stretch: left whole
        ("GREENWOOD YARD", "GREENWOOD YARD"),
    ],
)
def test_tidy_station_name(raw, expected):
    assert tidy_station_name(raw) == expected


def test_clean_station_maps_old_names_to_current_ones():
    assert clean_station("DUNDAS STATION") == "TMU STATION"
    assert clean_station("NORTH YORK CENTRE STAT") == "NORTH YORK CTR STATION"
    assert clean_station("DUNDAS WEST STATION") == "DUNDAS WEST STATION"  # not an alias


@pytest.mark.parametrize(
    "name, expected",
    [
        ("BLOOR STATION", True),
        ("ST GEORGE YU STATION", True),
        ("GREENWOOD YARD", False),
        ("UNION STATION TO KING", False),
        ("UNION TO KING STATION", False),
        ("ST CLAIR & BLOOR", False),
        ("YONGE-UNIVERSITY AND B", False),
    ],
)
def test_is_single_station(name, expected):
    assert is_single_station(name) is expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("YU", "YU"),
        (" bd ", "BD"),
        ("SHP", "SHP"),
        ("YUS", "YU"),
        ("YU/BD", "OTHER"),
        ("29 DUFFERIN", "OTHER"),
        (None, "OTHER"),
        (float("nan"), "OTHER"),
    ],
)
def test_clean_line(raw, expected):
    assert clean_line(raw) == expected


def test_repair_encoding_recovers_a_garbled_dash():
    dash = "\u2013"  # an en dash
    garbled = dash.encode("utf-8").decode("latin-1")  # how the lookup file stores it
    assert len(garbled) == 3
    assert repair_encoding(f"TRAIN {garbled} TRANSPORTED") == f"TRAIN {dash} TRANSPORTED"
    assert repair_encoding("PLAIN TEXT") == "PLAIN TEXT"
    assert repair_encoding(f"ALREADY FINE {dash}") == f"ALREADY FINE {dash}"


def test_clean_description_gives_plain_upper_case_text():
    garbled = "\u2013".encode("utf-8").decode("latin-1")
    assert clean_description(f"Injured customer {garbled} transported ") == (
        "INJURED CUSTOMER - TRANSPORTED"
    )


def test_parse_legacy_codes_reads_both_side_by_side_tables():
    # Same layout as the old lookup spreadsheet: a blank row, a header row,
    # then two (number, code, description) tables separated by a blank column.
    sheet = pd.DataFrame(
        [
            [None, None, None, None, None, None, None, None],
            [None, None, "SUB RMENU CODE", "CODE DESCRIPTION", None, None, "SRT RMENU CODE", "CODE DESCRIPTION"],
            [None, "1", "AAA", "First cause", None, "1", "XXA", "Other first cause"],
            [None, "2", "BBB", "Second cause", None, None, None, None],
        ]
    )
    codes = parse_legacy_codes(sheet)
    assert dict(zip(codes["code"], codes["description"])) == {
        "AAA": "First cause",
        "BBB": "Second cause",
        "XXA": "Other first cause",
    }
