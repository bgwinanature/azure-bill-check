from datetime import timedelta
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

import rounding_study as study


class RoundingStudyTests(unittest.TestCase):
    def test_azure_half_cents(self):
        week = study.Week()
        for amount in ("0.005", "0.025"):
            for _ in range(336):
                week.add(Decimal(amount))
        self.assertEqual(week.rows, 672)
        self.assertEqual(week.results(), tuple(map(Decimal, ("10.08", "13.44", "6.72"))))

    def test_odd_ties_signs_and_normal_rounding(self):
        cases = [("0.015", "0.02", "0.02"), ("-0.005", "-0.01", "0.00"),
                 ("0.025000000000000000000001", "0.03", "0.03"),
                 ("0.024999999999999999999999", "0.02", "0.02")]
        for raw, away, even in cases:
            with self.subTest(amount=raw):
                value = study.Week()
                value.add(Decimal(raw))
                self.assertEqual(value.results(), tuple(map(Decimal, (away, away, even))))

    def test_eligibility_uses_both_windows_but_totals_use_second_only(self):
        def entry(day, label, **kwargs):
            start = study.CHANGE + timedelta(days=day)
            return dict({"ResourceId": "/subscriptions/sample/" + label, "ChargeCategory": "Usage",
                         "BillingCurrency": "USD", "ChargeClass": "", study.ALLOCATION_FIELD: "",
                         "ChargePeriodStart": start.isoformat() + "T00:00Z",
                         "ChargePeriodEnd": (start + study.DAY).isoformat() + "T00:00Z",
                         "BilledCost": "1.00" if day <= 0 else "0.005"}, **kwargs)
        rows = [entry(d, "a") for d in range(-7, 8)] + [entry(d, "b") for d in range(-6, 8)]
        rows.extend([entry(-7, "b", **{study.ALLOCATION_FIELD: "split"}),
                     entry(-7, "b", ChargeClass="Correction"),
                     entry(2, "a", ChargeCategory="Purchase"), entry(2, "a", BillingCurrency="EUR"),
                     entry(8, "a"), entry(-8, "c")])
        population, covered = study.collect(rows)
        self.assertEqual((population, len(covered)), (2, 1))
        week = covered["/subscriptions/sample/a"]
        self.assertEqual(week.rows, 7)
        self.assertEqual(week.results(), tuple(map(Decimal, ("0.04", "0.07", "0.00"))))

    def test_reject_any_other_data(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "example"
            path.write_text("fiction", encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "pinned public sample"):
                study.replay(path)
