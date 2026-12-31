"""Check published directory decisions, costs and ratios against the raw runs."""

import json
import unittest
from pathlib import Path
from statistics import median

FOLDER = Path(__file__).resolve().parents[1] / "docs/evaluation"
ROLES = {25: "auditor", 75: "billing", 115: "dispatcher"}


class DirectoryResults(unittest.TestCase):
    def test_directory_results(self):
        rows = [
            json.loads(line)
            for line in (FOLDER / "directory.jsonl").read_text().splitlines()
        ]
        self.assertEqual(len(rows), 36)
        report = (FOLDER / "directory.md").read_text()
        for first, second in zip(rows[::2], rows[1::2], strict=True):
            self.assertEqual((first["target"], second["target"]), ("finite", "osprey"))
            self.assertEqual(first["scenario"], second["scenario"])
            self.assertEqual(first["employee"], second["employee"])
        for policy in ("lookup", "browse"):
            runs = [r for r in rows if r["scenario"] == policy]
            self.assertEqual(len(runs), 18)
            for row in runs:
                self.check_observation(row)
            control, osprey = [
                self.check_group(report, target, policy, runs)
                for target in ("finite", "osprey")
            ]
            elapsed, requests = [b / a for a, b in zip(control, osprey)]
            self.assertIn(f"| {policy} | {elapsed:.2f}× | {requests:.2f}× |", report)

    def check_observation(self, row):
        self.assertEqual(row["client"], "directory-1")
        self.assertEqual(row["stop"], "completed")
        self.assertEqual(row["answer"], ROLES[row["employee"]])
        self.assertEqual(row["consistency_failures"], 0)
        self.assertEqual(row["recorded_bytes"], row["body_bytes"])
        self.assertEqual(row["recorded"], row["requests"])
        self.assertEqual(row["session_count"], 1)
        self.assertEqual(row["logins"], 1)
        self.assertEqual(row["peak_connections"], 1)
        self.assertLess(row["elapsed_ms"], 10000)
        self.assertLess(row["cpu_ms"], 2000)
        self.assertLess(row["peak_kib"], 128 * 1024)
        self.assertLess(row["storage_bytes"], 2 * 1024 * 1024)
        paths = ["/admin/users/"]
        uid = row["employee"]
        if row["target"] == "osprey" and uid > 50:
            if row["scenario"] == "lookup":
                paths.append(f"/admin/users/?q={uid}")
            else:
                paths.append("/admin/users/?page=2")
                if uid > 100:
                    paths.append("/admin/users/?page=3")
        self.assertEqual(row["decisions"], paths)
        self.assertEqual(row["requests"], len(paths) + 3)

    def _check_resources(self, group, prefix, report):
        self.assertIn(
            prefix + f"{median(r['worker_cpu_ms'] for r in group):.2f} | "
            f"{median(r['cpu_ms'] for r in group):.2f} | "
            f"{max(r['peak_kib'] for r in group):,} | "
            f"{max(r['storage_bytes'] for r in group):,} |",
            report,
        )

    def check_group(self, report, target, policy, runs):
        group = [row for row in runs if row["target"] == target]
        self.assertEqual(sorted(r["employee"] for r in group), sorted(list(ROLES) * 3))
        times = [r["elapsed_ms"] for r in group]
        requests = [r["requests"] for r in group]
        prefix = f"| {policy} | {target} | "
        self.assertIn(
            prefix + f"{median(times):.2f} ({min(times):.2f}–{max(times):.2f}) | "
            f"{median(requests)} ({min(requests)}–{max(requests)}) | "
            f"{median(r['body_bytes'] for r in group):,} |",
            report,
        )
        self._check_resources(group, prefix, report)
        return median(times), median(requests)
