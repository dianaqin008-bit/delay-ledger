"""The DuckDB side: store the tidy table and run the .sql files against it.

DuckDB is a database that lives in one file (or in memory) and needs no
server. The analysis itself is written as plain SQL in the `sql/` folder, one
question per file. This module only loads tables and runs those files, so the
SQL you show in an interview is exactly the SQL the dashboard runs.

Two tables:
    delays       one row per logged incident (see clean.py for the columns)
    delay_codes  one row per delay code: code, description, source
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = PROJECT_DIR / "sql"
DB_PATH = PROJECT_DIR / "data" / "delay_ledger.duckdb"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
CLEAN_PARQUET = PROCESSED_DIR / "delays_clean.parquet"  # small, kept in the repo
CLEAN_CSV = PROCESSED_DIR / "delays_clean.csv"  # for Tableau / Power BI, not kept
CODES_CSV = PROCESSED_DIR / "delay_codes.csv"
REPORT_CSV = PROCESSED_DIR / "cleaning_report.csv"


def load_tables(
    con: duckdb.DuckDBPyConnection, delays: pd.DataFrame, codes: pd.DataFrame
) -> None:
    """Create the `delays` and `delay_codes` tables from two DataFrames."""
    con.register("delays_frame", delays)
    con.register("codes_frame", codes)
    con.execute("CREATE OR REPLACE TABLE delays AS SELECT * FROM delays_frame")
    con.execute("CREATE OR REPLACE TABLE delay_codes AS SELECT * FROM codes_frame")
    con.unregister("delays_frame")
    con.unregister("codes_frame")


def write_database(
    delays: pd.DataFrame, codes: pd.DataFrame, db_path: Path = DB_PATH
) -> None:
    """Write both tables into a DuckDB database file, replacing old copies."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    load_tables(con, delays, codes)
    con.close()


def export_files(db_path: Path = DB_PATH) -> None:
    """Export the tables as files, using DuckDB's COPY statement.

    - a compressed Parquet copy of `delays`, small enough to keep in the repo
      so the dashboard starts without a download
    - a CSV copy with the code description joined on, for Tableau Public or
      Power BI (about 5 MB, so it is not kept in the repo)
    - the code lookup as CSV
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    con.execute(
        f"COPY delays TO '{CLEAN_PARQUET.as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
    )
    con.execute(
        f"""
        COPY (
            SELECT d.*, COALESCE(c.description, 'UNKNOWN CODE') AS code_description
            FROM delays AS d
            LEFT JOIN delay_codes AS c ON c.code = d.code
            ORDER BY d.date, d.time
        ) TO '{CLEAN_CSV.as_posix()}' (HEADER, DELIMITER ',')
        """
    )
    con.execute(f"COPY delay_codes TO '{CODES_CSV.as_posix()}' (HEADER, DELIMITER ',')")
    con.close()


def connect() -> duckdb.DuckDBPyConnection:
    """Open the database the dashboard reads from.

    If `python -m delay_ledger.build` has been run, this opens the database
    file it wrote. Otherwise it builds the same two tables in memory from the
    small files kept in `data/processed/`, so a fresh clone of the repo works
    without any download.
    """
    if DB_PATH.exists():
        return duckdb.connect(str(DB_PATH), read_only=True)

    con = duckdb.connect()  # in memory
    con.execute(
        f"CREATE TABLE delays AS SELECT * FROM read_parquet('{CLEAN_PARQUET.as_posix()}')"
    )
    con.execute(
        f"CREATE TABLE delay_codes AS SELECT * FROM read_csv('{CODES_CSV.as_posix()}')"
    )
    return con


def list_queries() -> list[str]:
    """Names of the .sql files, without the extension, in file order."""
    return sorted(path.stem for path in SQL_DIR.glob("*.sql"))


def read_sql(name: str) -> str:
    """The text of one query file, for example read_sql("01_worst_stations")."""
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


def run_query(con: duckdb.DuckDBPyConnection, name: str, **params) -> pd.DataFrame:
    """Run one .sql file and return the result as a DataFrame.

    The files use named parameters such as $year and $line. DuckDB fills them
    in safely (no string pasting), but it rejects a parameter the query does
    not mention, so only the ones that appear in the text are passed.
    """
    sql = read_sql(name)
    used = {key: value for key, value in params.items() if f"${key}" in sql}
    cursor = con.execute(sql, used)
    result = cursor.df()
    # SUM() of whole numbers comes back as DuckDB's 128-bit HUGEINT, which
    # pandas shows as a float (70755.0). Turn those columns back into integers.
    for column in cursor.description:
        if str(column[1]) == "HUGEINT":
            result[column[0]] = result[column[0]].astype("Int64")
    return result
