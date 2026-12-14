# Fourteen rows can hide a missing day in an Azure cost report

Forty resources in Microsoft's public billing example have at least 14 usage rows and **fewer than 14 dates** in a two-week comparison. A report that uses `COUNT(*) >= 14` as its coverage test would let all 40 through.

The problem is the grain of the data. One VM can have several charge lines on the same date. The second line on Tuesday tells us nothing about Wednesday.

[Run the complete DuckDB query](coverage.sql) · [Try the Python notebook](FABRIC.md) · [See the allocation example](ALLOCATION.md)

## Three different ways to display a zero

We used the [Microsoft Enterprise Agreement FOCUS 1.0 sample](https://github.com/microsoft/finops-toolkit/blob/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv). We compared June 1–7 with June 9–15, 2024, leaving June 8 out to simulate a change day. All 637 resource IDs had at least one qualifying usage row in those windows. We did not observe or infer a change to any resource.

A query that calls `COALESCE(second_week, 0)` on every grouped result would show **29 second weeks at zero**. Here is what those 29 rows mean.

| What the export contains | Resources | What to show |
| --- | ---: | --- |
| A record for all 14 dates and a second-week sum of zero | 19 | Show the signed usage total of $0. |
| A second-week sum of zero, with at least one missing date in the comparison | 1 | Hold the comparison and inspect the dates. |
| No qualifying second-week records | 9 | Keep the amount unknown until the gap is explained. |

Removing `COALESCE` restores the distinction for the nine empty weeks. It does nothing for the partial comparison. An aggregate over six days can be a perfectly valid number for the wrong period.

## Count dates in the expected windows

For this sample, `offset_days` is the usage start date minus June 8. We first restrict the population to exactly 14 possible dates. Then we use a distinct count within each resource.

```sql
SELECT resource_key,
       count(DISTINCT offset_days) AS covered_days,
       CASE WHEN count(DISTINCT offset_days) = 14
            THEN sum(amount) FILTER (WHERE offset_days > 0)
               - sum(amount) FILTER (WHERE offset_days < 0)
       END AS difference
FROM usage_rows
WHERE abs(offset_days) BETWEEN 1 AND 7
GROUP BY resource_key;
```

The [filtered aggregates](https://duckdb.org/docs/2.0/sql/query_syntax/filter) select the two weeks separately. DuckDB's [aggregate rules](https://duckdb.org/docs/2.0/sql/functions/aggregates) explain why an empty sum stays null. With the date check, 578 differences are available and 59 remain null. Treating missing days as zero instead would give those 59 cases 31 apparent decreases, 21 ties and 7 increases.

For a resource missing from **both** windows, the query has no group at all. Use an independent list of expected IDs as the starting point. Left join the grouped results and keep an unmatched ID on hold. The [notebook](FABRIC.md) starts with the review list for this reason.

Even perfect date coverage cannot establish meter completeness. A VM can be deallocated, a scope can change or an export can be incomplete. Check the export manifest, power state, other resource IDs and commitment coverage before assigning a cause or reporting a saving.

## Reproduce the 11 counts

1. Download the [pinned sample CSV](https://media.githubusercontent.com/media/microsoft/finops-toolkit/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv) to a working directory. Verify its SHA-256 digest, `9b192e205da384caecb627e8a4281a0229195d96a8be24bce66057b25c6a8603`.
2. In the same directory, save [coverage.sql](coverage.sql) and review the read-only query. Run it in DuckDB with `.read coverage.sql`. The query reads the local CSV and returns one summary row. It does not download or upload data.
3. Compare the results with this row, shown in column order.

```text
resources  ready  on_hold  row_count_trap  naive_zero  confirmed_zero_total
637        578    59       40              29          19

partial_zero_total  no_second_week  unchecked_decreases  unchecked_ties  unchecked_increases
1                   9               31                   21              7
```

We used DuckDB 2.0.1 and independently checked all 11 counts with Python decimal arithmetic. The SQL assumes the exact sample's daily UTC periods, USD, a nonempty Azure resource ID starting with `/subscriptions/`, signed `BilledCost` amounts and uncorrected `Usage` rows. It includes marked allocations. [The separate replay](replay_fabric.py) also checks results after excluding them. A production export needs its own date, precision and currency checks.

Published by [FinOps Beacon](https://finopsbeacon.com/azure-bill-check#fabric). The source and exercise are free under the MIT licence. No customer data was used.
