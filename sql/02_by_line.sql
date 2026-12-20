-- Question: How do the subway lines compare on train-delay minutes?
--
-- Returns one row per line, largest first.
-- Parameters: $year (a calendar year). There is no line parameter on purpose: the
-- point of this query is to compare the lines side by side.
--
-- line is 'YU' (Line 1 Yonge-University), 'BD' (Line 2 Bloor-Danforth),
-- 'SHP' (Line 4 Sheppard) or 'OTHER' (blank, two lines at once, or not a
-- subway line). Line 1 is also the longest and busiest line, so more minutes
-- does not by itself mean it is run worse.

SELECT
    line,
    SUM(min_delay)                                         AS delay_minutes,
    COUNT(*) FILTER (WHERE min_delay > 0)                  AS delays,
    ROUND(AVG(min_delay) FILTER (WHERE min_delay > 0), 1)  AS avg_delay_minutes,
    COUNT(*) FILTER (WHERE min_delay = 0)                  AS zero_minute_incidents
FROM delays
WHERE year = $year
GROUP BY line
ORDER BY delay_minutes DESC;
