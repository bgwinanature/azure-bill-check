import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import bill_check as bc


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

    def test_bad_money(self):
        for cell in ["", "1.23 USD", "NaN", "-Infinity", "1,234", "1e199", "–", "=1+1", "0." + "1" * 19]:
            with self.subTest(cell=cell):
                self.rows[2][-1] = cell
                self.rejected("numeric")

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
