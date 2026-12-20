"""Turn the raw TTC delay files into one tidy table, and count every change.

The raw files are typed in by hand at TTC Transit Control, so the same station
shows up under many spellings, names are cut off at 22 characters, and the
"Line" column sometimes holds a bus route. Each rule below is small on purpose
so you can explain it, and `clean_delays` reports how many rows each rule
touched. A cleaning step you cannot count is a step you cannot defend.

What "delay minutes" means here: the `Min Delay` column is how long TRAIN
SERVICE was held, in minutes. It is not the time riders lost. One 10-minute
delay at rush hour holds up far more people than one at 1 a.m., and this
table cannot tell them apart. See the ridership TODO in the README.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

# Raw column name (lower case) -> the name used in the tidy table.
COLUMN_NAMES = {
    "date": "date",
    "time": "time",
    "day": "day_of_week",
    "station": "station_raw",
    "code": "code",
    "min delay": "min_delay",
    "min gap": "min_gap",
    "bound": "bound",
    "line": "line_raw",
    "vehicle": "vehicle",
}

OTHER_LINE = "OTHER"
LINE_NAMES = {
    "YU": "Line 1 Yonge-University",
    "BD": "Line 2 Bloor-Danforth",
    "SHP": "Line 4 Sheppard",
    OTHER_LINE: "Other or more than one line",
}
SUBWAY_LINES = ("YU", "BD", "SHP")

# Old or alternative spellings -> the name used in the newest rows. Every pair
# was read off the data: the left-hand name stops appearing (or appears far
# less often) once the right-hand name starts.
STATION_ALIASES = {
    "DUNDAS STATION": "TMU STATION",  # renamed, switches on 2025-12-02
    "EGLINTON WEST STATION": "CEDARVALE YU STATION",  # switches on 2025-12-03
    "VAUGHAN MC STATION": "VMC STATION",  # switches on 2025-02-27
    "ST GEORGE YUS STATION": "ST GEORGE YU STATION",
    "SPADINA YUS STATION": "SPADINA YU STATION",
    "NORTH YORK CENTRE STATION": "NORTH YORK CTR STATION",
    "MAIN STATION": "MAIN STREET STATION",
    "KENNEDY STATION": "KENNEDY BD STATION",
}

# Words that mean the entry covers a stretch of track between two places,
# for example "UNION STATION TO KING" or "ST CLAIR & BLOOR".
RANGE_WORDS = re.compile(r"\b(TO|TOWARD|TOWARDS|AND)\b|&")

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---- Reading the raw files --------------------------------------------------


def read_delay_file(path: Path) -> pd.DataFrame:
    """Read one raw delay file (CSV or Excel) with every column as text.

    Reading as text first means pandas cannot silently guess a type wrong.
    Dates, times and minutes are parsed explicitly in `clean_delays`.
    """
    path = Path(path)
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, dtype=str)
    return pd.read_excel(path, dtype=str)


def standardize_columns(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename the raw columns to snake_case and drop any we do not use.

    Column names differ a little between yearly files (the newer CSV has an
    extra `_id` row counter), so match on the lower-cased name.
    """
    renamed = raw.rename(columns=lambda name: " ".join(str(name).lower().split()))
    missing = [name for name in COLUMN_NAMES if name not in renamed.columns]
    if missing:
        raise ValueError(f"Raw file is missing expected column(s): {missing}")
    return renamed[list(COLUMN_NAMES)].rename(columns=COLUMN_NAMES)


def read_code_lookup(current_csv: Path, legacy_xlsx: Path | None = None) -> pd.DataFrame:
    """Build the delay-code lookup: one row per code with its description.

    The current lookup (a CSV) is used first. The older spreadsheet fills in
    codes the current file lacks, such as PUTO, which the current file spells
    "PUT0" with a zero, and the codes of the closed Scarborough RT.
    """
    current = pd.read_csv(current_csv, dtype=str)
    current = current.rename(columns=str.lower)[["code", "description"]]
    current["source"] = "current lookup"
    frames = [current]
    if legacy_xlsx is not None:
        legacy = parse_legacy_codes(pd.read_excel(legacy_xlsx, header=None, dtype=str))
        legacy["source"] = "legacy lookup"
        frames.append(legacy)

    codes = pd.concat(frames, ignore_index=True).dropna(subset=["code", "description"])
    codes["code"] = codes["code"].map(clean_code)
    codes["description"] = codes["description"].map(clean_description)
    # keep="first" keeps the current lookup's wording when both files have a code
    return codes.drop_duplicates(subset="code", keep="first").reset_index(drop=True)


def parse_legacy_codes(sheet: pd.DataFrame) -> pd.DataFrame:
    """Pull (code, description) pairs out of the older lookup spreadsheet.

    That sheet holds two tables side by side (subway codes and Scarborough RT
    codes) under a header row. We find each "CODE DESCRIPTION" header cell and
    read the cells below it, with the code in the column to its left.
    """
    pairs = []
    for row in range(sheet.shape[0]):
        for col in range(1, sheet.shape[1]):
            if str(sheet.iat[row, col]).strip().upper() == "CODE DESCRIPTION":
                block = sheet.iloc[row + 1 :, [col - 1, col]].dropna()
                block.columns = ["code", "description"]
                pairs.append(block)
    if not pairs:
        raise ValueError("No 'CODE DESCRIPTION' header found in the legacy lookup")
    return pd.concat(pairs, ignore_index=True)


# ---- Rules for single values ------------------------------------------------


def parse_time(value) -> str | None:
    """Return a 24-hour time as "HH:MM", or None if it is not a real time.

    Accepts "07:05", "7:05" and "07:05:00". Rejects "25:10" and "12:75".
    """
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(:\d{2})?", str(value).strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def tidy_station_name(raw) -> str:
    """Repair the text of a station name without changing which place it means.

    - upper case, single spaces, no full stops ("ST. CLAIR" -> "ST CLAIR")
    - names cut off at 22 characters get their last word back
      ("PIONEER VILLAGE STATIO" -> "PIONEER VILLAGE STATION")
    - notes after the name are dropped
      ("FINCH STATION - PLATFORM 2" -> "FINCH STATION")
    A note that names a second place ("UNION STATION TO KING") is kept, so
    that `is_single_station` can tell it is a stretch of track.
    """
    name = " ".join(str(raw).upper().replace(".", "").split())
    name = re.sub(r" STAT?I?O?$", " STATION", name)
    head, word, tail = name.partition(" STATION")
    if word and not RANGE_WORDS.search(tail):
        name = head + " STATION"
    return name


def clean_station(raw) -> str:
    """Tidy a station name, then map old names to the current one."""
    name = tidy_station_name(raw)
    return STATION_ALIASES.get(name, name)


def is_single_station(name: str) -> bool:
    """True when a cleaned location is one station, not a yard or a stretch.

    "BLOOR STATION" is. "GREENWOOD YARD", "UNION STATION TO KING" and
    "YONGE-UNIVERSITY AND B" (a line-wide notice) are not.
    """
    return name.endswith(" STATION") and not RANGE_WORDS.search(name)


def clean_line(raw) -> str:
    """Map the Line column to YU, BD, SHP or OTHER.

    "YUS" is an older label for the Yonge-University line, so it becomes "YU".
    Everything that is not exactly one subway line becomes OTHER: blanks,
    notices that cover two lines ("YU/BD"), and bus routes typed into the
    wrong column ("29 DUFFERIN").
    """
    if pd.isna(raw):
        return OTHER_LINE
    line = str(raw).upper().strip()
    if line == "YUS":
        line = "YU"
    return line if line in SUBWAY_LINES else OTHER_LINE


def clean_code(raw) -> str:
    """Upper-case a delay code and strip stray spaces ("PUTDN " -> "PUTDN")."""
    return str(raw).upper().strip()


def repair_encoding(text: str) -> str:
    """Repair text whose special characters were garbled by a wrong encoding.

    In the current code lookup every long dash shows up as three junk
    characters (an "a" with a circumflex, then two invisible ones). The file
    was saved as UTF-8, read by some program as Latin-1, and saved again.
    Reversing those two steps gets the dash back. Text that was never garbled
    fails the round trip and is returned unchanged.
    """
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def clean_description(raw) -> str:
    """Tidy a code description: repair encoding, plain dashes, upper case."""
    text = repair_encoding(str(raw))
    for fancy, plain in (("\u2013", "-"), ("\u2014", "-"), ("\u201c", '"'), ("\u201d", '"')):
        text = text.replace(fancy, plain)
    return " ".join(text.upper().split())


# ---- The whole table --------------------------------------------------------


def clean_delays(
    raw: pd.DataFrame, known_codes: set[str], years: list[int]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean the raw delay rows. Returns (tidy_table, cleaning_report).

    Rows are DROPPED only when they cannot be used at all: no usable date,
    time, station or delay length, outside the years asked for, or an exact
    copy of another row. Everything else is kept and either FIXED (the value
    is rewritten) or FLAGGED (kept as it is, with a column the SQL can filter
    on).

    Zero-minute entries are kept. They are incidents that were logged but did
    not hold a train (about two rows in three). They add nothing to delay
    minutes, so totals are unaffected, but they would drag every average down
    and inflate every count. So the SQL counts a "delay" only when
    min_delay > 0 and reports zero-minute rows separately as incidents.

    The report has one row per rule: how many rows it touched, how many delay
    minutes those rows carry, and why the rule exists.
    """
    report = []
    df = standardize_columns(raw)
    _note(report, "Rows in the raw files", "start", len(df), None, "")

    # The Excel files give "2024-01-01 00:00:00" and the CSV gives "2025-01-01".
    # Left to guess, pandas learns the format from the first row and turns
    # every row in the other format into a missing date. Keeping the first ten
    # characters lets one explicit format parse both.
    df["date"] = pd.to_datetime(
        df["date"].str.slice(0, 10), format="%Y-%m-%d", errors="coerce"
    )
    df["time"] = df["time"].map(parse_time)
    df["min_delay"] = pd.to_numeric(df["min_delay"], errors="coerce")
    df["min_gap"] = pd.to_numeric(df["min_gap"], errors="coerce")
    df["station_raw"] = df["station_raw"].str.strip()

    # ---- Dropped ------------------------------------------------------------
    df = _drop(
        df,
        df["date"].isna() | df["time"].isna(),
        report,
        "Date or time missing or impossible",
        "Cannot be placed on a day or in an hour",
    )
    df = _drop(
        df,
        ~df["date"].dt.year.isin(years),
        report,
        f"Outside the years analysed ({', '.join(str(y) for y in years)})",
        "Only complete calendar years are compared",
    )
    df = _drop(
        df,
        df["min_delay"].isna() | (df["min_delay"] < 0),
        report,
        "Delay minutes missing or negative",
        "No usable delay length",
    )
    df = _drop(
        df,
        df["station_raw"].isna() | (df["station_raw"] == ""),
        report,
        "Station missing",
        "Cannot be placed on the map",
    )
    df = _drop(
        df,
        df.duplicated(keep="first"),
        report,
        "Exact duplicate of another row",
        "Every column identical: the same incident logged twice",
    )

    # ---- Fixed --------------------------------------------------------------
    day_from_date = df["date"].dt.day_name()
    wrong_day = day_from_date != df["day_of_week"].str.strip().str.title()
    _note(
        report,
        "Day of week did not match the date",
        "fixed",
        wrong_day.sum(),
        df.loc[wrong_day, "min_delay"].sum(),
        "Day name recomputed from the date",
    )
    df["day_of_week"] = day_from_date

    tidy_name = df["station_raw"].map(tidy_station_name)
    repaired = tidy_name != df["station_raw"].str.upper()
    _note(
        report,
        "Station name cut off, misspaced or carrying a note",
        "fixed",
        repaired.sum(),
        df.loc[repaired, "min_delay"].sum(),
        "Text repaired, e.g. 'FINCH STATION - PLATFORM 2' to 'FINCH STATION'",
    )
    df["station"] = tidy_name.replace(STATION_ALIASES)
    renamed = df["station"] != tidy_name
    _note(
        report,
        "Old or alternative station name",
        "fixed",
        renamed.sum(),
        df.loc[renamed, "min_delay"].sum(),
        "Mapped to the current name, e.g. 'DUNDAS STATION' to 'TMU STATION'",
    )

    df["line"] = df["line_raw"].map(clean_line)
    relabelled = (df["line"] != OTHER_LINE) & (df["line"] != df["line_raw"])
    _note(
        report,
        "Line label was an older spelling of a subway line",
        "fixed",
        relabelled.sum(),
        df.loc[relabelled, "min_delay"].sum(),
        "'YUS' rewritten as 'YU'",
    )
    df["code"] = df["code"].map(clean_code)

    # ---- Flagged ------------------------------------------------------------
    df["is_station"] = df["station"].map(is_single_station)
    _note(
        report,
        "Location is not a single station (yard, stretch of track, whole line)",
        "flagged",
        (~df["is_station"]).sum(),
        df.loc[~df["is_station"], "min_delay"].sum(),
        "Kept with is_station = FALSE; left out of station rankings only",
    )
    other_line = df["line"] == OTHER_LINE
    _note(
        report,
        "Line is blank, covers two lines, or is not a subway line",
        "flagged",
        other_line.sum(),
        df.loc[other_line, "min_delay"].sum(),
        "Kept with line = 'OTHER'",
    )
    unknown_code = ~df["code"].isin(known_codes)
    _note(
        report,
        "Delay code is not in either code lookup",
        "flagged",
        unknown_code.sum(),
        df.loc[unknown_code, "min_delay"].sum(),
        "Kept; shown as 'UNKNOWN CODE' when joined to the lookup",
    )
    zero = df["min_delay"] == 0
    _note(
        report,
        "Zero-minute entry (incident logged, no train held)",
        "flagged",
        zero.sum(),
        0,
        "Kept; counted as an incident, never as a delay",
    )

    # ---- Final shape --------------------------------------------------------
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["day_number"] = df["date"].dt.day_of_week + 1  # 1 = Monday ... 7 = Sunday
    df["hour"] = df["time"].str.slice(0, 2).astype(int)
    df["date"] = df["date"].dt.date
    for column in ("min_delay", "min_gap"):
        df[column] = df[column].astype("Int64")

    tidy = df[
        [
            "date", "year", "month", "day_of_week", "day_number", "time", "hour",
            "station", "is_station", "line", "code", "min_delay", "min_gap",
            "bound", "vehicle", "station_raw", "line_raw",
        ]
    ].sort_values(["date", "time"], kind="stable").reset_index(drop=True)
    _note(report, "Rows in the clean table", "end", len(tidy), tidy["min_delay"].sum(), "")
    # Int64 (capital I) is pandas' whole-number type that allows a blank
    return tidy, pd.DataFrame(report).astype({"delay_minutes": "Int64"})


def _drop(df, mask, report, step, why):
    """Remove the rows where `mask` is True and add a line to the report."""
    _note(report, step, "dropped", mask.sum(), df.loc[mask, "min_delay"].sum(), why)
    return df[~mask].copy()


def _note(report, step, action, rows, delay_minutes, why):
    report.append(
        {
            "step": step,
            "action": action,
            "rows": int(rows),
            "delay_minutes": None if delay_minutes is None else int(delay_minutes),
            "note": why,
        }
    )


def format_report(report: pd.DataFrame) -> str:
    """The cleaning report as plain text, for printing after a build."""
    lines = [f"{'action':<8} {'rows':>7} {'delay min':>10}  step"]
    for row in report.itertuples():
        minutes = "" if pd.isna(row.delay_minutes) else f"{int(row.delay_minutes):,}"
        lines.append(f"{row.action:<8} {row.rows:>7,} {minutes:>10}  {row.step}")
    return "\n".join(lines)
