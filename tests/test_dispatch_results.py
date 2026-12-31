"""Check each published dispatch trial, its controls and the summary tables."""

import json
import unittest
from pathlib import Path
from statistics import median

from artexpit.world import World
from tools import dispatch_task as task

FOLDER = Path(__file__).resolve().parents[1] / "docs/evaluation"


class DispatchResults(unittest.TestCase):
    def test_observations(self):
        rows = [
            json.loads(line)
            for line in (FOLDER / "dispatch.jsonl").read_text().splitlines()
        ]
        self.assertEqual(len(rows), 54)
        report = (FOLDER / "dispatch.md").read_text()
        for index, scenario in enumerate(("dispatch-brief", "dispatch")):
            group = rows[27 * index : 27 * (index + 1)]
            for position, world in enumerate(("osprey", "harbour", "inland")):
                runs = group[9 * position : 9 * (position + 1)]
                self.check_world(report, scenario, world, runs)
            stats = [
                self.check_group(report, scenario, target, group)
                for target in task.TARGETS
            ]
            for target, control in zip(task.TARGETS[:2], stats[:2], strict=True):
                time_ratio, request_ratio = [
                    a / b for a, b in zip(stats[2], control, strict=True)
                ]
                self.assertIn(
                    f"| {scenario} | {target} | {time_ratio:.2f}× | {request_ratio:.2f}× |",
                    report,
                )

    def check_world(self, report, scenario, world, runs):
        targets = ("finite", "unpaced", "osprey")
        for i in range(3):
            triple = runs[i * 3 : i * 3 + 3]
            self.assertEqual(
                tuple(r["target"] for r in triple), targets[i:] + targets[:i]
            )
            for row in triple:
                self.assertEqual((row["scenario"], row["world"]), (scenario, world))
                self.check_trial(row)
        sample = runs[0]
        self.assertTrue(task.matches(sample, World(world, 50), scenario))
        for row in runs:
            for key in ("reviewed", "answer", "reason"):
                self.assertEqual(row[key], sample[key])
        self.assertIn(
            f"| {scenario} | {world} | {len(sample['reviewed'])} | {len(sample['answer'])} | {sample['requests']} | {runs[1]['requests']} |",
            report,
        )

    def check_trial(self, row):
        self.assertEqual(row["client"], "dispatch-1")
        self.assertEqual(
            (row["stop"], row["reason"]), ("completed", "diminishing returns")
        )
        self.assertEqual(
            (row["session_count"], row["logins"], row["peak_connections"]), (1, 1, 1)
        )
        self.assertEqual(row["recorded_bytes"], row["body_bytes"])
        self.assertEqual(row["recorded"], row["requests"])
        self.assertEqual(row["consistency_failures"], 0)
        self.assertLessEqual(row["requests"], 64)
        self.assertLess(row["elapsed_ms"], 10000)
        self.assertLess(row["cpu_ms"], 2000)
        self.assertLess(row["peak_kib"], 128 * 1024)
        self.assertLess(row["storage_bytes"], 2 * 1024 * 1024)
        paths = self.expected_paths(row)
        self.assertEqual(row["decisions"], paths)
        self.assertEqual(row["requests"], len(paths) + 3)

    @staticmethod
    def expected_paths(row):
        selected = {entry[1]: entry[2:5] for entry in row["answer"]}
        paths = ["/admin/shipments/"]
        start = 0
        for key, _ in row["reviewed"]:
            while int(key[4:]) > start + 20:
                start += 20
                paths.append(f"/admin/shipments/?cursor={start}")
            if row["target"] == "finite":
                continue
            paths.append("/admin/shipments/" + key)
            if key in selected:
                order, invoice, payment = selected[key]
                paths.extend(
                    [
                        "/admin/orders/" + order,
                        "/admin/invoices/" + invoice,
                        "/admin/payments/" + payment,
                    ]
                )
        return paths

    def check_group(self, report, scenario, target, group):
        runs = [r for r in group if r["target"] == target]
        self.assertEqual(len(runs), 9)
        times = [r["elapsed_ms"] for r in runs]
        counts = [r["requests"] for r in runs]
        prefix = f"| {scenario} | {target} | "
        self.assertIn(
            prefix + f"{median(times):.2f} ({min(times):.2f}–{max(times):.2f}) | "
            f"{median(counts)} ({min(counts)}–{max(counts)}) | {median(r['body_bytes'] for r in runs):,} |",
            report,
        )
        self.assertIn(
            prefix + f"{median(r['worker_cpu_ms'] for r in runs):.2f} | "
            f"{median(r['cpu_ms'] for r in runs):.2f} | {max(r['peak_kib'] for r in runs):,} | {max(r['storage_bytes'] for r in runs):,} |",
            report,
        )
        return median(times), median(counts)
