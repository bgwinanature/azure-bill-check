# How a filter doubled an Azure cost increase

A weekly comparison for one virtual machine scale set in Microsoft's public Azure billing data shows **$2.66 more** usage in its second week. Add one seemingly harmless filter, `BilledCost >= 0`, and the increase becomes **$5.33**.

The filter removed the negative half of the internal cost transfers while retaining the positive half. It counted the same amount twice.

## Try it with four rows

[Open the fictional CSV](examples/transfer.csv) in the browser. This is a small exercise with one VM, one day on each side of June 8 and one internal transfer. `ExampleTeam` is an invented label for this exercise. The columns are a subset of an export.

| Day in June | Why this line appears | Platform | Apps | Both teams |
| --- | --- | ---: | ---: | ---: |
| 7 | Original usage | $9 | | $9 |
| 9 | Original usage | $6 | | $6 |
| 9 | Transfer out | −$6 | | −$6 |
| 9 | Transfer in | | $6 | $6 |

Ask the reviewer which team carries the charge on June 9 and whether the combined amount rose or fell.

1. Add the three lines for June 9. Platform ends at $0 and Apps takes $6. Together they went from $9 to $6, a **$3 decrease**.
2. Hide the negative line. The report now shows $12 for June 9 and a **$3 increase**. A single filter reversed the direction.
3. For the underlying usage, keep only lines with a blank `x_CostAllocationRuleName`. The daily amounts are $9 and $6 again. This view cannot tell you which team picked up the charge.

To check the arithmetic from the repository root, run both commands and paste the fictional ID from the CSV at each hidden prompt. The first counts four rows. The second counts two.

```sh
python3 bill_check.py --change 2026-06-08 --days 1 examples/transfer.csv
python3 bill_check.py --change 2026-06-08 --days 1 --exclude-allocations examples/transfer.csv
```

Both comparisons report −$3. The first needs both sides of the transfer to balance. Remove just one side in a copy and compare again. The tool can detect missing days, but a day with one surviving row can still be incomplete. See [Microsoft’s explanation of allocation entries](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/allocate-costs#view-cost-allocation-in-the-downloaded-usage-details-and-in-exports-csv-files).

## See it in the rows

This example uses Microsoft's [Enterprise Agreement FOCUS 1.0 sample](https://github.com/microsoft/finops-toolkit/blob/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv). Choose the full resource ID in data row 20, excluding the header. Keep daily USD usage records with an empty `ChargeClass`. Compare June 1–7 with June 9–15, 2024, in UTC. June 8 is an arbitrary dividing date for this exercise. The export gives no evidence that the scale set was resized.

| Rows in this example | Count | June 1–7 | June 9–15 |
| --- | ---: | ---: | ---: |
| No allocation rule | 219 | $52.62 | $55.28 |
| Negative, with a rule | 175 | −$52.62 | −$55.28 |
| Positive, with a rule | 175 | $52.62 | $55.28 |
| **Signed sum** | **569** | **$52.62** | **$55.28** |

Both sides of the allocations are present for this resource and scope. Removing both leaves the original usage. Removing only the negatives produces $105.24 and $110.57. The unrounded increases are $2.664471961440389 and $5.328943922880778. Sum first and round for display.

## Choose the question first

- **Which team bears the cost?** Retain signed amounts in the relevant allocation scope, including the transfer out and the transfer in. Group by the owning scope you actually want to examine.
- **How did the underlying usage charges change?** For Azure FOCUS data, filter on a blank [`x_CostAllocationRuleName`](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-focus). Keep the signs on the remaining rows. Check that every required day is still represented.
- **Does the entire invoice reconcile?** Check the complete billing scope and all applicable charge types against the invoice. This exercise covers one resource and usage only. Microsoft explains how [allocation rules affect reporting](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/allocate-costs).

A narrower export could contain just one side of a transfer. Other negative entries may have no allocation rule. A missing column leaves the allocation status unknown. The exact doubling here belongs to this example.

## Reproduce the result locally

1. Download the [pinned public CSV](https://media.githubusercontent.com/media/microsoft/finops-toolkit/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv) outside the repository. The file is 204,354,862 bytes. Save it as `EA-Cost-FOCUS_1.0.csv`.
2. From the project directory, run the following command with the actual local path.

```sh
python3 replay_toolkit.py /path/to/EA-Cost-FOCUS_1.0.csv
```

[The replay script](replay_toolkit.py) checks the SHA-256 from the public Git LFS record. It accepts only that file, performs an independent decimal sum, then checks both comparison modes against the result. It uses the Python standard library and prints no resource ID. It does not download anything.

## A second check across 578 resources

Does the filter matter beyond one scale set? In this public sample, dropping negative entries doubled the reported weekly total for the group with internal allocations. The group without allocation rows had no change from filtering. This is a reporting test. It says nothing about how often the error occurs, what an actual customer owes or what a team could save.

![Microsoft’s public example, June 9–15. For 406 resources with allocation entries, signed usage was $2,154.59. Removing 14,887 negative entries raised the reported amount to $4,309.18.](allocation.png)

| Group and treatment | June 1–7, 2024 | June 9–15, 2024 |
| --- | ---: | ---: |
| 406 IDs with allocation rows, signed usage | $2,153.02 | $2,154.59 |
| Same IDs, remove every row with an allocation rule | $2,153.02 | $2,154.59 |
| Same IDs, drop only negative rows | $4,306.05 | $4,309.18 |
| 172 IDs without allocation rows, any of these views | $11,172.84 | $11,173.93 |

These are weekly totals in USD. All sums use the original decimal amounts before rounding. This explains why doubling a displayed amount can differ by a cent.

**What the file shows.** On June 9–15 the first group has 45,940 usage rows. Removing 14,887 negative transfers leaves the positive transfers and the underlying usage. For these particular IDs, each group of transfers offsets fully within the selected scope. Of the 406, 393 have a nonzero total in at least one week. A partial export or a different allocation policy can give a different result.

**Selection.** Keep daily USD usage with a blank charge class and a resource ID starting with `/subscriptions/`. Match IDs without regard to case. Of 637 IDs in the two windows, 59 lack at least one day of underlying usage and are left out. Retain each ID with at least one row without a rule for every one of the 14 UTC dates. Group those 578 IDs by whether any usage row has a nonblank `x_CostAllocationRuleName`. June 8 is outside both windows.

**Try it.** Use the same checksum-verified public file linked above. This second script reports aggregate counts and exact values. It refuses other files and makes no network calls.

```sh
python3 allocation_study.py /path/to/EA-Cost-FOCUS_1.0.csv
```

If you maintain a billing report, try this as a regression check. A filter that changes the second week from $2,154.59 to $4,309.18 has lost one side of a transfer. Before changing your report, confirm whether it needs to show allocated team charges or original usage.

## Check an authorized export

Use the [ordinary comparison steps](README.md#check-a-real-change) with your own change date. Run the same command a second time with `--exclude-allocations` to remove rows with nonblank allocation rule names.

```sh
python3 bill_check.py --change 2026-06-08 --exclude-allocations /path/to/your-export.csv
```

The switch requires the field in every input file. If removing allocated rows leaves a missing day, the comparison stops. Check billing scope, export completeness and resource status before interpreting the difference. Keep the export and output private.
