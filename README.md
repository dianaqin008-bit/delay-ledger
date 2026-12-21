# Delay Ledger

A SQL-driven look at what TTC subway delays cost in minutes: the raw delay log is cleaned with pandas, loaded into DuckDB, analysed with plain SQL files, and shown in a Streamlit dashboard.

<!-- TODO(you): add a screenshot or GIF of the app here, and the live link once deployed. -->

## The question

Which subway lines, stations and hours lose the most time to delays, and what causes it? This is the everyday work of a data analyst: a messy operational log, a set of cleaning rules you can defend, SQL that answers one question per query, and a dashboard someone else can read. Swap "delay" for "claim", "trade break" or "support ticket" and it is the same job at an insurer, a bank or a fintech.

One caution on the word "cost". The data records **train-delay minutes**: how long train service was held. It does not record how many riders were on board, so nothing here is rider-minutes or dollars. Weighting by ridership is on the roadmap.

## Findings

- Most delays are short, and a few long ones carry a large share of the lost time. In 2025 the subway logged 9,092 delays of a minute or more, adding up to 70,755 minutes. The median delay was 5 minutes, but the 66 delays of an hour or more (0.7% of delays) made up 12.7% of the minutes.
- The biggest causes are about people, not equipment. The top five causes (a disorderly patron, two kinds of ill or injured customer, an unauthorized person at track level, and "security other") account for 23,558 minutes, a third of the year's total.
- A station ranking can turn on a single day. Eglinton tops 2025 with 2,836 minutes, but 807 of them came from one weather shutdown on February 16, 2025. Without that day it drops to 2,021 minutes, below Kipling, Kennedy and Wilson.
- How zero-minute entries are handled changes the averages. They are 64.6% of the 2025 log. Counting them would cut the mean delay from 7.8 minutes to about 2.8.

## Results from the first run (2026-12-20)

These are the numbers the pipeline produced on the files downloaded on 2026-12-20. They are raw outputs with their caveats, not conclusions.

**2025, all lines** (the most recent complete year):

- 25,680 log entries. 9,092 of them are delays of one minute or more, adding up to **70,755 train-delay minutes** (about 1,179 hours). The other 16,588 entries (64.6%) were logged with zero minutes.
- A typical delay is short: the median is 5 minutes and the mean is 7.8. The mean is higher because 66 delays of an hour or more (0.7% of delays) carry 8,959 minutes, 12.7% of the year's total.
- Compared with 2024 (74,266 minutes from 9,392 delays), 2025 has 4.7% fewer delay minutes and 3.2% fewer delays. Two years is a comparison, not a trend.
- By line: Line 1 Yonge-University 40,219 minutes (56.8%), Line 2 Bloor-Danforth 27,404 (38.7%), Line 4 Sheppard 3,115 (4.4%). Line 1 is also the longest and busiest line, and these figures are not adjusted for that.
- Stations with the most delay minutes: Eglinton 2,836, Kipling 2,284, Kennedy 2,241, Sheppard West 2,221, Wilson 2,187. Caveat: on 2025-02-16 a weather shutdown logged single delays of 807 minutes at Eglinton and 900 minutes at Sheppard West. Without that one day those two stations fall to 2,021 and 1,316 minutes, below Kipling, Kennedy and Wilson. In 2024 the top five were Kipling 2,228, Bloor 2,209, Eglinton 2,146, Kennedy 2,117 and Finch 2,072.
- Causes with the most delay minutes: disorderly patron 7,641 (10.8% of the year), injured or ill customer on train with medical aid refused 4,797 (6.8%), unauthorized person at track level 3,917 (5.5%), injured or ill customer on train transported 3,785 (5.3%), "security other" 3,418 (4.8%).
- By hour the delay started: the 05:00 hour has the most minutes (4,463), then 16:00 (4,302) and 06:00 (4,134). By day: Wednesday has the most (11,740) and Saturday the fewest (8,364).
- The worst single day was 2025-02-16 with 2,342 minutes, 3.3% of the year.

**Cleaning report** (2024 and 2025 together):

| Action | Rows | Delay minutes | Rule |
|---|---:|---:|---|
| start | 77,149 | | Rows in the two raw files |
| dropped | 0 | 0 | Date or time missing or impossible |
| dropped | 24,945 | 61,074 | Outside 2024 and 2025 (these are January to October 2026) |
| dropped | 0 | 0 | Delay minutes missing or negative |
| dropped | 0 | 0 | Station missing |
| dropped | 74 | 21 | Exact duplicate of another row |
| fixed | 0 | 0 | Day of week did not match the date |
| fixed | 1,374 | 3,988 | Station name cut off, misspaced or carrying a note |
| fixed | 3,960 | 9,417 | Old or alternative station name mapped to the current one |
| fixed | 11 | 18 | Line label "YUS" rewritten as "YU" |
| flagged | 2,669 | 5,515 | Location is not a single station (yard, stretch of track, whole line) |
| flagged | 875 | 74 | Line is blank, covers two lines, or is not a subway line |
| flagged | 10 | 14 | Delay code is not in either code lookup |
| flagged | 33,646 | 0 | Zero-minute entry |
| end | 52,130 | 145,021 | Rows in the clean table |

The four "dropped 0" and "fixed 0" lines are rules that found nothing in these two years. They stay in the pipeline and in the tests because the next file may not be as clean (the January to October 2026 rows include 63 with the wrong day name, all on one date).

## Run it

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app starts straight away from the small cleaned file kept in `data/processed/`. To rebuild everything from the City's files (about 5 MB of downloads, cached in `data/raw/`):

```bash
python -m delay_ledger.build             # download, clean, load DuckDB, export
python -m delay_ledger.build --refresh   # same, but download fresh copies
```

Run the tests:

```bash
pytest
```

**Tableau Public or Power BI.** The build also writes `data/processed/delays_clean.csv`: the cleaned table with the cause description joined on, one row per log entry. It is about 6.6 MB, so it is not kept in the repo, but you can load it into Tableau Public or Power BI to rebuild the dashboard there.

**Query it yourself.** After a build, `data/delay_ledger.duckdb` is a normal DuckDB database. Open it with the DuckDB command line or any SQL client and run the files in `sql/`, replacing `$year` and `$line` with values.

## How it works

| File | What it does |
|---|---|
| `delay_ledger/download.py` | Asks the open data portal which files exist and downloads the ones needed |
| `delay_ledger/clean.py` | The cleaning rules, and the report that counts what each rule touched |
| `delay_ledger/database.py` | Loads the tidy table into DuckDB and runs the `.sql` files |
| `delay_ledger/build.py` | Runs download, clean, load and export in order |
| `delay_ledger/charts.py` | Builds the Plotly charts |
| `sql/` | One question per file. The analysis lives here |
| `app.py` | The Streamlit page: filters, tiles, charts, and the SQL behind each chart |
| `tests/` | Cleaning rules on a labelled synthetic sample; every SQL file against a tiny table with hand-computed answers |

**The SQL.** Each file starts with a comment stating the question it answers.

| File | Question | SQL it shows |
|---|---|---|
| `00_summary.sql` | How much delay time, and what is a typical delay? | `COUNT(*) FILTER`, `MEDIAN` |
| `01_worst_stations.sql` | Which stations lose the most minutes? | `GROUP BY`, `ORDER BY`, `LIMIT` |
| `02_by_line.sql` | How do the lines compare? | `GROUP BY` |
| `03_by_hour_and_day.sql` | Which hours on which days? | Two-column `GROUP BY` |
| `04_top_causes.sql` | What causes the most minutes? | `LEFT JOIN` to the code lookup, `COALESCE` |
| `05_station_share_of_line.sql` | Each station's share of its line | CTEs, `SUM() OVER (PARTITION BY)`, `RANK()` |
| `06_monthly_running_total.sql` | How did each year build up? | Running total with `SUM() OVER (ORDER BY)` |
| `07_longest_delays.sql` | Which single delays were longest? | `LEFT JOIN`, `ORDER BY`, `LIMIT` |

**The cleaning.** The log is typed by hand, so the same station appears under many spellings, names are cut off at 22 characters, and the Line column sometimes holds a bus route. The rules, in the order they run:

1. Read every column as text, then parse dates, times and minutes explicitly. The 2024 Excel file and the 2025 CSV write dates differently, and letting pandas guess turned one whole file into missing dates until the format was pinned.
2. **Drop** a row only if it cannot be used: no usable date, time, station or delay length, outside the years analysed, or an exact copy of another row.
3. **Fix** what can be repaired: recompute the day name from the date; repair station text ("PIONEER VILLAGE STATIO", "FINCH STATION - PLATFORM 2"); map old station names to current ones (the log switches from "DUNDAS STATION" to "TMU STATION" in December 2025); rewrite the old line label "YUS" as "YU".
4. **Flag** what is kept as it is: locations that are not a single station (`is_station = FALSE`), lines that are not one subway line (`line = 'OTHER'`), unknown delay codes, and zero-minute entries.

**Zero-minute entries.** About two rows in three have a delay of zero: an incident was logged but no train was held. They are kept in the table. They add nothing to delay minutes, so totals are unaffected, but counting them as delays would nearly triple the count and pull the average delay from 7.8 minutes down to under 3. So every query counts a delay only when `min_delay > 0` and reports zero-minute rows separately.

**The code lookup.** Descriptions come from the portal's current lookup (140 codes) plus an older spreadsheet (72 more, including `PUTO`, which the current file spells `PUT0` with a zero). The current file stores every long dash as three garbled characters; `clean.py` reverses the encoding mistake.

**The cleaned table** (`delays`): `date`, `year`, `month`, `day_of_week`, `day_number` (1 = Monday), `time`, `hour`, `station`, `is_station`, `line` (YU, BD, SHP or OTHER), `code`, `min_delay`, `min_gap`, `bound`, `vehicle`, plus `station_raw` and `line_raw` holding the original text so every fix can be checked.

## Data

[TTC Subway Delay Data](https://open.toronto.ca/dataset/ttc-subway-delay-data/) from the City of Toronto Open Data portal, published by the Toronto Transit Commission and refreshed monthly. The portal's API is free and needs no key. The dataset was last refreshed on 2026-11-23 when this was built, with entries up to 2026-10-31.

| File on the portal | Used for | Format |
|---|---|---|
| `ttc-subway-delay-data-2024` | 2024 delays | Excel |
| `TTC Subway Delay Data since 2025.csv` | 2025 delays (also holds 2026 so far) | CSV |
| `Code Descriptions.csv` | Delay code lookup, current | CSV |
| `ttc-subway-delay-codes` | Delay code lookup, older | Excel |

Frequency: one row per logged incident, with the date and the time to the minute. The portal's readme describes `Min Delay` as the "delay (in minutes) to subway service" and `Min Gap` as the "time length (in minutes) between trains".

Licence: [Open Government Licence - Toronto](https://open.toronto.ca/open-data-licence/), as stated on the dataset. Contains information licensed under the Open Government Licence - Toronto.

## Limitations

- **Train-delay minutes are not rider-minutes.** A ten-minute delay at rush hour and one at 1 a.m. count the same here.
- **Lines are not compared like for like.** Line 1 has more stations, more trains and more riders than Line 4. More minutes does not by itself mean worse performance.
- **A few long shutdowns move the rankings.** In 2025 one day of weather put two stations into the top five. Read the longest-delays table before quoting a ranking.
- **Each delay is counted once, where and when it started.** Knock-on delays to the trains behind are not in the log. A delay that starts at 23:50 counts in the 23:00 hour of that calendar day.
- **Station cleaning is rule-based, not a lookup against an official station list.** One-off typos ("DUFFERIN STATON", "WISLON STATION") are left as they are and miss the station ranking. "SPADINA STATION" and "ST GEORGE STATION" do not say which line's platform. A stretch written with a dash ("UNION STATION - KING") is counted at the first station named.
- **Dropping exact duplicates is a judgement call.** Two identical rows could be two real incidents in the same minute. 74 rows carrying 21 minutes are affected.
- **2026 is left out** because it only runs to October. Change `YEARS` in `build.py` once the year is complete.
- Code descriptions are shown as the TTC published them, spelling included.

## Roadmap

- [x] Download script that discovers files through the portal's API
- [x] Cleaning rules with a counted report, and tests
- [x] Eight SQL queries, two with window functions
- [x] Streamlit dashboard with year and line filters, showing the SQL
- [x] Write the Findings section
- [ ] Deploy on Streamlit Community Cloud and link it above
- [ ] Rebuild one chart in Tableau Public or Power BI from `delays_clean.csv`
- [ ] Add bus and streetcar delays across several years (see the `TODO(you)` in `download.py`)
- [ ] Weight delays by ridership to estimate rider-minutes (see the `TODO(you)` in `app.py`). Note: the ridership tables on the portal are old. "TTC Ridership - Subway-Scarborough RT Station Usage" stops at 2017 and "TTC - Monthly Ridership" was last refreshed in 2017, so either use them as a rough weight and say so, or find newer station counts from the TTC
