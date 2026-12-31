"""Reconcile the published observations without running the live benchmark."""

import json
import statistics
import unittest
from pathlib import Path


class Results(unittest.TestCase):
    def _check_report(self, folder, groups):
        report = (folder / "results.md").read_text()
        for (_, scenario, _), values in groups.items():
            self.assertEqual(len(values), 5 if scenario == "profile" else 3)
            self.assertIn(f"{statistics.median(values):.2f}", report)
        current = statistics.median(groups["current", "profile", "osprey"])
        for source, target in (("reference", "osprey"), ("current", "finite")):
            denom = statistics.median(groups[source, "profile", target])
            self.assertIn(f"{current/denom:.2f}×", report)

    def test_public_results(self):
        folder = Path(__file__).resolve().parents[1] / "docs/evaluation"
        groups = {}
        for source, total in (("reference", 10), ("current", 22)):
            rows = [
                json.loads(line)
                for line in (folder / f"{source}.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(rows), total)
            for row in rows:
                scenario = row.get("scenario", "profile")
                self.assertEqual(
                    row["stop"],
                    "client stopped" if scenario == "interrupt" else "completed",
                )
                self.assertEqual(row["body_bytes"], row["recorded_bytes"])
                self.assertEqual(row["requests"], row["recorded"])
                self.assertEqual(
                    row["requests"],
                    {"shared": 10, "interrupt": 3, "profile": 5}[scenario],
                )
                self.assertLess(row["cpu_ms"], 2000)
                self.assertLess(row["peak_kib"], 128 * 1024)
                self.assertLess(row["storage_bytes"], 2 * 1024 * 1024)
                if source == "current":
                    self.assertEqual(row["consistency_failures"], 0)
                    self.assertEqual(
                        row["session_count"], 2 if scenario == "shared" else 1
                    )
                key = source, scenario, row["target"]
                groups.setdefault(key, []).append(row["elapsed_ms"])
        self._check_report(folder, groups)
