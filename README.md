# Azure Bill Check

Did a VM resize show up on the bill? Compare daily usage charges for one Azure resource before and after a change. This small Python tool reads local [FOCUS cost exports](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-focus). It needs no Azure credentials, account, network connection or packages.

![Fictional example. Seven days of usage charges total 84 USD before the resize and 35 USD after. The change day is excluded.](example.png)

**Already using Microsoft FinOps hubs?** [Run the KQL comparison in the Hub database](HUBS.md) or [try the standalone query](examples/finops-hubs-demo.kql). You can [check the connection using a fictional ID](HUBS.md#check-your-hub-connection-with-a-fictional-id) before entering a real one.

**Need to check several changes?** The [Python notebook for Microsoft Fabric](FABRIC.md) reads a list of change dates and an Azure FOCUS export from a default lakehouse. Try it first with the embedded exercise. In a [public example with 637 resources](FABRIC.md#what-happened-in-a-public-export), 19 fully covered second weeks totalled zero and nine other resources had no second-week usage rows. The notebook keeps those cases separate.

## Try it in a minute

Download the [source ZIP](https://github.com/bgwinanature/azure-bill-check/archive/refs/heads/main.zip), extract it and open a terminal in that folder. Inspect the single script before running it. Use Python 3.9 or later. On Windows, substitute `py` for `python3`.

```sh
python3 bill_check.py --example
```

The fictional resource had seven days at $12 per day and seven at $5. June 8 included both sizes, so the comparison leaves out its $9.50 charge. The second week cost $49 less. That difference could also reflect a lighter workload or different pricing. Check those explanations before attributing it to the resize.

## Check a real change

[Check the Azure export version](FOCUS.md) if you are choosing between FOCUS 1.0, 1.0r2 and 1.2-preview. The 1.2-preview test uses fictional rows and Microsoft's published column names.

1. Use one authorized, settled [Microsoft Cost Management FOCUS export](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports) in uncompressed UTF-8 CSV format. Keep it **outside this repository**. Choose all parts covering both periods with the same billing scope. Avoid overlapping snapshots. Check the export manifest for missing files.
2. Note the UTC date the change took effect and copy the full Azure resource ID from your own environment. Use a VM that retained its ID. The tool cannot compare resources replaced under a different ID.
3. Replace the date and file paths below. At the hidden terminal prompt, paste the ID. The example command compares June 1–7 with June 9–15. Use `--days 14` for two weeks on either side.

```sh
python3 bill_check.py --change 2026-06-08 /path/to/part1.csv /path/to/part2.csv
```

For a noninteractive terminal, pass `--resource-file /path/to/id.txt` with a local text file containing one ID. Your files stay on your computer. The script prints dates, amounts, a currency and row counts. Treat that output as confidential. Keep real exports, screenshots, resource IDs and reports out of issues and pull requests.

## Does the export include internal allocations?

[Try four rows in your browser](ALLOCATION.md#try-it-with-four-rows). See how hiding a transfer turns a $3 decrease into a $3 increase. All four rows are fictional.

The default comparison keeps signed usage. If the export includes `x_CostAllocationRuleName`, the report identifies marked rows. To inspect the underlying usage, add `--exclude-allocations`. This removes both signs of marked rows, requires the field in every input part and checks daily coverage again.

In [one public Microsoft sample](ALLOCATION.md), dropping only negative entries doubled a scale set’s apparent increase from $2.66 to $5.33. A [second check across 578 resources](ALLOCATION.md#a-second-check-across-578-resources) shows which weekly totals changed. A narrower scope can contain only one side of a transfer.

## Does a spreadsheet give a different total?

In Microsoft's public example, one week of usage on a machine learning workspace adds up to $37.99. Rounding each line to cents before summing gives $40.32 or $33.60, depending on the tie rule. [See the 672 charges that explain the difference and run the check](ROUNDING.md).

## Read the result

| Question | How the tool handles it |
| --- | --- |
| What is compared? | Sum of `BilledCost` in the original `BillingCurrency` for the same full `ResourceId`, matched without regard to case. The signed difference is after minus before. |
| What precision is supported? | Plain decimals with up to 18 whole and 24 fractional digits. Version 1.1.1 accepts the high-precision values in the Microsoft example. Older releases rejected rows with more than 18 fractional digits. |
| Which rows count? | `ChargeCategory` must be `Usage` and `ChargeClass` must be empty. The report counts skipped non-usage and correction rows for this resource across the input. By default, negative usage is included and flagged for review. |
| Which days count? | Each included period must run from UTC midnight inclusive in `ChargePeriodStart` to the following UTC midnight exclusive in `ChargePeriodEnd`. The change date stays out. Use a multiple of seven to balance weekdays. |
| What if a day has no row? | The comparison stops with exit code 2. A gap could be a legitimate shutdown or an incomplete export. A recorded zero counts. Inventing a zero can manufacture a decrease. |
| Can I combine exports? | Identical files and mixed currencies in the selected windows are rejected. Different files can still overlap or omit meters. Verify that each expected part appears once. |
| Is it an invoice total? | Only usage assigned to the selected ID is included. Separate disks, network services, purchases, commitment coverage, taxes, credits and corrections can change the total owed. Review the full invoice and any commitment allocation separately. |

Record the result with the [one-page Azure bill review worksheet (fillable PDF)](https://finopsbeacon.com/azure-bill-review.pdf). Save a local copy, identify the resource by an alias and name the person who will check the invoice. The form has no submission action. If a day is missing, leave the affected total and difference blank. For a VM that disappeared from the usage export, check its state, retained disks and billing detail before drawing a conclusion.

## Validation and scope

Run `python3 -m unittest -v`. The unit tests use invented data with seven required columns and an optional allocation marker. We checked both modes against independent fixed-point SQL totals for 578 IDs covering both weeks in Microsoft's [public FOCUS 1.0 example](https://github.com/microsoft/finops-toolkit/blob/e4fdcd8c03f7de127ecccc71f62a1659590ad7db/src/open-data/dataset-examples/EA-Cost-FOCUS_1.0.csv). This supports daily Azure FOCUS CSVs of that shape. It does not validate an entire FOCUS dataset or infer whether every meter is present.

## When several people own the review

[Try the sample VM review in FinOps Beacon](https://finopsbeacon.com/demo?finding=vm&funnel=azure&utm_source=github&utm_medium=referral&utm_campaign=assessment_202612&utm_content=bill_check#workspace) to see how a team can document a decision. It uses fictional data and needs no login. The [37-second walkthrough](https://finopsbeacon.com/azure-vm-resize?utm_source=github&utm_medium=referral&utm_campaign=assessment_202612&utm_content=walkthrough) follows a fictional resize through the invoice review. If you still need to find a candidate, use the [free inventory assessment](https://finopsbeacon.com/azure-cost-optimization-assessment?utm_source=github&utm_medium=referral&utm_campaign=assessment_202612&utm_content=bill_check).

FinOps Beacon publishes this independent MIT-licensed utility. The Python tool works locally and sends no usage or identifiers to FinOps Beacon. The separate paid workspace connects to Azure and processes data from subscriptions you authorize. [Review its access requirements](https://finopsbeacon.com/getting-started) before connecting.
