"""Keep the fictional Kusto example in lockstep with the published Hub query."""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class HubsExampleTests(unittest.TestCase):
    def test_example_runs_the_same_comparison(self):
        query = (ROOT / "finops-hubs.kql").read_text(encoding="utf-8")
        demo = (ROOT / "examples" / "finops-hubs-demo.kql").read_text(encoding="utf-8")
        self.assertEqual(query.count("Costs_v1_2()"), 1)
        self.assertNotIn("Costs_v1_2()", demo)
        marker = "let resource = "
        self.assertEqual(query.count(marker), 1)
        self.assertEqual(demo.count(marker), 1)
        self.assertEqual(
            query.split(marker)[1].replace("Costs_v1_2()", "DemoUsage"),
            demo.split(marker)[1],
        )
