-- Question: What causes the most train-delay minutes?
--
-- Returns the 12 delay codes with the most delay minutes, largest first.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- The delays table only holds a short code such as 'MUPAA'. The description
-- lives in delay_codes, so the two are joined on code. It is a LEFT JOIN so
-- that a delay whose code is missing from the lookup is still counted, under
-- 'UNKNOWN CODE'. An inner join would silently drop those rows.

SELECT
    d.code,
    COALESCE(c.description, 'UNKNOWN CODE')                  AS description,
    SUM(d.min_delay)                                         AS delay_minutes,
    COUNT(*) FILTER (WHERE d.min_delay > 0)                  AS delays,
    ROUND(AVG(d.min_delay) FILTER (WHERE d.min_delay > 0), 1) AS avg_delay_minutes
FROM delays AS d
LEFT JOIN delay_codes AS c
    ON c.code = d.code
WHERE d.year = $year
  AND ($line = 'ALL' OR d.line = $line)
GROUP BY d.code, c.description
ORDER BY delay_minutes DESC, d.code
LIMIT 12;
