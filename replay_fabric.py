"""Replay both notebook modes against Microsoft's pinned public example. No downloads."""
import csv
import sys
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path

from bill_check import ALLOCATION_FIELD, midnight, resource_rows
from fabric_review import review_rows
from replay_toolkit import CHANGE, SAMPLE_SHA256, check, checksum


def reference(path):
    # Deliberately independent of the notebook's date and amount accumulators.
    # Gather a day's signed total before checking each of the two weeks.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        periods = [defaultdict(lambda: defaultdict(Decimal)) for _ in range(2)]
        for row in csv.DictReader(stream):
            key = row["ResourceId"].strip().casefold()
            if not key.startswith("/subscriptions/") or row["BillingCurrency"] != "USD":
                continue
            if row["ChargeCategory"] != "Usage" or row["ChargeClass"].strip():
                continue
            offset = (midnight(row["ChargePeriodStart"]) - CHANGE).days
            if 1 <= abs(offset) <= 7:
                cost = Decimal(row["BilledCost"])
                for i in (0, 1):
                    if i and row[ALLOCATION_FIELD].strip():
                        continue
                    periods[i][key][offset] += cost
    return periods


def replay(path):
    if not path.is_file() or checksum(path) != SAMPLE_SHA256:
        raise SystemExit("Only the pinned Microsoft CSV linked in FABRIC.md is supported.")
    with localcontext() as context:
        context.prec = 60
        periods = reference(path)
        changes = dict.fromkeys(sorted(periods[0]), CHANGE)
        check(len(changes) == 637)
        for mode in (False, True):
            rows = resource_rows([path], set(changes), require_rule=mode)
            reports = review_rows(changes, rows, mode)
            check(len(reports) == 637)
            down = same = up = absent_after = zero_after = ready = 0
            for key, report in zip(changes, reports):
                daily = periods[int(mode)][key]
                before = sum((v for i, v in daily.items() if i < 0), Decimal(0))
                after = sum((v for i, v in daily.items() if i > 0), Decimal(0))
                if len(daily) == 14:
                    ready += 1
                    check(report["status"] == "Compare" and report["currency"] == "USD")
                    check((report["before"], report["after"], report["difference"]) ==
                          (before, after, after - before))
                    zero_after += int(after == 0)
                else:
                    check(report["status"] == "Hold" and report["reason"].startswith("Missing usage"))
                    check(all(report[k] is None for k in ("before", "after", "difference", "currency")))
                    absent_after += int(not any(i > 0 for i in daily))
                    # Counterexample only. A naive SUM ignores missing days, just like padding with zero.
                    down += int(after < before)
                    same += int(after == before)
                    up += int(after > before)
            count = sum(item["rows"] or 0 for item in reports)
            check(count == (38567 if mode else 98867))
            check((ready, zero_after, absent_after) == (578, 19, 9))
            check((down, same, up) == (31, 21, 7))
            print("Without marked allocations" if mode else "All signed usage")
            print(f"{ready} comparisons from {count} rows. {zero_after} second weeks total exactly zero.")
            print(f"{len(changes) - ready} held. {absent_after} have no second-week usage rows.")
            print(f"If gaps counted as zero, held cases would show {down} decreases, {same} ties and {up} increases.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python replay_fabric.py PATH_TO_PINNED_PUBLIC_CSV")
    replay(Path(sys.argv[1]))
