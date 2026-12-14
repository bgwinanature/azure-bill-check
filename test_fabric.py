import csv
import json
import os
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import bill_check as bc
import build_fabric as build
import fabric_review as fr


class LakehouseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "Files"
        self.root.mkdir()
        with bc.EXAMPLE.open(encoding="utf-8", newline="") as stream:
            self.header, *self.rows = list(csv.reader(stream))
        self.target = bc.EXAMPLE_ID
        self.other = self.target + "-second"
        self.changes = [["ResourceId", "ChangeDate"], [self.target, "2026-06-08"]]
        self.write("changes.csv", self.changes)
        self.write("one.csv", [self.header, *self.rows])

    def write(self, name, rows):
        with (self.root / name).open("w", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerows(rows)

    def read(self, parts=("one.csv",), remove=False):
        return fr.lakehouse("changes.csv", parts, files_root=self.root, exclude_allocations=remove)

    def test_same_results_for_cli_and_split_export(self):
        reference = bc.compare([self.root / "one.csv"], self.target, date(2026, 6, 8))
        self.write("a.csv", [self.header, *self.rows[:8]])
        self.write("b.csv", [self.header, *self.rows[8:]])
        data, = self.read(["b.csv", "a.csv"])
        self.assertEqual((data["before"], data["after"], data["difference"]),
                         (reference.before, reference.after, reference.delta))
        self.assertEqual(data["unclassified"], 14)
        self.assertEqual(data["status"], "Compare")
        self.assertEqual(data["item"], 1)

    def test_missing_resource_does_not_suppress_a_valid_row(self):
        self.write("changes.csv", [self.changes[0], [self.other, "2026-06-09"], self.changes[1]])
        held, ready = self.read()
        self.assertEqual((held["status"], held["change"], held["item"]), ("Hold", "2026-06-09", 1))
        self.assertIn("14 day", held["reason"])
        for key in ("before", "after", "difference", "currency", "rows"):
            self.assertIsNone(held[key])
        self.assertEqual((ready["item"], ready["difference"]), (2, -49))

    def test_bad_currency_or_charge_only_blocks_affected_resource(self):
        self.write("changes.csv", self.changes + [[self.other, "2026-06-08"]])
        extra = [[self.other, *row[1:]] for row in self.rows]
        for column, value in [(5, "GBP"), (6, "do-not-display"), (2, "private-date")]:
            bad = extra[0].copy()
            bad[column] = value
            self.write("one.csv", [self.header, *self.rows, bad, *extra[1:]])
            first, second = self.read()
            self.assertEqual((first["status"], second["status"]), ("Compare", "Hold"))
            self.assertIsNone(second["difference"])
            for secret in (self.target, self.other, value):
                self.assertNotIn(secret, fr.table([first, second], False, False))
                self.assertNotIn(secret, str(second))

    def test_no_currency_blending_or_resource_id_in_results(self):
        self.write("changes.csv", self.changes + [[self.other.upper(), "2026-06-08"]])
        extra = [[self.other, *row[1:5], "GBP", "0"] for row in self.rows]
        self.write("one.csv", [self.header, *self.rows, *extra])
        rows = self.read()
        self.assertEqual([r["currency"] for r in rows], ["USD", "GBP"])
        self.assertEqual([r["difference"] for r in rows], [-49, 0])
        markup = fr.table(rows, False, False)
        self.assertIn("2 to compare", markup)
        self.assertIn("0.00", markup)
        self.assertNotIn("subscriptions", markup.lower())
        self.assertNotIn("subscriptions", str(rows).lower())

    def test_separate_change_dates_and_exact_decimals(self):
        self.write("changes.csv", self.changes + [[self.other, "2026-06-09"]])
        extra = [[self.other, *row[1:]] for row in self.rows]
        extra.append([self.other, "2026-06-16T00:00Z", "2026-06-17T00:00Z", "Usage", "",
                      "USD", "0.000000000000000000000001"])
        self.write("one.csv", [self.header, *self.rows, *extra])
        first, second = self.read()
        self.assertEqual(first["difference"], -49)
        self.assertEqual(second["before"], Decimal("81.50"))
        self.assertEqual(second["after"], Decimal("30.000000000000000000000001"))
        self.assertEqual(second["difference"], Decimal("-51.499999999999999999999999"))

    def test_missing_file_part_and_structural_errors_stop_everything(self):
        self.write("a.csv", [self.header, *self.rows, ["private-value"]])
        self.write("copy.csv", [self.header, *self.rows])
        for parts in [[], "one.csv", ["one.csv", "copy.csv"], ["one.csv", "a.csv"],
                      ["one.csv", "missing-sensitive.csv"]]:
            with self.assertRaises(bc.Incomplete) as cm:
                self.read(parts)
            self.assertNotIn(self.temp.name, str(cm.exception))
            self.assertNotIn("private-value", str(cm.exception))
            self.assertNotIn("sensitive", str(cm.exception))
        with self.assertRaisesRegex(bc.Incomplete, "every part"):
            self.read(remove=True)
        with self.assertRaisesRegex(bc.Incomplete, "True or False"):
            self.read(remove="False")

    def test_paths_stay_within_root(self):
        self.write("../outside.csv", [self.header, *self.rows])
        names = ["../outside.csv", str(self.root / "one.csv"), "*.csv", "https://invalid/test.csv",
                 "folder\\file.csv", "file.txt", "a.csv\x00.csv"]
        try:
            os.symlink(self.root.parent / "outside.csv", self.root / "outside-link.csv")
            names.append("outside-link.csv")
        except OSError:
            pass
        for name in names:
            with self.subTest(name=name), self.assertRaises(bc.Incomplete):
                self.read([name])

    def test_plan_validation_and_resource_bound(self):
        for changes in [[], self.changes[:1], self.changes + [[]],
                        self.changes + [[self.target.upper(), "2026-06-09"]],
                        [self.changes[0], ["private", "2026-05-02"]],
                        [self.changes[0], [self.target, "2026-02-29"]],
                        [self.changes[0], [self.target, "9999-12-31"]]]:
            self.write("changes.csv", changes)
            with self.assertRaises(bc.Incomplete):
                self.read()
        self.write("changes.csv", self.changes + [[self.other, "2026-06-08"]])
        with patch.object(fr, "MAX_CHANGES", 1), self.assertRaises(bc.Incomplete):
            self.read()

    def test_exercise_and_safe_markup(self):
        for omit in [False, True]:
            rows = fr.exercise(omit)
            self.assertEqual([r["difference"] for r in rows], [-49, None, -84])
            self.assertEqual(rows[0]["marked"], 2)
            self.assertEqual(rows[0]["rows"], 14 if omit else 16)
            self.assertEqual(rows[0]["negative"], 0 if omit else 1)
            self.assertIn("2026-06-12", rows[1]["reason"])
            self.assertEqual(rows[2]["after"], 0)
            rows[1]["reason"] = "<private>"
            rendered = fr.table(rows, True, omit)
            self.assertIn("&lt;private&gt;", rendered)
            self.assertNotIn("<private>", rendered)
            self.assertIn("2 to compare · 1 on hold", rendered)

    def test_notebook_is_reproducible_with_no_cached_data_or_private_dependencies(self):
        published = build.TARGET.read_text(encoding="utf-8")
        self.assertEqual(build.render(), published)
        book = json.loads(published)
        for cell in book["cells"]:
            if cell["cell_type"] == "code":
                self.assertIsNone(cell["execution_count"])
                self.assertEqual(cell["outputs"], [])
                source = "".join(cell["source"])
                for forbidden in ("__file__", "from bill_check", "pip install", "import requests",
                                  "import urllib", "open(\"w", "http://", "https://"):
                    self.assertNotIn(forbidden, source)
        scope = {"__name__": "fabric_review"}
        exec(build.library(), scope)
        self.assertEqual(scope["exercise"](), fr.exercise())
        self.assertEqual(scope["lakehouse"]("changes.csv", ["one.csv"], files_root=self.root), self.read())


if __name__ == "__main__":
    unittest.main()
