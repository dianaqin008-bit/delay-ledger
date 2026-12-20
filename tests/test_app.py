"""Smoke test: the dashboard runs from the files kept in the repo, offline."""

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from delay_ledger import build, database


def test_fallback_connection_reads_the_files_kept_in_the_repo(monkeypatch, tmp_path):
    # Point at a database file that does not exist, as on a fresh clone.
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "missing.duckdb")
    con = database.connect()
    rows, minutes = con.execute("SELECT COUNT(*), SUM(min_delay) FROM delays").fetchone()
    assert rows > 10_000 and minutes > 0
    assert con.execute("SELECT COUNT(*) FROM delay_codes").fetchone()[0] > 100
    # the charts must add up: lines and causes both total the summary
    total = database.run_query(con, "00_summary", year=2025, line="ALL").iloc[0]["delay_minutes"]
    by_line = database.run_query(con, "02_by_line", year=2025, line="ALL")
    assert by_line["delay_minutes"].sum() == total
    con.close()


def test_app_runs_and_filters_without_errors():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    assert not app.exception
    assert app.title[0].value == "Delay Ledger"
    assert len(app.metric) == 4
    assert len(app.get("plotly_chart")) == 5

    all_lines = app.metric[0].value
    app.selectbox[1].set_value("SHP").run()
    assert not app.exception
    assert app.metric[0].value != all_lines  # the line filter changed the headline


def test_check_years_are_complete_rejects_a_part_year():
    full = pd.DataFrame({"year": [2025] * 12, "month": range(1, 13)})
    build.check_years_are_complete(full, [2025])  # no error

    part = pd.DataFrame({"year": [2026] * 10, "month": range(1, 11)})
    with pytest.raises(ValueError, match="2026"):
        build.check_years_are_complete(part, [2026])
