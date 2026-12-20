-- Question: Which single delays were the longest, and what caused them?
--
-- Returns the 10 longest delays, longest first.
-- Parameters: $year (a calendar year), $line ('ALL', 'YU', 'BD' or 'SHP').
--
-- Worth reading before trusting any total: a handful of shutdowns lasting
-- several hours can move a station or a cause up the rankings on their own.

SELECT
    d.date,
    d.time,
    d.station,
    d.line,
    d.min_delay                               AS delay_minutes,
    COALESCE(c.description, 'UNKNOWN CODE')   AS description
FROM delays AS d
LEFT JOIN delay_codes AS c
    ON c.code = d.code
WHERE d.year = $year
  AND ($line = 'ALL' OR d.line = $line)
ORDER BY d.min_delay DESC, d.date, d.time
LIMIT 10;
