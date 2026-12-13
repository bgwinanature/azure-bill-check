"""Count allocation effects in one checksum-verified, public Microsoft sample."""

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from pathlib import Path

from bill_check import ALLOCATION_FIELD, DAY, midnight, number, show
from replay_toolkit import CHANGE, SAMPLE_SHA256, check, checksum


@dataclass
class Pair:
    signed: list = field(default_factory=lambda: [Decimal(0), Decimal(0)])
    original: list = field(default_factory=lambda: [Decimal(0), Decimal(0)])
    nonnegative: list = field(default_factory=lambda: [Decimal(0), Decimal(0)])
    dates: set = field(default_factory=set)
    marked: int = 0
    negatives: list = field(default_factory=lambda: [0, 0])
    long_fractions: int = 0
    rows: list = field(default_factory=lambda: [0, 0])

    def include(self, day, amount, allocated):
        week = int(day > 0)
        self.rows[week] += 1
        self.signed[week] += amount
        self.long_fractions += amount.as_tuple().exponent < -18
        if allocated:
            self.marked += 1
        else:
            self.original[week] += amount
            self.dates.add(day)
        if amount < 0:
            self.negatives[week] += 1
        else:
            # Intentionally wrong for this sample. Keep only for comparison.
            self.nonnegative[week] += amount


def collect(reader, cutoff=CHANGE):
    resources = defaultdict(Pair)
    for row in reader:
        if row["ChargeCategory"] != "Usage" or row["ChargeClass"].strip():
            continue
        key = row["ResourceId"].strip().casefold()
        if not key.startswith("/subscriptions/") or row["BillingCurrency"] != "USD":
            continue
        start = midnight(row["ChargePeriodStart"])
        check(midnight(row["ChargePeriodEnd"]) - start == DAY)
        offset = (start - cutoff).days
        if 1 <= abs(offset) <= 7:
            allocated = bool(row[ALLOCATION_FIELD].strip())
            resources[key].include(offset, number(row["BilledCost"].strip()), allocated)
    # Requiring a row without a rule each day ensures both signed views have coverage.
    included = [r for r in resources.values() if len(r.dates) == 14]
    return len(resources), [r for r in included if r.marked], [r for r in included if not r.marked]


def totals(group, field_name):
    return tuple(sum((getattr(record, field_name)[i] for record in group), Decimal(0))
                 for i in range(2))


def replay(path):
    if not path.is_file() or checksum(path) != SAMPLE_SHA256:
        raise SystemExit("Use the exact public CSV linked in ALLOCATION.md. No other file is accepted.")
    with localcontext() as context, path.open(encoding="utf-8-sig", newline="") as stream:
        context.prec = 60
        n, allocated, others = collect(csv.DictReader(stream, strict=True))
        check((n, len(allocated), len(others)) == (637, 406, 172))
        weekly_rows = [sum(r.rows[i] for r in allocated) for i in range(2)]
        check(weekly_rows == [44755, 45940])
        negatives = [sum(r.negatives[i] for r in allocated) for i in range(2)]
        check(negatives == [14509, 14887])
        check(sum(r.marked for r in allocated) == 60300)
        check(all(r.signed == r.original for r in allocated))
        check(all(r.signed == r.nonnegative and not any(r.negatives) for r in others))
        check(all([2 * x for x in r.signed] == r.nonnegative for r in allocated))
        check(sum(any(r.signed) for r in allocated) == 393)
        check(sum(r.signed[1] > r.signed[0] for r in allocated) == 95)
        check(sum(r.signed[1] < r.signed[0] for r in allocated) == 175)
        check(sum(r.long_fractions for r in allocated + others) == 35)
        check(sum(r.long_fractions > 0 for r in allocated + others) == 7)
        check(totals(allocated, "signed") == (Decimal("2153.02354135857813400289986"),
                                              Decimal("2154.59133146646858299879988")))
        print("Microsoft sample only. USD usage, June 1–7 vs June 9–15, 2024.")
        print(f"{n} IDs in scope. Excluded {n - len(allocated) - len(others)} with incomplete daily coverage.")
        for label, group in [("With allocation rows", allocated), ("Without allocation rows", others)]:
            print(f"{label}: {len(group)} resource IDs, {sum(sum(r.rows) for r in group)} rows.")
            for title, field_name in [("Signed", "signed"), ("No rule", "original"),
                                      ("Wrong: no negatives", "nonnegative")]:
                a, b = totals(group, field_name)
                print(f"  {title}: {show(a)} | {show(b)} | change {show(b - a)}")
        print(f"Usage rows by week in the allocated group: {weekly_rows[0]} | {weekly_rows[1]}")
        print(f"Negative usage rows by week in the allocated group: {negatives[0]} | {negatives[1]}")
        print("In the allocated group 393 had a nonzero total in at least one week.")
        print("35 inputs across 7 resources have more than 18 fractional digits.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    try:
        replay(parser.parse_args().sample)
    except (OSError, csv.Error):
        raise SystemExit("Cannot read the public example. Check the local path.") from None
