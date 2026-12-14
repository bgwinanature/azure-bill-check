#!/usr/bin/env python3
"""Compare Azure FOCUS daily usage around a change. No login, upload or network."""
from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import re
import sys
import warnings
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path

REQUIRED = ("ResourceId", "ChargePeriodStart", "ChargePeriodEnd", "ChargeCategory",
            "ChargeClass", "BillingCurrency", "BilledCost")
ALLOCATION_FIELD = "x_CostAllocationRuleName"
DAY = timedelta(days=1)
EXAMPLE = Path(__file__).resolve().parent / "examples" / "fictional.csv"
EXAMPLE_ID = "/subscriptions/example/resourceGroups/demo/providers/Microsoft.Compute/virtualMachines/review"
UTC_MIDNIGHT = re.compile(r"(\d{4}-\d{2}-\d{2})T00:00(?::00(?:\.0{1,9})?)?(?:Z|\+00:00)")
# Some Azure usage rows have more than 18 fractional digits. Keep the
# original limit on whole digits and enough headroom for exact summation.
AMOUNT = re.compile(r"[+-]?(?:\d{1,18}(?:\.\d{1,24})?|\.\d{1,24})")


class Incomplete(ValueError):
    """Return only safe diagnostics, never an input value, resource ID or path."""


def day(text: str) -> date:
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text, flags=re.ASCII):
            return date.fromisoformat(text)
    except ValueError:
        pass
    raise Incomplete("Use an existing calendar date written YYYY-MM-DD.")


def midnight(text: str) -> date:
    match = UTC_MIDNIGHT.fullmatch(text)
    if not match:
        raise Incomplete("Expected daily rows bounded by UTC midnight. Check the export format.")
    return day(match[1])


def number(text: str) -> Decimal:
    if not text.isascii() or not AMOUNT.fullmatch(text):
        raise Incomplete("Expected a plain numeric BilledCost with at most 18 whole and 24 fractional digits.")
    return Decimal(text)


@dataclass(frozen=True)
class Window:
    before: tuple[date, ...]
    after: tuple[date, ...]
    change: date

    @classmethod
    def create(cls, change: date, days: int) -> Window:
        if not 1 <= days <= 90:
            raise Incomplete("Choose between 1 and 90 days on each side of the change.")
        try:
            before = tuple(change - DAY * i for i in range(days, 0, -1))
            after = tuple(change + DAY * i for i in range(1, days + 1))
        except OverflowError:
            raise Incomplete("The requested date range is outside the calendar.") from None
        if after[-1] >= datetime.now(timezone.utc).date():
            raise Incomplete("Wait until the final UTC day ends and the export has settled.")
        return cls(before, after, change)


@dataclass(frozen=True)
class Review:
    window: Window
    currency: str
    before: Decimal
    after: Decimal
    delta: Decimal
    included: int
    excluded: int
    negative: int
    allocation_rows: int = 0
    unclassified_rows: int = 0
    allocations_excluded: bool = False


def digest(stream) -> bytes:
    fingerprint = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        fingerprint.update(block)
    return fingerprint.digest()


def resource_key(target: str) -> str:
    key = target.strip().casefold()
    if not key or "\n" in key or "\r" in key or not key.startswith("/subscriptions/"):
        raise Incomplete("Provide exactly one full Azure resource ID starting with /subscriptions/.")
    return key


def resource_rows(files: list[Path], targets: set[str], require_rule: bool = False):
    """Match normalized IDs in one CSV pass. Reject identical parts even if renamed."""
    seen = set()
    for path in files:
        if not path.is_file():
            raise Incomplete("Expected regular, local CSV files.")
        with path.open("rb") as binary:
            signature = digest(binary)
        if signature in seen:
            raise Incomplete("Duplicate export part. Include each file just once.")
        seen.add(signature)
        with path.open("r", newline="", encoding="utf-8-sig") as csv_file:
            rows = csv.reader(csv_file, strict=True)
            columns = [col.strip() for col in next(rows, [])]
            if not columns or len(set(columns)) != len(columns) or not all(columns):
                raise Incomplete("Check the CSV header for blank or duplicate fields.")
            missing = [name for name in REQUIRED if name not in columns]
            if missing:
                raise Incomplete("Missing FOCUS columns — " + ", ".join(missing))
            rule_index = columns.index(ALLOCATION_FIELD) if ALLOCATION_FIELD in columns else None
            if require_rule and rule_index is None:
                raise Incomplete(f"Excluding allocations requires {ALLOCATION_FIELD} in every part.")
            positions = [columns.index(name) for name in REQUIRED]
            for row in rows:
                if not row:
                    continue
                if len(row) != len(columns):
                    raise Incomplete("A CSV row does not match its header. Check file integrity.")
                key = row[positions[0]].strip().casefold()
                if key in targets:
                    # None means the field is absent. Empty means this row has no rule.
                    marker = None if rule_index is None else bool(row[rule_index].strip())
                    yield key, tuple(row[i].strip() for i in positions[1:]) + (marker,)


def selected_rows(files: list[Path], target: str, require_rule: bool = False):
    for _, row in resource_rows(files, {resource_key(target)}, require_rule):
        yield row


class DailyUsage:
    """One resource and its own date window. Never hold the entire export."""
    def __init__(self, window: Window, exclude_allocations: bool = False):
        self.window = window
        self.exclude_allocations = exclude_allocations
        self.requested = set(window.before + window.after)
        self.daily: dict[date, Decimal] = defaultdict(Decimal)
        self.currency = None
        self.included = self.excluded = self.negative = 0
        self.allocated = self.unclassified = 0

    def add(self, row):
        start, end, category, correction, currency, amount, marker = row
        if category != "Usage" or correction:
            self.excluded += 1
            return
        start_day, end_day = midnight(start), midnight(end)
        if end_day - start_day != DAY:
            raise Incomplete("Each selected usage row must span exactly one UTC day.")
        if start_day not in self.requested:
            return
        if not re.fullmatch("[A-Z]{3}", currency):
            raise Incomplete("Expected a three-letter BillingCurrency.")
        if self.currency is not None and self.currency != currency:
            raise Incomplete("Mixed billing currencies. Choose one consistent export scope.")
        self.currency = currency
        charge = number(amount)
        if marker is None:
            self.unclassified += 1
        elif marker:
            self.allocated += 1
            if self.exclude_allocations:
                return
        with localcontext() as context:
            context.prec = 60
            self.daily[start_day] += charge
        self.included += 1
        self.negative += int(charge < 0)

    def finish(self) -> Review:
        missing = sorted(self.requested.difference(self.daily))
        if missing:
            which = ", ".join(d.isoformat() for d in missing[:6])
            suffix = " …" if len(missing) > 6 else ""
            basis = " after removing allocations" if self.exclude_allocations else ""
            unit = "day" if len(missing) == 1 else "days"
            raise Incomplete(f"Missing usage{basis} on {len(missing)} {unit} — {which}{suffix}. "
                             "Check the ID, scope and export parts. Missing days are unknown.")
        with localcontext() as context:
            context.prec = 60
            before = sum((self.daily[d] for d in self.window.before), Decimal(0))
            after = sum((self.daily[d] for d in self.window.after), Decimal(0))
            return Review(self.window, self.currency, before, after, after - before,
                          self.included, self.excluded, self.negative, self.allocated,
                          self.unclassified, self.exclude_allocations)


def compare(files: list[Path], target: str, change: date, days: int = 7,
            *, exclude_allocations: bool = False) -> Review:
    usage = DailyUsage(Window.create(change, days), exclude_allocations)
    for row in selected_rows(files, target, require_rule=exclude_allocations):
        usage.add(row)
    return usage.finish()


def show(value: Decimal) -> str:
    """Show cents for readability and preserve finer precision when present."""
    body = format(value.copy_abs(), "f")
    whole, _, fraction = body.partition(".")
    return ("-" if value < 0 else "") + whole + "." + fraction.rstrip("0").ljust(2, "0")


def report(review: Review, example: bool = False) -> str:
    w = review.window
    label = "FICTIONAL EXAMPLE" if example else "ONE RESOURCE"
    direction = "lower" if review.delta < 0 else "higher" if review.delta > 0 else "unchanged"
    lines = [
        f"Azure Bill Check  |  {label}  |  Usage BilledCost in {review.currency}",
        f"Before     {w.before[0]} through {w.before[-1]}     {show(review.before)}",
        f"Change     {w.change} UTC excluded",
        f"After      {w.after[0]} through {w.after[-1]}     {show(review.after)}",
        f"After minus before     {show(review.delta)}  ({direction})",
        f"Usage present on {len(w.before) * 2} requested days. {review.included} included rows.",
        f"Non-usage or corrected rows skipped for this resource across all dates: {review.excluded}.",
    ]
    row_unit = "row" if review.allocation_rows == 1 else "rows"
    if review.allocations_excluded:
        lines.append(f"Excluded {review.allocation_rows} {row_unit} marked by {ALLOCATION_FIELD}, either sign.")
    elif review.allocation_rows:
        lines.append(f"Included {review.allocation_rows} usage {row_unit} marked by {ALLOCATION_FIELD}.")
        lines.append("To compare usage before internal allocation, rerun with --exclude-allocations.")
    if review.unclassified_rows:
        unit = "row" if review.unclassified_rows == 1 else "rows"
        lines.append(f"Allocation status unknown for {review.unclassified_rows} usage {unit} "
                     f"(no {ALLOCATION_FIELD} column).")
    if review.negative:
        lines.append(f"Review {review.negative} negative usage row(s) before interpreting the change.")
    lines += [
        "Check for missing or overlapping export parts, workload changes and pricing changes.",
        "Separate resource IDs and purchase commitments can still affect the invoice.",
        "This difference alone cannot prove savings or their cause.",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*", help="Uncompressed FOCUS CSV parts for one scope")
    parser.add_argument("--change", help="UTC date of change, YYYY-MM-DD. This day is excluded.")
    parser.add_argument("--days", help="Days on each side, 1 to 90. Default 7.")
    parser.add_argument("--resource-file", type=Path, help="Local text file holding one ID. Otherwise prompt.")
    parser.add_argument("--example", action="store_true", help="Run the supplied fictional example.")
    parser.add_argument("--exclude-allocations", action="store_true",
                        help="Omit usage marked by x_CostAllocationRuleName on both sides. "
                             "Requires the column in every CSV part.")
    args = parser.parse_args(argv)
    try:
        if args.example:
            if args.exclude_allocations or args.files or any(
                    x is not None for x in [args.change, args.days, args.resource_file]):
                raise Incomplete("Run --example by itself to use only fictional data.")
            result = compare([EXAMPLE], EXAMPLE_ID, date(2026, 6, 8))
        else:
            if not args.files or not args.change:
                raise Incomplete("Supply --change and the CSV parts. Use --example for a walkthrough.")
            if args.days is not None and not re.fullmatch("[0-9]{1,2}", args.days):
                raise Incomplete("Choose a whole number of days between 1 and 90.")
            n = int(args.days or "7")
            change = day(args.change)
            Window.create(change, n)
            if args.resource_file:
                if not args.resource_file.is_file() or args.resource_file.stat().st_size > 8192:
                    raise Incomplete("Use a small local text file with a single resource ID.")
                target = args.resource_file.read_text(encoding="utf-8-sig").strip()
            elif sys.stdin.isatty():
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    target = getpass.getpass("Paste Azure resource ID (hidden): ")
            else:
                raise Incomplete("Use --resource-file when there is no interactive terminal.")
            result = compare(args.files, target, change, n, exclude_allocations=args.exclude_allocations)
    except Incomplete as error:
        print("Comparison unavailable.", error, file=sys.stderr)
        return 2
    except (OSError, UnicodeError, csv.Error, EOFError, getpass.GetPassWarning):
        print("Comparison unavailable. Check the local files, encoding and CSV quoting.", file=sys.stderr)
        return 2
    print(report(result, args.example))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
