"""Measure rounding order using only Microsoft's checksum-pinned public CSV."""

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from pathlib import Path

from bill_check import ALLOCATION_FIELD, DAY, midnight, number, show
from replay_toolkit import CHANGE, SAMPLE_SHA256, check, checksum


def cents(value, rule=ROUND_HALF_UP):
    return value.quantize(Decimal("0.01"), rounding=rule)


@dataclass
class Week:
    exact: Decimal = Decimal(0)
    away: Decimal = Decimal(0)
    even: Decimal = Decimal(0)
    rows: int = 0
    ties: Counter = field(default_factory=Counter)

    def add(self, amount):
        self.exact += amount
        self.away += cents(amount)
        self.even += cents(amount, ROUND_HALF_EVEN)
        self.rows += 1
        if abs(amount) % Decimal("0.01") == Decimal("0.005"):
            self.ties[amount] += 1

    def results(self):
        return cents(self.exact), self.away, self.even


def collect(rows):
    seen = set()
    days = defaultdict(set)
    weeks = defaultdict(Week)
    for row in rows:
        key = row["ResourceId"].strip().casefold()
        if (not key.startswith("/subscriptions/") or row["ChargeCategory"] != "Usage"
                or row["ChargeClass"].strip() or row["BillingCurrency"] != "USD"):
            continue
        start = midnight(row["ChargePeriodStart"])
        check(midnight(row["ChargePeriodEnd"]) - start == DAY)
        offset = (start - CHANGE).days
        if not 1 <= abs(offset) <= 7:
            continue
        seen.add(key)
        if row[ALLOCATION_FIELD].strip():
            continue
        days[key].add(offset)
        if offset > 0:
            weeks[key].add(number(row["BilledCost"].strip()))
    return len(seen), {key: week for key, week in weeks.items() if len(days[key]) == 14}


def replay(path):
    check(checksum(path) == SAMPLE_SHA256)
    with localcontext() as context, path.open(encoding="utf-8-sig", newline="") as source:
        context.prec = 60
        population, complete = collect(csv.DictReader(source))
        check((population, len(complete)) == (637, 578))
        weeks = list(complete.values())
        check(sum(w.rows for w in weeks) == 19760)
        check(sum(w.away != cents(w.exact) for w in weeks) == 242)
        check(sum(w.even != cents(w.exact) for w in weeks) == 242)
        check(sum(w.away == 0 and cents(w.exact) != 0 for w in weeks) == 22)
        combined = cents(sum(w.exact for w in weeks)), sum(w.away for w in weeks), sum(w.even for w in weeks)
        check(combined == tuple(map(Decimal, ("13328.52", "13332.43", "13322.32"))))

        # Pick by the size of the half-away difference, never by an Azure ID.
        key = max(complete, key=lambda k: abs(complete[k].away - cents(complete[k].exact)))
        example = complete[key]
        check(example.results() == tuple(map(Decimal, ("37.99", "40.32", "33.60"))))
        check(example.rows == 2357)
        check(example.ties == {Decimal("0.005"): 336, Decimal("0.025"): 336})
        source.seek(0)
        kinds = {row["ResourceType"] for row in csv.DictReader(source)
                 if row["ResourceId"].strip().casefold() == key}
        check(kinds == {"Azure Machine Learning workspace"})
        print("Microsoft sample only. June 9–15, 2024. USD usage before allocation transfers.")
        print("578 of 637 IDs had underlying usage on all 14 comparison dates.")
        print("Amounts in order: sum first, round each tie away from zero, round each tie to even.")
        print("All 19,760 rows:", *(show(v) for v in combined))
        print("Rounding each row with half-away ties changed 242 resource totals.")
        print("Largest absolute half-away difference, 2,357 rows, Azure Machine Learning workspace:")
        print(*(show(v) for v in example.results()))
        print("Half-cent ties:", *(f"{n} at {show(v)} USD" for v, n in sorted(example.ties.items())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    try:
        replay(parser.parse_args().sample)
    except (OSError, csv.Error):
        raise SystemExit("Cannot read the public sample. Check the local path.") from None
