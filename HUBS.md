# Check the week after an Azure change in FinOps hubs

A smaller VM appears to cost $49 less. Before reporting that difference, check that both weeks have seven days of usage. A single missing date can make the drop look larger.

The [read-only KQL query](finops-hubs.kql) uses the Microsoft FinOps toolkit’s **Hub** database. It returns one row for one Azure resource. You can run it where your billing data already lives. It creates no objects, exports no data and makes no requests to FinOps Beacon.

## Try it without a hub

Run the entire [standalone example](examples/finops-hubs-demo.kql) in a Kusto query editor you’re authorized to use. It generates fictional data. Leave the variables at their defaults, then change `omitDay` from `0` to `12` and run it again.

| Result | All dates present | June 12 missing |
| --- | ---: | ---: |
| Days before / after | 7 / 7 | 7 / 6 |
| Before | $84 | blank |
| After | $35 | blank |
| Difference | −$49 | blank |
| MissingDates | [] | ["2026-06-12"] |
| Status | Compare | Check missing days |

June 8 is the change day. Set `omitDay` to `8` and the comparison still returns −$49. The change day belongs on the invoice and stays outside both comparison windows.

## Check your Hub connection with a fictional ID

If you already have permission to query a **Hub** database, run [the entire query as published](https://github.com/bgwinanature/azure-bill-check/blob/v1.2.0/finops-hubs.kql) there without changing the example ID. It still reads the Hub cost view. Usual query charges and logging may apply.

With no matching data, expect one result row.

| Field | Expected result |
| --- | --- |
| Status | Check missing days |
| DaysBefore, DaysAfter, UsageRows | All zero |
| MissingDates | June 1–7 and June 9–15, 2026, in any order |
| Before, After, Difference | All blank |

The one row is a **report**, even when there are zero matching charges. A table with no output rows, a function error, or a partial query failure fails this check. Seeing the expected report confirms that the query ran against your Hub. A real comparison still needs a resource with usage on both sides of the change.

[Report compatibility with a hub release](https://github.com/bgwinanature/azure-bill-check/issues/1) if your policy allows. Share only the release, engine, output row count and whether the status matched. Keep IDs, logs, results and screenshots private.

## Use an existing hub

1. Select the **Hub** database in Azure Data Explorer or a Fabric eventhouse where you already have permission to query costs. Check that the [FinOps hubs data model](https://learn.microsoft.com/en-us/cloud-computing/finops/toolkit/hubs/data-model) includes `Costs_v1_2()`. A storage-only hub can use the [offline CSV route](README.md#check-a-real-change) with a separate FOCUS export.
2. Open [finops-hubs.kql](finops-hubs.kql). Enter the full Azure resource ID, effective UTC date and expected billing currency at the top. Keep each value inside its literal. Use cost data from a single, settled billing scope with no overlapping exports.
3. Run the whole query. Keep the text and result inside your approved workspace. Your query service may log the resource ID in its history and normal service charges may apply.
4. Read `Status` first. If you see **Compare**, check workload, rate, uptime and discount coverage before explaining the difference. Only compare the same underlying resource across the two periods. A VM recreated with the same name can reuse the ID.

### If the amounts are blank

- **Check missing days.** Look up the UTC dates in `MissingDates`. An absent row can mean a deallocation or incomplete data. Check the resource ID and ingestion status. A recorded zero counts as a day.
- **Check UTC periods.** Each selected usage row should run from midnight UTC up to the next midnight. Check `InvalidPeriods` before comparing daily charges.
- **Check currency or cost.** Check `InvalidAmounts` for a missing or unexpected currency and for missing or nonfinite amounts. Never add amounts in different currencies.

### What the comparison measures

The query sums signed `BilledCost` for `Usage` with an empty `ChargeClass`. It checks rows whose start times fall in the two UTC weeks, excluding the change day. It counts multiple meters on the same date once for coverage. Review `AllocationRows` and `NegativeRows` separately because a negative entry can also be an allocation. [See the effect of dropping transfers](ALLOCATION.md).

The difference is the second week minus the first. This is a usage comparison. It excludes corrections, tax, purchases and charges assigned to other resources. Fourteen populated dates cannot prove that every meter was reported or that ingestion is complete. The query cannot detect duplicate exports, missing start timestamps or offsets in a different billing scope.

## How this was checked

The query targets the toolkit’s [v15 Hub function](https://github.com/microsoft/finops-toolkit/blob/4190b4c5167670c8aad016eac42e52ced3c62fe1/src/templates/finops-hub/modules/Microsoft.FinOpsHubs/Analytics/scripts/HubSetup_v1_2.kql). Microsoft’s Kusto language analyzer (12.4.1) checked the relevant definitions from the [v15 setup scripts](https://github.com/microsoft/finops-toolkit/releases/tag/v15) and query in stages. We read the three table declarations in Ingestion, analyzed the `Services()` and `Costs_v1_2()` function bodies against those types, then checked the released query against the resulting 155-column view. The analyzer inferred a 14-column result with no diagnostics. We ran the comparison locally with [KustoLoco](https://www.nuget.org/packages/KustoLoco.Core/1.4.9), replacing the function call with in-memory rows. Live Hub execution remains unverified.

All 16 demo variations and 29 additional cases passed. The additional cases include an empty table, an unrelated resource and usage on the change day alone. Each of those three returned the single missing-days report shown above. For the [pinned public toolkit example](ALLOCATION.md#reproduce-the-result-locally), we grouped 135,108 rows into 637 inputs by resource, substituted a fictional identifier for each and used June 8, 2024 as a test cutoff. Of those inputs, 578 returned both weekly totals and 59 reported missing dates. We checked them against independent fixed-point SQL sums and a calendar. The maximum absolute amount difference was below $0.00000001. The hub uses real numbers, so retain original source decimals for invoice reconciliation.

[Download a fillable review sheet](https://finopsbeacon.com/azure-bill-review.pdf) to record the outcome locally. For a team handoff, [see a fictional case in FinOps Beacon](https://finopsbeacon.com/demo?finding=vm&funnel=azure&utm_source=github&utm_medium=referral&utm_campaign=assessment_202612&utm_content=bill_check#workspace). FinOps Beacon publishes this independent MIT-licensed tool and offers a separate paid workspace. The query needs no Beacon account.
