-- Question: How much train-delay time was logged, and what is a typical delay?
--
-- Returns one row of headline numbers for the tiles at the top of the dashboard.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- A "delay" is a row with min_delay > 0. Rows with min_delay = 0 are incidents
-- that were logged without holding a train, so they are counted on their own
-- and kept out of the average. The median is shown next to the average because
-- a few very long shutdowns pull the average up.

SELECT
    SUM(min_delay)                                         AS delay_minutes,
    COUNT(*) FILTER (WHERE min_delay > 0)                  AS delays,
    COUNT(*) FILTER (WHERE min_delay = 0)                  AS zero_minute_incidents,
    ROUND(AVG(min_delay) FILTER (WHERE min_delay > 0), 1)  AS avg_delay_minutes,
    MEDIAN(min_delay) FILTER (WHERE min_delay > 0)         AS median_delay_minutes,
    MAX(min_delay)                                         AS longest_delay_minutes
FROM delays
WHERE year = $year
  AND ($line = 'ALL' OR line = $line);
