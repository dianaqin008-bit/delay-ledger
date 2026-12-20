-- Question: Within each line, which stations account for the biggest share of
-- that line's delay minutes?
--
-- Returns the top 5 stations on each line with their share and rank.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- This is the window-function query. GROUP BY collapses rows, so it cannot
-- show a station's total next to its line's total. A window function can:
-- SUM(...) OVER (PARTITION BY line) adds up the line without collapsing the
-- station rows, and RANK() numbers the stations inside each line.
--
-- pct_of_line is a share of the minutes logged at single stations on that
-- line. Minutes logged at yards or stretches of track are not in the total.

WITH station_totals AS (
    SELECT
        line,
        station,
        SUM(min_delay) AS delay_minutes
    FROM delays
    WHERE year = $year
      AND ($line = 'ALL' OR line = $line)
      AND is_station
      AND line <> 'OTHER'
    GROUP BY line, station
),

ranked AS (
    SELECT
        line,
        station,
        delay_minutes,
        ROUND(100.0 * delay_minutes / SUM(delay_minutes) OVER (PARTITION BY line), 1)
            AS pct_of_line,
        RANK() OVER (PARTITION BY line ORDER BY delay_minutes DESC)
            AS rank_in_line
    FROM station_totals
)

SELECT line, rank_in_line, station, delay_minutes, pct_of_line
FROM ranked
WHERE rank_in_line <= 5
ORDER BY line, rank_in_line, station;
