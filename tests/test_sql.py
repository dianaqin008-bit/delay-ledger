"""Run every .sql file against a tiny SYNTHETIC table with known answers.

The eight rows below are made up. They are few enough that every expected
number in this file can be worked out by hand from the table.
"""

import datetime as dt

import duckdb
import pandas as pd
import pytest

from delay_ledger import database

#   date         time    station             is_station line  code  minutes
ROWS = [
    ("2025-01-06", "08:10", "ALPHA STATION", True, "YU", "AAA", 10),
    ("2025-01-06", "08:40", "ALPHA STATION", True, "YU", "BBB", 0),
    ("2025-01-07", "17:05", "BETA STATION", True, "YU", "AAA", 30),
    ("2025-02-03", "08:20", "GAMMA STATION", True, "BD", "BBB", 20),
    ("2025-02-04", "23:30", "GAMMA YARD", False, "BD", "ZZZ", 40),  # code not in lookup
    ("2025-03-01", "12:00", "ALPHA STATION", True, "YU", "AAA", 60),
    ("2025-03-02", "09:00", "WHOLE SYSTEM", False, "OTHER", "BBB", 0),
    ("2024-01-08", "08:00", "ALPHA STATION", True, "YU", "AAA", 5),  # the year before
]
CODES = [("AAA", "FIRST CAUSE", "current lookup"), ("BBB", "SECOND CAUSE", "current lookup")]


def synthetic_delays() -> pd.DataFrame:
    table = pd.DataFrame(
        ROWS, columns=["date", "time", "station", "is_station", "line", "code", "min_delay"]
    )
    date = pd.to_datetime(table["date"])
    table["date"] = date.dt.date
    table["year"] = date.dt.year
    table["month"] = date.dt.month
    table["day_of_week"] = date.dt.day_name()
    table["day_number"] = date.dt.day_of_week + 1
    table["hour"] = table["time"].str.slice(0, 2).astype(int)
    return table


@pytest.fixture
def con():
    connection = duckdb.connect()
    codes = pd.DataFrame(CODES, columns=["code", "description", "source"])
    database.load_tables(connection, synthetic_delays(), codes)
    yield connection
    connection.close()


def run(con, name, year=2025, line="ALL"):
    return database.run_query(con, name, year=year, line=line)


def test_there_are_at_least_five_query_files():
    assert len(database.list_queries()) >= 5


@pytest.mark.parametrize("name", database.list_queries())
@pytest.mark.parametrize("line", ["ALL", "YU", "BD", "SHP"])
def test_every_sql_file_runs(con, name, line):
    result = run(con, name, line=line)
    assert isinstance(result, pd.DataFrame)
    assert len(result.columns) > 0


@pytest.mark.parametrize("name", database.list_queries())
def test_every_sql_file_states_its_question(name):
    assert database.read_sql(name).startswith("-- Question:")


def test_summary_counts_zero_minute_rows_separately(con):
    row = run(con, "00_summary").iloc[0]
    assert row["delay_minutes"] == 10 + 30 + 20 + 40 + 60
    assert row["delays"] == 5  # the two zero-minute rows are not delays
    assert row["zero_minute_incidents"] == 2
    assert row["avg_delay_minutes"] == pytest.approx(160 / 5)
    assert row["median_delay_minutes"] == 30
    assert row["longest_delay_minutes"] == 60


def test_summary_respects_the_line_filter(con):
    assert run(con, "00_summary", line="BD").iloc[0]["delay_minutes"] == 60
    assert run(con, "00_summary", year=2024).iloc[0]["delay_minutes"] == 5


def test_worst_stations_ranks_by_minutes_and_skips_non_stations(con):
    result = run(con, "01_worst_stations")
    assert list(result["station"]) == ["ALPHA STATION", "BETA STATION", "GAMMA STATION"]
    assert list(result["delay_minutes"]) == [70, 30, 20]
    assert list(result["delays"]) == [2, 1, 1]  # ALPHA's zero-minute row is not a delay


def test_by_line_totals_add_up_to_the_summary(con):
    result = run(con, "02_by_line")
    assert dict(zip(result["line"], result["delay_minutes"])) == {"YU": 100, "BD": 60, "OTHER": 0}
    assert result["delay_minutes"].sum() == run(con, "00_summary").iloc[0]["delay_minutes"]


def test_by_hour_and_day_puts_each_delay_in_its_slot(con):
    result = run(con, "03_by_hour_and_day").set_index(["day_of_week", "hour"])
    assert result.loc[("Monday", 8), "delay_minutes"] == 10 + 0 + 20
    assert result.loc[("Monday", 8), "delays"] == 2
    assert result.loc[("Tuesday", 23), "delay_minutes"] == 40
    assert dt.date(2025, 1, 6).isoweekday() == 1  # the Monday above really is one


def test_top_causes_joins_descriptions_and_keeps_unknown_codes(con):
    result = run(con, "04_top_causes").set_index("code")
    assert result.loc["AAA", "description"] == "FIRST CAUSE"
    assert result.loc["AAA", "delay_minutes"] == 100
    assert result.loc["ZZZ", "description"] == "UNKNOWN CODE"
    assert result.loc["ZZZ", "delay_minutes"] == 40  # a LEFT JOIN keeps it


def test_station_share_uses_the_line_total_as_the_base(con):
    result = run(con, "05_station_share_of_line").set_index("station")
    # Line YU at stations: ALPHA 70 + BETA 30 = 100. GAMMA is all of BD's 20.
    assert result.loc["ALPHA STATION", "pct_of_line"] == pytest.approx(70.0)
    assert result.loc["BETA STATION", "pct_of_line"] == pytest.approx(30.0)
    assert result.loc["GAMMA STATION", "pct_of_line"] == pytest.approx(100.0)
    assert result.loc["ALPHA STATION", "rank_in_line"] == 1
    assert result.loc["BETA STATION", "rank_in_line"] == 2


def test_running_total_restarts_each_year(con):
    result = run(con, "06_monthly_running_total")
    this_year = result[result["year"] == 2025]
    assert list(this_year["month"]) == [1, 2, 3]
    assert list(this_year["delay_minutes"]) == [40, 60, 60]
    assert list(this_year["running_total"]) == [40, 100, 160]
    assert list(result[result["year"] == 2024]["running_total"]) == [5]


def test_longest_delays_are_sorted_longest_first(con):
    result = run(con, "07_longest_delays")
    assert list(result["delay_minutes"])[:3] == [60, 40, 30]
    assert result.iloc[1]["description"] == "UNKNOWN CODE"


def test_database_file_round_trip(tmp_path):
    path = tmp_path / "test.duckdb"
    codes = pd.DataFrame(CODES, columns=["code", "description", "source"])
    database.write_database(synthetic_delays(), codes, path)
    connection = duckdb.connect(str(path), read_only=True)
    assert connection.execute("SELECT COUNT(*) FROM delays").fetchone()[0] == len(ROWS)
    assert connection.execute("SELECT COUNT(*) FROM delay_codes").fetchone()[0] == 2
    connection.close()
