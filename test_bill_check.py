import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import bill_check as bc
import allocation_study as study


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.target = bc.EXAMPLE_ID
        self.change = date(2026, 6, 8)
        with bc.EXAMPLE.open(newline="", encoding="utf-8") as sample:
            self.columns, *self.rows = list(csv.reader(sample))

    def write(self, rows=None, columns=None, name="scope.csv"):
        path = self.folder / name
        with path.open("w", newline="", encoding="utf-8-sig") as output:
            writer = csv.writer(output)
            writer.writerow(columns if columns is not None else self.columns)
            writer.writerows(self.rows if rows is None else rows)
        return path

    def review(self, paths=None):
        return bc.compare(paths or [self.write()], self.target, self.change)

    def rejected(self, text, files=None):
        with self.assertRaisesRegex(bc.Incomplete, text):
            self.review(files)

    def test_fictional_example(self):
        value = self.review([bc.EXAMPLE])
        self.assertEqual((value.before, value.after, value.delta, value.included), (84, 35, -49, 14))
        result = bc.report(value, True)
        self.assertIn("FICTIONAL EXAMPLE", result)
        self.assertNotIn(self.target, result)
        self.assertIn("Change     2026-06-08 UTC excluded", result)

    def test_four_rows_and_the_direction_of_the_change(self):
        path = bc.EXAMPLE.with_name("transfer.csv")
        with path.open(newline="", encoding="utf-8") as src:
            header, *rows = list(csv.reader(src))
        self.assertEqual(len(rows), 4)
        for remove, count in [(False, 4), (True, 2)]:
            review = bc.compare([path], self.target, self.change, days=1, exclude_allocations=remove)
            self.assertEqual((review.before, review.after, review.delta), (9, 6, -3))
            self.assertEqual((review.included, review.allocation_rows), (count, 2))

        # A date can be present even though a transfer line is missing.
        cost = header.index("BilledCost")
        subset = self.write([row for row in rows if Decimal(row[cost]) >= 0], header)
        one_sided = bc.compare([subset], self.target, self.change, days=1)
        self.assertEqual((one_sided.after, one_sided.delta), (12, 3))
        self.assertEqual(one_sided.allocation_rows, 1)
        usage = bc.compare([subset], self.target, self.change, days=1, exclude_allocations=True)
        self.assertEqual(usage.delta, -3)

    def allocated_file(self, additions=(), rows=None, name="allocation.csv"):
        raw = self.rows if rows is None else rows
        marked = [[*r, ""] for r in raw]
        for index, charge, rule in additions:
            marked.append([*self.rows[index][:-1], str(charge), rule])
        return self.write(marked, [*self.columns, bc.ALLOCATION_FIELD], name)

    def test_allocation_pair_cancels_and_unmarked_negative_stays(self):
        path = self.allocated_file([(0, "-12", "Private, A"), (0, "12", "Private, A"),
                                    (8, "-1.23", "  "), (7, "998", "Other")])
        signed = self.review([path])
        filtered = bc.compare([path], self.target, self.change, exclude_allocations=True)
        self.assertEqual((signed.before, signed.after, signed.delta),
                         (84, Decimal("33.77"), Decimal("-50.23")))
        self.assertEqual(signed.delta, filtered.delta)
        self.assertEqual((signed.allocation_rows, signed.negative, signed.included), (2, 2, 17))
        self.assertEqual((filtered.allocation_rows, filtered.negative, filtered.included), (2, 1, 15))
        self.assertEqual(signed.unclassified_rows, 0)
        self.assertIn("Included 2 usage rows marked", bc.report(signed))
        self.assertIn("Excluded 2 rows marked", bc.report(filtered))
        for result in (signed, filtered):
            self.assertNotIn("Private", bc.report(result))
            self.assertNotIn(self.target, bc.report(result))

    def test_only_one_side_of_an_allocation_changes_totals(self):
        # A limited export can contain only the recipient or only the source.
        for value in ("-5", "5"):
            path = self.allocated_file([(11, value, "Rule")])
            original = self.review([path])
            self.assertEqual(original.after, 35 + Decimal(value))
            result = bc.compare([path], self.target, self.change, exclude_allocations=True)
            self.assertEqual(result.delta, -49)
            self.assertEqual(result.included, 14)

    def test_coverage_is_checked_after_removing_allocation_rows(self):
        f = self.allocated_file([(0, "12", "Office")], rows=self.rows[1:])
        self.assertEqual(self.review([f]).delta, -49)
        with self.assertRaisesRegex(bc.Incomplete, "after removing allocations.*2026-06-01"):
            bc.compare([f], self.target, self.change, exclude_allocations=True)

    def test_every_part_must_identify_allocations_if_requested(self):
        first = self.allocated_file(rows=self.rows[:7])
        last = self.write(self.rows[8:], name="no-marker.csv")
        for files in ([first, last], [last, first]):
            value = self.review(files)
            self.assertEqual((value.delta, value.unclassified_rows), (-49, 7))
            self.assertIn("unknown for 7", bc.report(value))
            with self.assertRaisesRegex(bc.Incomplete, "x_CostAllocationRuleName in every part"):
                bc.compare(files, self.target, self.change, exclude_allocations=True)
        blank = self.write([], name="no-data.csv")
        with self.assertRaisesRegex(bc.Incomplete, "every part"):
            bc.compare([self.allocated_file(), blank], self.target, self.change, exclude_allocations=True)

    def test_filter_skips_other_resources_corrections_and_the_change_date(self):
        corrected = [*self.rows[3]]
        corrected[4] = "Correction"
        rows = [["", *r] for r in self.rows] + [
            ["rule", self.target + "2", *self.rows[0][1:]],
            ["rule", *corrected],
            ["rule", *self.rows[7]],
        ]
        path = self.write(rows, [bc.ALLOCATION_FIELD, *self.columns])
        result = bc.compare([path], self.target, self.change, exclude_allocations=True)
        self.assertEqual((result.delta, result.allocation_rows, result.excluded), (-49, 0, 1))

    def test_allocation_switch_is_explicit_and_private(self):
        identity = self.folder / "id.txt"
        identity.write_text(self.target, encoding="utf-8")
        path = self.allocated_file([(0, "4", "Private source")])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bc.main(["--exclude-allocations", "--change", self.change.isoformat(),
                            "--resource-file", str(identity), str(path)])
        self.assertEqual(code, 0)
        self.assertIn("Excluded 1 row marked", out.getvalue())
        self.assertNotIn("Private", out.getvalue())
        self.assertNotIn(self.target, out.getvalue())
        with redirect_stderr(err):
            self.assertEqual(bc.main(["--example", "--exclude-allocations"]), 2)


    def test_change_day_can_be_absent(self):
        self.rows.pop(7)
        self.assertEqual(self.review().delta, -49)

    def test_absence_is_unknown_but_explicit_zero_is_allowed(self):
        self.rows[0][-1] = "0.00"
        self.assertEqual(self.review().before, 72)
        self.rows.pop(0)
        self.rejected("2026-06-01")

    def test_matches_whole_id_without_case(self):
        self.rows[0][0] = self.target.upper()
        self.rows.append([self.target + "-two", *self.rows[0][1:-1], "997.02"])
        self.assertEqual(self.review().before, 84)

    def test_one_day_has_multiple_meters(self):
        self.rows.append([*self.rows[0][:-1], "0.004500"])
        self.assertEqual(self.review().before, Decimal("84.0045"))

    def test_corrections_and_purchases_do_not_pad_usage(self):
        for category, kind in (("Purchase", ""), ("Tax", ""), ("Usage", "Correction"), ("Credit", "")):
            self.rows.append([*self.rows[0][:3], category, kind, "EUR", "99.99"])
        value = self.review()
        self.assertEqual(value.excluded, 4)
        self.assertEqual(value.delta, -49)
        self.rows.pop(0)
        self.rejected("Missing usage")

    def test_negative_and_minor_units(self):
        self.rows.append([*self.rows[0][:-1], "-0.000000000000000001"])
        comparison = self.review()
        self.assertIn("negative usage", bc.report(comparison))
        self.assertEqual(bc.show(comparison.before), "83.999999999999999999")
        self.assertEqual(bc.show(Decimal("-0.0")), "0.00")
        self.assertEqual(bc.show(Decimal("999999999999999999.012345678901234567")),
                         "999999999999999999.012345678901234567")

    def test_usage_can_increase_or_stay_flat(self):
        self.rows[-1][-1] = "54.00"
        self.assertIn("0.00  (unchanged)", bc.report(self.review()))
        self.rows[-1][-1] = "154.00"
        self.assertIn("100.00  (higher)", bc.report(self.review()))

    def test_parts_out_of_order_and_exact_duplicates(self):
        one = self.write(self.rows[:7])
        two = self.write(self.rows[8:], name="later.csv")
        copy = self.write(self.rows[:7], name="copy.csv")
        self.assertEqual(self.review([two, one]).delta, -49)
        self.rejected("Duplicate", [one, two, copy])

    def test_keep_long_fractional_usage_and_equal_transfers(self):
        # The public Microsoft sample includes up to 23 fractional digits.
        small = "0.00000017933547499999999"
        self.rows[0][-1] = small
        path = self.allocated_file([(0, "-" + small, "Move"), (0, small, "Move")])
        for exclude in (False, True):
            rv = bc.compare([path], self.target, self.change, exclude_allocations=exclude)
            self.assertEqual(rv.before, Decimal("72.00000017933547499999999"))
            self.assertEqual(rv.delta, Decimal("-37.00000017933547499999999"))
            self.assertIn("-37.00000017933547499999999", bc.report(rv))

    def test_dont_lose_final_digit_at_large_magnitudes(self):
        a = "987654321012345678.000000000000000000000001"
        b = "987654321012345678.000000000000000000000002"
        for row in self.rows:
            row[-1] = "0"
        self.rows[0][-1], self.rows[8][-1] = a, b
        rv = self.review()
        self.assertEqual(rv.delta, Decimal("0.000000000000000000000001"))
        self.assertIn("0.000000000000000000000001  (higher)", bc.report(rv))
        self.assertEqual(bc.number("-." + "5" * 24), Decimal("-0." + "5" * 24))

    def test_bad_money(self):
        for cell in ["", "1.23 USD", "NaN", "-Infinity", "1,234", "1e199", "–", "=1+1",
                     "0." + "1" * 25, "." + "9" * 25, "1" * 19, "1" * 19 + ".01", "１.２３"]:
            with self.subTest(cell=cell):
                self.rows[2][-1] = cell
                self.rejected("numeric")

    def test_population_keeps_unallocated_days_and_does_not_invent_transfers(self):
        def generate():
            for prefix in ("A", "B", "C"):
                for i, original in enumerate(self.rows):
                    rec = dict(zip(self.columns, original))
                    rec["ResourceId"] = "/subscriptions/" + (prefix.lower() if i < 8 else prefix)
                    rec[bc.ALLOCATION_FIELD] = ""
                    if prefix == "B" and i == 1:
                        rec[bc.ALLOCATION_FIELD] = "Only allocation present this day"
                    yield rec
                    if prefix == "A" and i == 8:
                        yield dict(rec, BilledCost="-2", x_CostAllocationRuleName="One side only")
        n, with_rule, other = study.collect(generate(), self.change)
        self.assertEqual((n, len(with_rule), len(other)), (3, 1, 1))
        self.assertEqual(study.totals(with_rule, "signed"), (84, 33))
        self.assertEqual(study.totals(with_rule, "original"), (84, 35))
        self.assertEqual(study.totals(with_rule, "nonnegative"), (84, 35))
        self.assertEqual(with_rule[0].negatives, [0, 1])
        self.assertEqual(other[0].rows, [7, 7])

    def test_mixed_or_invalid_currency(self):
        self.rows[8][-2] = "EUR"
        self.rejected("Mixed")
        self.rows[8][-2] = "euro"
        self.rejected("three-letter")

    def test_invalid_partial_and_non_daily_dates(self):
        for invalid in ["2026-06-01", "2026-06-01T12:00Z", "2026-06-01T00:00:00.5Z",
                        "2026-06-01T00:00+04:00", "2026-02-30T00:00:00Z",
                        "2026-05-31T00:00:00Z", "2026-06-02T00:00:00Z"]:
            with self.subTest(invalid=invalid):
                self.rows[0][1] = invalid
                self.rejected("UTC|calendar")

    def test_date_across_leap_year(self):
        w = bc.Window.create(date(2024, 3, 1), 1)
        self.assertEqual(w.before, (date(2024, 2, 29),))
        self.assertEqual(w.after, (date(2024, 3, 2),))
        self.assertEqual(bc.midnight("2024-02-29T00:00:00.0000000+00:00"), w.before[0])

    def test_limits_and_current_date(self):
        for n in (0, -1, 91):
            with self.assertRaises(bc.Incomplete):
                bc.Window.create(self.change, n)
        for d in [date.min, date.max, datetime.now(timezone.utc).date()]:
            with self.assertRaises(bc.Incomplete):
                bc.Window.create(d, 7)

    def test_wrong_schema(self):
        self.rejected("Missing FOCUS", [self.write(columns=self.columns[:-1])])
        self.rejected("duplicate", [self.write(columns=self.columns + ["ChargeClass"])])
        self.rows[0].append("x")
        self.rejected("does not match")

    def test_reordered_fields_with_quoted_commas(self):
        f = self.write([["unrelated, name"] + row[::-1] for row in self.rows],
                       ["Ignored"] + self.columns[::-1])
        self.assertEqual(self.review([f]).delta, -49)

    def test_id_input_hidden_on_failures(self):
        for key in ("", "private-value", "/subscriptions/private\n/second",
                    "/subscriptions/private"):
            self.target = key
            with self.assertRaises(bc.Incomplete) as caught:
                self.review()
            self.assertNotIn("private", str(caught.exception))

    def test_script_handles_invalid_files_without_paths_or_data(self):
        private = self.folder / "private-id.txt"
        private.write_text(self.target, encoding="utf-8")
        source = self.folder / "PRIVATE-bill.csv"
        for content in (b"\xff", b'"PRIVATE'):
            source.write_bytes(content)
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                status = bc.main(["--resource-file", str(private), "--change", "2026-06-08", str(source)])
            self.assertEqual(status, 2)
            self.assertNotIn("private", stderr.getvalue().lower())
            self.assertNotIn(self.target, stderr.getvalue())

    def test_script_real_path_never_mixes_in_example(self):
        private = self.folder / "id.txt"
        private.write_text(self.target + "\n", encoding="utf-8")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            status = bc.main(["--resource-file", str(private), "--change", "2026-06-08",
                              "--days", "1", str(self.write())])
        self.assertEqual(status, 0)
        self.assertIn("-7.00", stdout.getvalue())
        self.assertNotIn("FICTIONAL", stdout.getvalue())
        self.assertNotIn(self.target, stdout.getvalue())
        with redirect_stderr(io.StringIO()):
            self.assertEqual(bc.main(["--example", str(private)]), 2)


if __name__ == "__main__":
    unittest.main()
