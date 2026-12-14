"""Replay fictional daily rows using two pinned Azure FOCUS header layouts."""

import argparse
import csv
import hashlib
import json
import tempfile
from datetime import date
from pathlib import Path

from bill_check import ALLOCATION_FIELD, EXAMPLE, EXAMPLE_ID, REQUIRED, Incomplete, compare


# Microsoft FinOps toolkit v15, src/open-data/dataset-metadata. See FOCUS.md.
LAYOUTS = {
    "1.0": (96, "cb48cf039b1e6dcec38c0232c044ad8285b13d304049694c9b389a89ffa69a02"),
    "1.2-preview": (106, "99baa3acdf3f5f61299498fb077bd4c7efc48f9057fc87d8d75632c85c7cd06c"),
}
CHANGE = date(2026, 6, 8)


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def fields(path, version):
    count, digest = LAYOUTS[version]
    if not path.is_file():
        raise SystemExit("Expected the two public metadata files listed in FOCUS.md.")
    with path.open("rb") as source:
        raw = source.read(65536)
    check(hashlib.sha256(raw).hexdigest() == digest,
          "Use the original Microsoft toolkit v15 metadata files in the order in FOCUS.md.")
    schema = json.loads(raw)
    names = [col["ColumnName"] for col in schema["Columns"]]
    check(schema["SchemaId"] == version and len(names) == len(set(names)) == count,
          "Unexpected Microsoft header layout.")
    check(set(REQUIRED + (ALLOCATION_FIELD,)).issubset(names),
          "An input used in the comparison is missing.")
    return names


def exercise(names, seconds):
    with EXAMPLE.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if seconds:
        for row in rows:
            for col in ("ChargePeriodStart", "ChargePeriodEnd"):
                row[col] = row[col].replace("T00:00Z", "T00:00:00Z")

    # Only one side of a split belongs to this resource. Blank unused columns
    # deliberately make this a parser exercise, never a valid full export.
    transfer = {**rows[0], "BilledCost": "-3", ALLOCATION_FIELD: "Team A, demo"}
    correction = {**rows[0], "BilledCost": "10", "ChargeClass": "Correction"}
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "fictional.csv"

        def write(records):
            with path.open("w", encoding="utf-8-sig", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=names)
                writer.writeheader()
                writer.writerows([*records, transfer, correction])

        write(rows)
        for remove, expected in ((False, (81, 35, -46, 15)), (True, (84, 35, -49, 14))):
            report = compare([path], EXAMPLE_ID, CHANGE, exclude_allocations=remove)
            check((report.before, report.after, report.delta, report.included) == expected,
                  "Unexpected totals or row count.")
            check((report.currency, report.allocation_rows, report.excluded) == ("USD", 1, 1),
                  "Unexpected handling of corrections or allocations.")

        write([r for r in rows if not r["ChargePeriodStart"].startswith("2026-06-12T")])
        try:
            compare([path], EXAMPLE_ID, CHANGE)
        except Incomplete as exc:
            check("2026-06-12" in str(exc), "Unexpected missing date.")
        else:
            raise SystemExit("A missing day must block the comparison.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v10", type=Path, help="FocusCost_1.0.json from v15")
    parser.add_argument("v12", type=Path, help="FocusCost_1.2-preview.json from v15")
    args = parser.parse_args()
    try:
        v10 = fields(args.v10, "1.0")
        v12 = fields(args.v12, "1.2-preview")
        for label, names, seconds in (
            ("1.0", v10, False), ("1.0r2 timestamp", v10, True), ("1.2-preview", v12, True)
        ):
            exercise(names, seconds)
            print(f"{label} | {len(names)} columns | fictional transfers, correction and gap passed")
    except (OSError, csv.Error, UnicodeError):
        raise SystemExit("Could not read the public files or write the temporary example.") from None


if __name__ == "__main__":
    main()
