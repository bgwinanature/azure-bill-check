# Which Azure FOCUS exports can I check?

[Azure Bill Check](README.md) is a local, open-source **reader** for daily Azure cost and usage CSV files. Pick one resource that kept its ID after a change. The Python tool compares the sum of `BilledCost` on either side of that date, skipping the change day. It needs no cloud credentials or network connection.

## Evidence by export version

| Microsoft export | What we tried | How far the check goes |
| --- | --- | --- |
| FOCUS 1.0 | [Microsoft's Enterprise Agreement example](ALLOCATION.md) with 96 columns | Both allocation settings matched independent fixed-point SQL totals for the 578 resources that had usage without an allocation rule on all 14 dates. The study left out 59 more that lacked at least one day of usage without an allocation rule. |
| FOCUS 1.0r2 | The same 96 header names with seconds added to UTC boundaries | Fictional rows exercise the timestamp change. We did not use a native 1.0r2 export. |
| FOCUS 1.2-preview | All 106 names in the [Microsoft v15 metadata](https://raw.githubusercontent.com/microsoft/finops-toolkit/4190b4c5167670c8aad016eac42e52ced3c62fe1/src/open-data/dataset-metadata/FocusCost_1.2-preview.json) with fictional values in the fields read by the tool | Header and parser check only. A real 1.2-preview export has yet to be tested. |

See the [Microsoft file schema and date formats](https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-focus). The comparison code in these checks matches [v1.2.0 of Azure Bill Check](https://github.com/bgwinanature/azure-bill-check/releases/tag/v1.2.0). Its release number is separate from the FOCUS schema version. The header replay below is available in the current source tree.

## Which columns change the result?

| Column | How it affects the review |
| --- | --- |
| `ResourceId` | Match a single full Azure resource ID beginning with `/subscriptions/`, ignoring case. |
| `ChargePeriodStart`, `ChargePeriodEnd` | Use one day from UTC midnight to the next. Require at least one qualifying row on each comparison day. |
| `ChargeCategory`, `ChargeClass` | Count `Usage` rows with a blank class. Skip corrections and other charge categories. |
| `BillingCurrency`, `BilledCost` | Require one currency and keep the sign of each amount. A recorded zero is different from an absent day. |
| `x_CostAllocationRuleName` | Optional Microsoft extension. Use `--exclude-allocations` to skip marked transfers. This option needs the column in every part. |

Choose every CSV part from one settled billing scope. Use UTF-8, uncompressed files and plain decimals with up to 18 whole and 24 fractional digits. Column order is flexible. A complete date range can still omit meters. A difference in resource usage charges can reflect workload, discounts or internal transfers. Check the actual invoice separately.

This utility consumes selected fields. It does not produce FOCUS billing data, validate full datasets, read Parquet files or certify conformance. The examples apply to the local Python utility. [FinOps Beacon](https://finopsbeacon.com/azure) publishes it and offers a separate hosted service that connects to Azure.

## Reproduce the header check without sharing a bill

1. Download the [current source](https://github.com/bgwinanature/azure-bill-check/archive/refs/heads/main.zip), extract it and open a terminal in the project directory. Review [the replay code](replay_headers.py).
2. Save the [1.0 metadata](https://raw.githubusercontent.com/microsoft/finops-toolkit/4190b4c5167670c8aad016eac42e52ced3c62fe1/src/open-data/dataset-metadata/FocusCost_1.0.json) and [1.2-preview metadata](https://raw.githubusercontent.com/microsoft/finops-toolkit/4190b4c5167670c8aad016eac42e52ced3c62fe1/src/open-data/dataset-metadata/FocusCost_1.2-preview.json) as raw files with their original names in a separate folder. Both are public JSON files from [Microsoft FinOps toolkit v15](https://github.com/microsoft/finops-toolkit/releases/tag/v15).
3. With Python 3.9 or later, adjust the two local paths and run the check.

```sh
python3 replay_headers.py /path/to/FocusCost_1.0.json /path/to/FocusCost_1.2-preview.json
```

The replay verifies both file hashes and writes temporary CSVs with the published headers. Unused fields are blank. Each run starts with $84 and $35 in fictional weekly charges. A $3 transfer out brings the first week down to $81. Excluding the transfer restores $84. A correction is skipped in both cases. Removing June 12 blocks the result. All three checks should report that the transfer, correction and missing day passed.

For the separate check with Microsoft's public billing rows, follow the [scale set example](ALLOCATION.md#reproduce-the-result-locally). Keep your own files, resource IDs and reports private.
