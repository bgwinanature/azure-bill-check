# Review Azure changes in a Microsoft Fabric notebook

[Download the standalone Python notebook](https://raw.githubusercontent.com/bgwinanature/azure-bill-check/main/azure-bill-check.ipynb) · [Inspect the cells](azure-bill-check.ipynb) · [Review the source](fabric_review.py)

One team resized a VM. Another sees no charge for several days. Which results can finance compare? Give each resource its own change date. This template checks the seven UTC dates before and after each change and shows which cases need investigation.

**Preview status.** Tested in local Jupyter with Microsoft's public Azure cost data and a local directory standing in for the default lakehouse. A run in a hosted Fabric workspace is still unverified. The notebook is independent of Microsoft and requires no FinOps Beacon account.

## Start with the embedded example

1. Save the link above as `azure-bill-check.ipynb`. Inspect the code before running it. Both code cells are included. There are no package downloads, network calls or file writes in the notebook logic.
2. Open the file in Jupyter with Python 3.12. Alternatively, in a Fabric workspace you are authorised to use, [import the notebook](https://learn.microsoft.com/en-us/fabric/data-engineering/how-to-use-notebook#import-existing-notebooks) and select [Python on the Home tab](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook#how-to-access-a-python-notebook). Running a Fabric session can consume capacity. Use a private workspace because Fabric can autosave your work.
3. Leave `source = "exercise"` and run all cells. This checks the calculation without reading a file or needing a lakehouse.

| Fictional item | UTC change | Before | After | Difference | Decision |
| --- | --- | ---: | ---: | ---: | --- |
| 1 | June 8 | USD 84 | USD 35 | USD −49 | Compare. A positive and a negative allocation offset each other. |
| 2 | June 8 | — | — | — | Hold. June 12 is missing. |
| 3 | June 9 | GBP 84 | GBP 0 | GBP −84 | Compare. Seven daily records explicitly report zero. |

A lower amount alone cannot establish what caused the change. In particular, item 3 still needs a check for other charges, workload changes, commitments and billing corrections.

## Use an existing default lakehouse

Use a new private working copy outside source control. Check that your organisation allows the data in that workspace. Notebook output can reveal costs and change dates. Keep the notebook, records, results and any filenames private.

1. Use one settled [Azure Cost Management FOCUS export](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports) in uncompressed UTF-8 CSV. Confirm that the export covers every requested date and all meters for the selected resources. Use only the exact files belonging to that export.
2. In the [default Fabric lakehouse](https://learn.microsoft.com/en-us/fabric/data-science/read-write-pandas), verify that approved files are available through `/lakehouse/default/Files`. Microsoft documents the [FinOps workspace and shortcuts](https://learn.microsoft.com/en-us/cloud-computing/finops/fabric/create-fabric-workspace-finops). This template reads ordinary CSV files in Files. Delta tables, parquet, compressed files and remote URLs are unsupported.
3. Prepare a protected two-column CSV in Files. Enter the full resource ID and the date the change took effect in UTC. Use 1–1,000 distinct IDs. These records are illustrative.

```csv
ResourceId,ChangeDate
/subscriptions/example/resourceGroups/demo/providers/Microsoft.Compute/virtualMachines/web,2026-06-08
/subscriptions/example/resourceGroups/demo/providers/Microsoft.Compute/virtualMachines/jobs,2026-06-09
```

4. In the last code cell, change these settings to your approved **relative** paths. List each part once. Keep IDs and credentials out of the code. Use simple folder names because the service may save the cell text.

```python
source = "lakehouse"
changes_file = "azure-bill-check/changes.csv"
export_parts = ["azure-bill-check/part1.csv", "azure-bill-check/part2.csv"]
exclude_allocations = False
```

5. Run all cells in order. Check that the output says **Selected export**. Item 1 means the first data record after the header, item 2 the next record, and so on. Outputs omit resource IDs. For validation, `reviews` contains one dictionary per record, with decimal amounts, or `None` for unavailable values. A stopped batch leaves `reviews` at `None`. Avoid using stale results after a failed or interrupted run.

## Interpret each result

- **Compare** requires a qualifying record for all 14 UTC dates. The comparison leaves out the effective day, keeps the sign and computes after minus before. The measure is `BilledCost` from `Usage` rows with an empty `ChargeClass`. No currencies are combined. Non-usage and corrected rows are counted across all dates for that resource.
- **Hold** suppresses both amounts and the difference. Look for missing dates, inconsistent currencies or invalid daily periods or amounts. Deallocation, a new resource ID and an incomplete export can all produce gaps.
- **Review stopped** means a batch-level prerequisite failed. Check the files, the exact change header, dates, access and duplication. Identical parts are rejected even after renaming. Different files with overlapping rows can still pass. Reconcile them to the export manifest first.
- **Internal allocations.** To exclude [marked transfers](ALLOCATION.md), set `exclude_allocations = True`. Both signs are removed. Every part needs `x_CostAllocationRuleName`, and dates are checked again after exclusion. A file with no marker column in the default mode gives unknown allocation status.
- **Scope.** This is a bounded review of one export on one Python node. Each part is read for a checksum and parsed once across all requested resources. Each resource must retain its full ID. Fourteen dates cannot prove that every meter has arrived. The final invoice can include fees, taxes, corrections and other resources.

## What happened in a public export

[Check the date coverage with SQL](COVERAGE.md). Forty of the 59 held cases had at least 14 usage rows. Several lines on one day can conceal a missing date.

We took the [Microsoft EA FOCUS 1.0 example](https://github.com/microsoft/finops-toolkit/blob/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv). For a hypothetical June 8, 2024 change, we selected the 637 Azure resource IDs with USD usage on at least one day during June 1–7 or June 9–15. The date is an analytical cut only. We have no evidence those resources actually changed that day.

| Check | Observation |
| --- | ---: |
| Resources with all 14 usage dates | 578 |
| Of those, second weeks totalling exactly zero | 19 |
| Resources held for missing dates | 59 |
| Of those, no qualifying second-week rows at all | 9 |

Counting every missing day as zero would show **31 decreases, 21 ties and 7 increases** among the 59 held cases. None of these comparisons meets the daily coverage rule. The cause of a gap is unknown.

Both modes produced the same classification in this sample. The 578 comparisons included 98,867 signed usage records by default, or 38,567 after removing marked allocations. A separate DuckDB calculation with fixed-point decimals agreed on the classifications, row counts and amounts for each resource in both modes.

To reproduce from the [source ZIP](https://github.com/bgwinanature/azure-bill-check/archive/refs/heads/main.zip), save the [public CSV](https://media.githubusercontent.com/media/microsoft/finops-toolkit/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv) outside the source directory. Run these commands from the extracted folder. The replay requires that exact public file, verifies its SHA-256 digest and prints only aggregate counts.

```sh
python3 -m unittest -q
python3 replay_fabric.py /path/to/EA-Cost-FOCUS_1.0.csv
```

The [builder](build_fabric.py) uses the same Python source as the single-resource CLI. Its output has no saved execution results. The tests verify byte-for-byte notebook reproduction, the three fictional outcomes and multi-file checks. The template needs IPython for display. The replay needs only Python's standard library.

## Take a finding to the team

Keep the evidence private. Use the [blank bill review PDF](https://finopsbeacon.com/azure-bill-review.pdf) to assign the next check. To see how the separate paid FinOps Beacon workspace handles ownership, [open a fictional case](https://finopsbeacon.com/demo?finding=vm&funnel=azure&utm_source=github&utm_medium=referral&utm_campaign=assessment_202612&utm_content=fabric_review#workspace). The sample needs no signup. No notebook data is transferred to the product.
