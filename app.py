"""Delay Ledger: Streamlit dashboard.

Run with:  streamlit run app.py

Every number on the page comes from a .sql file in the sql/ folder, run through
DuckDB. The Python here only picks the filters and draws the results.
"""

import pandas as pd
import streamlit as st

from delay_ledger import charts, database
from delay_ledger.clean import LINE_NAMES, SUBWAY_LINES

st.set_page_config(page_title="Delay Ledger", layout="wide")


@st.cache_resource
def get_connection():
    return database.connect()


@st.cache_data(show_spinner=False)
def query(name: str, year: int, line: str) -> pd.DataFrame:
    """Run sql/<name>.sql for one year and line. Results are cached per filter."""
    # A cursor is a private handle on the shared connection, so two browser
    # sessions asking at once do not trip over each other.
    return database.run_query(get_connection().cursor(), name, year=year, line=line)


@st.cache_data(show_spinner=False)
def available_years() -> list[int]:
    result = get_connection().cursor().execute(
        "SELECT DISTINCT year FROM delays ORDER BY year DESC"
    )
    return [int(row[0]) for row in result.fetchall()]


def line_label(code: str) -> str:
    return "All lines" if code == "ALL" else f"{LINE_NAMES[code]} ({code})"


def sql_and_table(name: str, result: pd.DataFrame) -> None:
    """Under each chart: the SQL that produced it and the rows it returned."""
    with st.expander(f"SQL and table: sql/{name}.sql"):
        st.code(database.read_sql(name), language="sql")
        st.dataframe(result, hide_index=True)


def percent_change(now: float, before: float) -> str:
    return f"{(now - before) / before:+.1%}"


# ---- Header and filters -----------------------------------------------------
st.title("Delay Ledger")
st.caption(
    "What TTC subway delays cost in minutes: which lines, stations and hours "
    "lose the most time, and what causes it. Source: City of Toronto Open Data."
)

# One filter row above everything it scopes.
years = available_years()
year_column, line_column, _ = st.columns([1, 2, 3])
year = year_column.selectbox("Year", years)
line = line_column.selectbox("Line", ["ALL", *SUBWAY_LINES], format_func=line_label)

# ---- Headline numbers -------------------------------------------------------
summary = query("00_summary", year, line).iloc[0]
if pd.isna(summary["delay_minutes"]):
    st.info("No entries for this year and line.")
    st.stop()
previous = query("00_summary", year - 1, line).iloc[0] if year - 1 in years else None
has_previous = previous is not None and not pd.isna(previous["delay_minutes"])

tile1, tile2, tile3, tile4 = st.columns(4)
tile1.metric(
    "Train-delay minutes",
    f"{summary['delay_minutes']:,.0f}",
    delta=(
        f"{percent_change(summary['delay_minutes'], previous['delay_minutes'])} vs {year - 1}"
        if has_previous
        else None
    ),
    delta_color="inverse",  # fewer delay minutes is the good direction
)
tile2.metric(
    "Delays (1 minute or more)",
    f"{summary['delays']:,.0f}",
    delta=(
        f"{percent_change(summary['delays'], previous['delays'])} vs {year - 1}"
        if has_previous
        else None
    ),
    delta_color="inverse",
)
tile3.metric(
    "Typical delay (median)",
    f"{summary['median_delay_minutes']:g} min",
    help=(
        f"Half of all delays are shorter than this. The average is "
        f"{summary['avg_delay_minutes']:.1f} min because a few shutdowns last hours; "
        f"the longest was {summary['longest_delay_minutes']:,.0f} min."
    ),
)
tile4.metric(
    "Incidents with no delay",
    f"{summary['zero_minute_incidents']:,.0f}",
    help="Logged with a delay of zero minutes. Counted here and nowhere else.",
)
st.caption(
    f"{summary['delay_minutes'] / 60:,.0f} hours of held train service in {year}. "
    "These are train-delay minutes: how long service was held. They are not "
    "rider-minutes, because the data does not say how many people were on board."
)

# TODO(you): stretch goal 2. Weight delays by ridership to estimate rider-minutes.
# A delay at Bloor at 8 a.m. costs far more people-time than one at Bessarion at
# midnight. You need riders per station (and ideally per hour). See the README
# roadmap for which ridership tables the portal has and how old they are. Load
# one into DuckDB as a `ridership` table and write sql/08_rider_minutes.sql that
# joins it to `delays` on station.

# ---- Where and why ----------------------------------------------------------
left, right = st.columns(2)
with left:
    st.subheader("Which stations lose the most time?")
    stations = query("01_worst_stations", year, line)
    st.plotly_chart(
        charts.ranked_bars(
            stations.assign(label=stations["station"].str.removesuffix(" STATION")),
            "label",
            "Station",
        ),
        width="stretch",
    )
    sql_and_table("01_worst_stations", stations)
with right:
    st.subheader("What causes it?")
    causes = query("04_top_causes", year, line)
    st.plotly_chart(charts.ranked_bars(causes, "description", "Cause"), width="stretch")
    sql_and_table("04_top_causes", causes)

# ---- Lines and the year so far ----------------------------------------------
left, right = st.columns(2)
with left:
    st.subheader("How do the lines compare?")
    by_line = query("02_by_line", year, line)
    st.plotly_chart(
        charts.ranked_bars(
            by_line.assign(label=by_line["line"].map(LINE_NAMES)),
            "label",
            "Line",
            # with one line selected, the others turn grey: still there to compare
            highlight=[line in ("ALL", code) for code in by_line["line"]],
        ),
        width="stretch",
    )
    st.caption(
        "Line 1 is also the longest and busiest line, so more minutes does not "
        "by itself mean it is run worse."
    )
    sql_and_table("02_by_line", by_line)
with right:
    st.subheader(f"How did {year} build up, month by month?")
    monthly = query("06_monthly_running_total", year, line)
    st.plotly_chart(charts.running_total(monthly, year), width="stretch")
    sql_and_table("06_monthly_running_total", monthly)

# ---- When -------------------------------------------------------------------
st.subheader("When is time lost?")
by_hour = query("03_by_hour_and_day", year, line)
st.plotly_chart(charts.hour_day_heatmap(by_hour), width="stretch")
st.caption(
    "One very long shutdown can darken a single square on its own. Check the "
    "longest delays below before reading a pattern into it."
)
sql_and_table("03_by_hour_and_day", by_hour)

# ---- Tables -----------------------------------------------------------------
left, right = st.columns(2)
with left:
    st.subheader("Each line's worst stations")
    share = query("05_station_share_of_line", year, line)
    st.dataframe(
        share,
        column_config={
            "line": "Line",
            "rank_in_line": "Rank",
            "station": "Station",
            "delay_minutes": st.column_config.NumberColumn("Delay minutes", format="localized"),
            "pct_of_line": st.column_config.ProgressColumn(
                "Share of the line's minutes", format="%.1f%%", min_value=0, max_value=100
            ),
        },
        hide_index=True,
    )
    with st.expander("SQL: sql/05_station_share_of_line.sql"):
        st.code(database.read_sql("05_station_share_of_line"), language="sql")
with right:
    st.subheader("Longest single delays")
    longest = query("07_longest_delays", year, line)
    st.dataframe(
        longest,
        column_config={
            "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
            "time": "Time",
            "station": "Location",
            "line": "Line",
            "delay_minutes": st.column_config.NumberColumn("Delay minutes", format="localized"),
            "description": "Cause",
        },
        hide_index=True,
    )
    with st.expander("SQL: sql/07_longest_delays.sql"):
        st.code(database.read_sql("07_longest_delays"), language="sql")

# ---- How the data was cleaned -----------------------------------------------
with st.expander("How the data was cleaned"):
    st.markdown(
        """
The raw log is typed by hand, so it is cleaned before any SQL runs. Rows are
**dropped** only when they cannot be used, **fixed** when a value can be
repaired, and **flagged** when they are kept as they are with a column to
filter on. This table covers every year in the database, not only the year
selected above.

Zero-minute entries are kept but never counted as delays. They add nothing to
delay minutes; counting them would drag every average down.
"""
    )
    if database.REPORT_CSV.exists():
        report = pd.read_csv(
            database.REPORT_CSV, dtype={"delay_minutes": "Int64"}, keep_default_na=False,
            na_values={"delay_minutes": [""]},
        )
        st.dataframe(report, hide_index=True)
    else:
        st.write("Run `python -m delay_ledger.build` to produce the cleaning report.")
