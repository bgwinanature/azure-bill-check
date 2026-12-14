"""Produce the standalone Fabric notebook on stdout from reviewed local modules."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "azure-bill-check.ipynb"


def library():
    cli = (HERE / "bill_check.py").read_text(encoding="utf-8")
    adapter = (HERE / "fabric_review.py").read_text(encoding="utf-8")
    shared = cli[cli.index("REQUIRED = "):cli.index("def report(")]
    shared = "\n".join(line for line in shared.splitlines() if not line.startswith("EXAMPLE"))
    return """from __future__ import annotations
import csv
import hashlib
import html
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path

""" + shared + "\n" + adapter[adapter.index("DEFAULT_FILES = "):]


def cell(kind, name, source, folded=False):
    meta = {"jupyter": {"source_hidden": True}} if folded else {}
    value = dict(cell_type=kind, id=name, metadata=meta, source=source.strip().splitlines(keepends=True))
    if kind == "code":
        value.update(outputs=[], execution_count=None)
    return value


def notebook():
    cells = [
        cell("markdown", "intro", """# Azure Bill Check for Microsoft Fabric

**Which changes have enough usage data for a comparison?** Review one row per Azure resource, with seven whole UTC days before and after its change. Leave the day of the change out.

Run all cells as supplied to see three **fictional** cases. No lakehouse is needed for the exercise. In Fabric, use an authorised workspace and the Python kernel. Running a session can consume capacity. The notebook makes no HTTP requests and writes no files. Your notebook service may save code, outputs and history.

The first code cell contains the complete review logic. Inspect it before using real data. The next code cell contains the settings and runs the review."""),
        cell("code", "library", library(), folded=True),
        cell("markdown", "inputs", """## Choose a source

* **exercise** uses invented amounts. Item 1 changes from USD 84 to 35. Item 2 lacks June 12, so its amounts stay blank. Item 3 has seven recorded zeroes and can be compared in GBP.
* **lakehouse** reads the default lakehouse's `Files` area. Place a protected `changes.csv` there with the header `ResourceId,ChangeDate` and one full ID and YYYY-MM-DD date per record. Supply the relative paths to all parts of one settled Azure FOCUS export, uncompressed UTF-8 CSV. Keep IDs out of the notebook. The first record after the header is item 1.

Check [the setup and limitations](https://github.com/bgwinanature/azure-bill-check/blob/main/FABRIC.md) before switching. Use a private copy. Review permissions, file coverage and possible overlapping parts. To refresh, run **both** cells in order."""),
        cell("code", "run", '''# Change only these settings. Use forward slashes relative to Files.
source = "exercise"                       # "exercise" or "lakehouse"
changes_file = "azure-bill-check/changes.csv"
export_parts = ["azure-bill-check/part1.csv"]
exclude_allocations = False               # True requires x_CostAllocationRuleName in every part

from IPython.display import HTML, display
reviews = None
try:
    if type(exclude_allocations) is not bool:
        raise Incomplete("Choose True or False for excluding allocations.")
    if source == "exercise":
        reviews = exercise(exclude_allocations)
    elif source == "lakehouse":
        reviews = lakehouse(changes_file, export_parts, exclude_allocations=exclude_allocations)
    else:
        raise Incomplete("Select exercise or lakehouse.")
except Incomplete as exc:
    print("Review stopped. No current results.", str(exc))
else:
    display(HTML(table(reviews, source == "exercise", exclude_allocations)))'''),
        cell("markdown", "interpretation", """## Read the decision before the difference

**Hold** means the comparison is unavailable. Check missing UTC dates, currencies, usage periods and amounts. An absent usage record could reflect deallocation, a change of resource ID or a gap in the export. Never fill it with zero without evidence.

**Compare** means there is at least one qualifying row on each date. Difference is after minus before, using signed `BilledCost` for uncorrected usage. A recorded zero counts. Verify missing meters, other resources, workload changes, commitment coverage and the invoice separately. There is no grand total across currencies or dates. A decrease alone cannot establish savings.

Amounts and dates can be confidential. Keep these results in your approved workspace. The variable `reviews` holds the rows for further checks. A failed batch leaves it at `None`.

[Blank review sheet](https://finopsbeacon.com/azure-bill-review.pdf) · [Source and tests](https://github.com/bgwinanature/azure-bill-check) · Independent MIT project by FinOps Beacon"""),
    ]
    return dict(cells=cells, metadata={
        "kernelspec": {"display_name": "Python 3 (ipykernel)", "language": "python", "name": "python3"},
        "language_info": {"name": "python"},
    }, nbformat=4, nbformat_minor=5)


def render():
    return json.dumps(notebook(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    print(render(), end="")
