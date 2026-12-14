# Why one week of Azure usage adds up to three different amounts

An Azure Machine Learning workspace in Microsoft's **public sample** has 2,357 usage rows for June 9–15, 2024. Adding the rows first gives **$37.99** when displayed to the nearest cent. Rounding each row before adding gives **$40.32** or **$33.60**, depending on the treatment of exact half cents.

This workspace had the largest absolute difference when we rounded each row with ties away from zero. It is an example chosen to show the effect. The file says nothing about actual customer invoices or the frequency of this problem in production.

## Where the $6.72 difference comes from

Exactly 672 of those rows landed halfway between two cents. Both rows in this table represent repeated charges in USD.

| Charge per row | Rows | Add first | Round each tie away from zero | Round each tie to even |
| --- | ---: | ---: | ---: | ---: |
| $0.005 | 336 | $1.68 | $3.36 | $0.00 |
| $0.025 | 336 | $8.40 | $10.08 | $6.72 |
| Half-cent rows only | 672 | $10.08 | $13.44 | $6.72 |
| Remaining rows | 1,685 | $27.91 | $26.88 | $26.88 |
| **All usage for this resource** | **2,357** | **$37.99** | **$40.32** | **$33.60** |

The nearest even cent to $0.025 at a tie is $0.02. Rounding that same tie away from zero gives $0.03. A one-cent difference across 672 entries explains the entire gap between the two row-level methods. The other 1,685 rows also lose precision when rounded early. Each column uses its own rule throughout, with subtotals displayed to cents.

[Try the two tie groups in an offline workbook](https://finopsbeacon.com/azure-cost-rounding#rounding-sheet). Change the yellow cells to try another charge, or enter zeroes in the unused rows. The workbook handles nonnegative amounts with up to three decimal places. Use the Python script below to replay the full-precision export.

## Does it matter across the sample?

We used the same [two-week coverage test](ALLOCATION.md#a-second-check-across-578-resources) as the allocation study. Filter to USD usage, a blank charge class and Azure IDs beginning with `/subscriptions/`. Compare IDs without regard to case. Of 637 IDs with usage in June 1–7 or 9–15, 578 have a daily charge without a transfer rule on all 14 dates. Exclude rows marked with `x_CostAllocationRuleName` before adding. The first week controls eligibility. All figures below refer to **June 9–15** only.

| Method on the same 19,760 rows | USD | Difference from adding first |
| --- | ---: | ---: |
| Round the combined total once | $13,328.52 | $0.00 |
| Round each row with ties away from zero | $13,332.43 | +$3.91 |
| Round each row with ties to even | $13,322.32 | −$6.20 |

The aggregate difference is small relative to the total. At the resource level, rounding each row with ties away from zero changed 242 of the 578 weekly totals by at least one cent. Twenty-two positive totals displayed as zero after this transformation. Aggregating separately rounded resource totals introduces a third place to lose precision. The table above sums original rows directly.

## Reproduce the comparison

Download the [public FOCUS 1.0 file](https://media.githubusercontent.com/media/microsoft/finops-toolkit/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv) outside the repository. The [code](rounding_study.py) accepts only that file by SHA-256. From the [current source tree](https://github.com/bgwinanature/azure-bill-check/archive/refs/heads/main.zip), run with Python 3.9 or later.

```sh
python3 rounding_study.py /path/to/EA-Cost-FOCUS_1.0.csv
```

The exercise uses base-ten decimals with 60 digits of working precision. An independent calculation in DuckDB using `DECIMAL(38,24)` returned the same totals and row counts. In this sample the selected rows are nonnegative. To reproduce the ties-to-even calculation independently, subtract $0.01 from the ordinary row-level half-up result whenever the original amount modulo $0.02 equals $0.005.

## What to check in a report

1. Confirm both reports cover the same dates, scope, currency, charge types and allocation rules.
2. In the source query, look for a rounding step or a conversion to two decimal places **before** aggregation. Formatting the final result as currency usually leaves the underlying values available for arithmetic.
3. Compare totals in a decimal-capable tool, keeping the original precision. Follow the agreed rounding policy at the point the report requires it. Check the invoice separately.

Microsoft documents [Azure cost rounding](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/understand-cost-mgt-data#cost-rounding), [Excel ROUND](https://support.microsoft.com/en-us/office/round-function-c018c5d8-40fb-4053-90b1-b3e7f61a213c) and [Power Query Number.Round](https://learn.microsoft.com/en-us/powerquery-m/number-round). This study simulates exact decimal rules. An application may parse a decimal into a binary number before rounding, which can move a value away from an exact tie. Excel has a [15-digit precision limit](https://support.microsoft.com/en-us/office/excel-specifications-and-limits-1672b34d-7043-467e-8e27-269d656771c3). Keep the original file intact.
