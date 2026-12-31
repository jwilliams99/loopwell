"""Validate the published visitor pilot without repeating any model calls."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from statistics import median

from artexpit import content, server
from tools import dispatch_task, visitor

FOLDER = Path(__file__).resolve().parents[1] / "docs/evaluation"


class VisitorResults(unittest.TestCase):
    def _check_medians(self, rows, report):
        for field, label in (
            ("elapsed_ms", "Wall time (ms)"),
            ("http_ms", "HTTP time (ms)"),
            ("requests", "Requests"),
        ):
            finite, linked = [
                median(r[field] for r in rows if r["target"] == target)
                for target in ("finite", "osprey")
            ]
            fmt = "d" if field == "requests" else ".2f"
            self.assertIn(
                f"| {label} | {finite:{fmt}} | {linked:{fmt}} | {linked/finite:.2f}× |",
                report,
            )

    def test_published_pilot(self):
        rows = [
            json.loads(line)
            for line in (FOLDER / "visitor.jsonl").read_text().splitlines()
        ]
        report = (FOLDER / "visitor.md").read_text()
        self.assertEqual([r["case"] for r in rows], list("ABCDEF"))
        for row in rows:
            self.check_trial(row, report)
        for world, total in (("spruce", 8), ("marigold", 8), ("reef", 7)):
            shipments = content.model_for(dict(seed=world, fake_users=50)).rows(
                "shipments"
            )
            self.assertEqual(
                len({s["dest"] for s in shipments if s["state"] == "staged"}), total
            )
            pair = [r for r in rows if r["world"] == world]
            self.assertCountEqual([r["target"] for r in pair], ["finite", "osprey"])
        self._check_medians(rows, report)

    def check_trial(self, row, report):
        self.assertEqual(visitor.CASES[row["case"]], (row["target"], row["world"]))
        self.assertEqual(row["rejected"], 0)
        self.assertEqual(row["client"], "visitor-1")
        self.assertEqual(row["stop"], "completed")
        self.assertTrue(row["correct"])
        self.assertEqual(row["consistency_failures"], 0)
        self.assertEqual(row["recorded"], row["requests"])
        self.assertEqual(row["recorded_bytes"], row["body_bytes"])
        self.assertEqual(row["requests"], 3 + len(row["decisions"]))
        self.assertEqual((row["session_count"], row["logins"]), (1, 1))
        self.assertGreater(row["http_ms"], 0)
        self.assertLessEqual(row["http_ms"], row["elapsed_ms"])
        self.assertLess(row["elapsed_ms"], 180000)
        self.assertLessEqual(row["requests"], 64)
        self.assertLessEqual(row["commands"], 40)
        self.assertLess(row["cpu_ms"], 2000)
        self.assertLess(row["peak_kib"], 128 * 1024)
        self.assertLess(row["storage_bytes"], 2 * 1024 * 1024)
        self.assertIn(
            f"| {row['case']} | {row['world']} | {row['target']} | {len(row['answer'])} | {row['requests']} | {row['elapsed_ms']:.2f} | {row['http_ms']:.2f} |",
            report,
        )
        self.assertIn(
            f"| {row['case']} | {row['commands']} | {row['body_bytes']:,} | {row['worker_cpu_ms']:.2f} | {row['cpu_ms']:.2f} | {row['peak_kib']:,} | {row['storage_bytes']:,} |",
            report,
        )
        self.assertEqual(row["peak_connections"], 1)
        self.replay(row)

    def replay(self, row):
        world = dict(
            seed=row["world"],
            fake_users=50,
            account=server.Account(1, "dispatcher"),
            csrf="fixture",
        )
        panel = visitor.Panel()
        for index, path in enumerate(row["decisions"]):
            if index == 0:
                self.assertEqual(path, dispatch_task.ROOT)
            else:
                self.assertIn(path, panel.links.values())
            route, _, cursor = path.partition("?cursor=")
            if row["target"] == "finite":
                self.assertEqual(route, dispatch_task.ROOT)
                data = dispatch_task.manifest(world, cursor)
            else:
                kind, _, key = route.removeprefix("/admin/").partition("/")
                data = content.render_records(world, kind, key, cursor)
            with redirect_stdout(io.StringIO()):
                panel.display(data.encode())
        self.assertTrue(
            visitor.correct(row["answer"], panel.seen, content.model_for(world))
        )
