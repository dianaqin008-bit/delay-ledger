-- Question: At which hours, on which days of the week, is the most time lost?
--
-- Returns one row per (day of week, hour of day) that has at least one entry.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- hour is the hour the delay started (0 to 23). day_number is 1 for Monday
-- through 7 for Sunday; it is only here so the days sort in calendar order
-- instead of alphabetically.

SELECT
    day_number,
    day_of_week,
    hour,
    SUM(min_delay)                         AS delay_minutes,
    COUNT(*) FILTER (WHERE min_delay > 0)  AS delays
FROM delays
WHERE year = $year
  AND ($line = 'ALL' OR line = $line)
GROUP BY day_number, day_of_week, hour
ORDER BY day_number, hour;
