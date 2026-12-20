-- Question: Which stations lose the most train-delay minutes?
--
-- Returns the 15 stations with the most delay minutes, largest first.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- is_station keeps only rows logged at a single station. Yards, stretches of
-- track ("UNION STATION TO KING") and line-wide notices are left out here, but
-- they still count in every other query.

SELECT
    station,
    SUM(min_delay)                                         AS delay_minutes,
    COUNT(*) FILTER (WHERE min_delay > 0)                  AS delays,
    ROUND(AVG(min_delay) FILTER (WHERE min_delay > 0), 1)  AS avg_delay_minutes
FROM delays
WHERE year = $year
  AND ($line = 'ALL' OR line = $line)
  AND is_station
GROUP BY station
ORDER BY delay_minutes DESC, station
LIMIT 15;
