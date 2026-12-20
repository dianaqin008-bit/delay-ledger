-- Question: How did train-delay minutes build up through each year, and is
-- one year running ahead of the other?
--
-- Returns one row per (year, month) with that month's minutes and the running
-- total since January of the same year.
-- Parameters: $line ('ALL', 'YU', 'BD' or 'SHP'). There is no year parameter on
-- purpose: the chart draws every year so they can be compared.
--
-- The second window-function query. SUM(...) OVER (PARTITION BY year ORDER BY
-- month) restarts at each year and adds the months up in order.

WITH monthly AS (
    SELECT
        year,
        month,
        SUM(min_delay) AS delay_minutes
    FROM delays
    WHERE ($line = 'ALL' OR line = $line)
    GROUP BY year, month
)

SELECT
    year,
    month,
    delay_minutes,
    SUM(delay_minutes) OVER (PARTITION BY year ORDER BY month) AS running_total
FROM monthly
ORDER BY year, month;
