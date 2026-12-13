"""Reproduce the worked allocation example on one pinned Microsoft sample only."""

import argparse
import csv
import hashlib
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from bill_check import ALLOCATION_FIELD, compare, show

# Git LFS object for EA-Cost-FOCUS_1.0.csv in the toolkit revision linked in ALLOCATION.md.
SAMPLE_SHA256 = "9b192e205da384caecb627e8a4281a0229195d96a8be24bce66057b25c6a8603"
CHANGE = date(2024, 6, 8)
EXPECTED = (Decimal("52.618405223040761"), Decimal("55.282877184481150"))


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check(condition):
    if not condition:
        raise SystemExit("Unexpected result for the pinned public sample.")


def replay(path):
    if not path.is_file() or checksum(path) != SAMPLE_SHA256:
        raise SystemExit("Use the exact public CSV linked in ALLOCATION.md. No other file is accepted.")

    # Select the ID by its stable location in this checked file. Never print it.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        reference = next(row for index, row in enumerate(rows, 1) if index == 20)
        check(reference["ResourceType"] == "Virtual machine scale set")
        resource = reference["ResourceId"].strip().casefold()

    # Independent calculation, deliberately separate from bill_check.compare.
    totals = [[Decimal(0), Decimal(0)] for _ in range(3)]
    seen = [set(), set()]
    counts = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["ResourceId"].strip().casefold() != resource:
                continue
            if row["ChargeCategory"] != "Usage" or row["ChargeClass"].strip():
                continue
            offset = (date.fromisoformat(row["ChargePeriodStart"][:10]) - CHANGE).days
            if not 1 <= abs(offset) <= 7:
                continue
            check(row["BillingCurrency"] == "USD")
            week = int(offset > 0)
            cost = Decimal(row["BilledCost"])
            allocated = bool(row[ALLOCATION_FIELD].strip())
            counts[(allocated, cost < 0)] += 1
            totals[0][week] += cost
            if not allocated:
                seen[week].add(offset)
                totals[1][week] += cost
            if cost >= 0:  # Intentionally wrong comparison for the demonstration.
                totals[2][week] += cost

    check([len(days) for days in seen] == [7, 7])
    check(counts == {(False, False): 219, (True, True): 175, (True, False): 175})
    check(tuple(totals[0]) == tuple(totals[1]) == EXPECTED)
    check(tuple(totals[2]) == tuple(cost * 2 for cost in EXPECTED))
    for filtered, n in [(False, 569), (True, 219)]:
        result = compare([path], resource, CHANGE, exclude_allocations=filtered)
        check((result.before, result.after) == EXPECTED)
        check(result.included == n and result.allocation_rows == 350)
        check(result.delta == EXPECTED[1] - EXPECTED[0])

    print("One example scale set, USD. June 1–7 vs June 9–15, 2024.")
    print("View | first week | second week | change")
    for view, (before, after) in zip(
        ("Signed", "No rule", "Wrong: no negatives"), totals
    ):
        print(" | ".join([view, show(before), show(after), show(after - before)]))
    print("Both CLI modes match the independent sums. Keep the sign on every included row.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    try:
        replay(parser.parse_args().sample)
    except OSError:
        raise SystemExit("Cannot read the public example. Check the local path.") from None
