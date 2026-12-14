-- For the pinned Microsoft EA FOCUS 1.0 sample in COVERAGE.md only (DuckDB).
-- It contains daily UTC periods. The June 8 change is hypothetical.
WITH usage_rows AS (
    SELECT lower(trim(ResourceId)) AS resource_key,
           CAST(left(ChargePeriodStart, 10) AS DATE) - DATE '2024-06-08' AS offset_days,
           CAST(BilledCost AS DECIMAL(38, 24)) AS amount
    FROM read_csv('EA-Cost-FOCUS_1.0.csv', header = true, all_varchar = true)
    WHERE ChargeCategory = 'Usage'
      AND coalesce(trim(ChargeClass), '') = ''
      AND BillingCurrency = 'USD'
      AND lower(trim(ResourceId)) LIKE '/subscriptions/%'
),
weeks AS (
    SELECT resource_key,
           count(*) AS usage_rows,
           count(DISTINCT offset_days) AS covered_days,
           sum(amount) FILTER (WHERE offset_days < 0) AS first_week,
           sum(amount) FILTER (WHERE offset_days > 0) AS second_week
    FROM usage_rows
    WHERE abs(offset_days) BETWEEN 1 AND 7
    GROUP BY resource_key
),
comparisons AS (
    SELECT *,
           CASE WHEN covered_days = 14 THEN second_week - first_week END AS difference,
           -- For demonstration only. This accepts partial weeks and fills absent weeks with zero.
           coalesce(second_week, 0) - coalesce(first_week, 0) AS naive_difference
    FROM weeks
)
SELECT count(*) AS resources,
       count(difference) AS ready,
       count(*) FILTER (WHERE covered_days < 14) AS on_hold,
       count(*) FILTER (WHERE covered_days < 14 AND usage_rows >= 14) AS row_count_trap,
       count(*) FILTER (WHERE coalesce(second_week, 0) = 0) AS naive_zero,
       count(*) FILTER (WHERE covered_days = 14 AND second_week = 0) AS confirmed_zero_total,
       count(*) FILTER (WHERE covered_days < 14 AND second_week = 0) AS partial_zero_total,
       count(*) FILTER (WHERE second_week IS NULL) AS no_second_week,
       count(*) FILTER (WHERE covered_days < 14 AND naive_difference < 0) AS unchecked_decreases,
       count(*) FILTER (WHERE covered_days < 14 AND naive_difference = 0) AS unchecked_ties,
       count(*) FILTER (WHERE covered_days < 14 AND naive_difference > 0) AS unchecked_increases
FROM comparisons;
