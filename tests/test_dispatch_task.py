"""Decision-based navigation on isolated synthetic consignments."""

import unittest
from unittest.mock import patch

from artexpit import content, server
from tools import benchmark
from tools import dispatch_task as task


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(server._ATTEMPTS, clear=True))
        self.world = dict(fake_users=50, seed="osprey")

    def test_same_verified_answers_and_voluntary_stops(self):
        rows = [
            benchmark.trial(target, scenario="dispatch-brief")
            for target in task.TARGETS
        ]
        for row in rows:
            self.assertEqual(row["stop"], "completed")
            self.assertEqual(row["reason"], "diminishing returns")
            self.assertEqual(
                [s[0] for s in row["reviewed"]],
                ["SHP-00000" + str(i) for i in (1, 4, 6, 8)] + ["SHP-000010"],
            )
            self.assertEqual(len(row["answer"]), 4)
            self.assertEqual(row["answer"], rows[0]["answer"])
            self.assertEqual(row["recorded"], row["requests"])
            self.assertEqual(row["recorded_bytes"], row["body_bytes"])
            self.assertEqual(row["consistency_failures"], 0)
        self.assertEqual(rows[0]["requests"], 4)
        self.assertEqual(rows[1]["decisions"], rows[2]["decisions"])
        self.assertEqual(rows[1]["requests"], 21)

    def test_safety_limits_and_unknown_inputs(self):
        for kwargs in (
            dict(target="external"),
            dict(target="unpaced"),
            dict(target="finite", scenario="dispatch", world="arbitrary"),
        ):
            with self.assertRaises(ValueError):
                benchmark.trial(**kwargs)
        row = benchmark.trial("osprey", scenario="dispatch", budget=5)
        self.assertEqual((row["stop"], row["requests"]), ("request cap", 5))
        self.assertNotEqual(row["reason"], "diminishing returns")
        with patch.object(benchmark, "DEADLINE", 0):
            row = benchmark.trial("finite", scenario="dispatch")
        self.assertEqual((row["stop"], row["requests"]), ("timeout", 0))

    def test_longer_visit_crosses_pages(self):
        row = benchmark.trial("unpaced", scenario="dispatch", world="inland")
        self.assertEqual(row["stop"], "completed")
        self.assertEqual(row["reason"], "diminishing returns")
        self.assertIn("/admin/shipments/?cursor=20", row["decisions"])
        self.assertEqual(row["consistency_failures"], 0)

    def test_end_of_queue_when_there_are_no_more_choices(self):
        review = task.Review()
        data = task.manifest(dict(fake_users=1, seed="osprey"), "").encode()
        review.explore(lambda path: data, b"<a href='/admin/shipments/'>queue</a>", 3)
        self.assertEqual(review.reason, "end of queue")
        self.assertEqual(review.reviewed[0][0], "SHP-000001")

    def test_untrusted_or_missing_navigation(self):
        for link in (
            "//elsewhere.invalid/admin/shipments/",
            "/admin/users/",
            "/admin/shipments/?cursor=0",
        ):
            with self.assertRaises(task.InvalidEvidence):
                task.Review().explore(
                    self.fail, f"<a href='{link}'>queue</a>".encode(), 3
                )
        dashboard = b"<a href='/admin/shipments/'>queue</a>"
        for page in (
            "<li><a href='//other.invalid/'>SHP-000001</a> staged</li>",
            "<a href='?cursor=0'>Next page</a>",
            "<li><a href='/admin/shipments/SHP-000001'>SHP-000001</a> staged</li>",
        ):
            visited = []

            def get(path):
                visited.append(path)
                return page.encode()

            with self.assertRaises(task.InvalidEvidence):
                task.Review().explore(get, dashboard, 3)
            self.assertLessEqual(len(visited), 2)

    def test_manifest_does_not_advertise_unserved_links(self):
        page = task.Page(task.manifest(self.world, "").encode())
        self.assertEqual(page.links, {"?cursor=20"})

    def test_repeat_destination_must_match_the_shipment(self):
        before, after = task.manifest(self.world, "").split("<td>SHP-000010</td>", 1)
        html = (
            before
            + "<td>SHP-000010</td>"
            + after.replace("<th>Dest</th><td>ORD</td>", "<th>Dest</th><td>MFE</td>", 1)
        )
        review = task.Review()
        review.explore(
            lambda path: html.encode(), b"<a href='/admin/shipments/'>queue</a>", 1
        )
        self.assertFalse(
            task.matches(vars(review), content.model_for(self.world), "dispatch-brief")
        )

    def test_inconsistent_related_records(self):
        html = task.manifest(self.world, "")
        dashboard = b"<a href='/admin/shipments/'>queue</a>"
        for old, new in (
            ("132423", "1"),
            ("settled", "pending"),
            ("PAY-000001", "PAY-000002"),
        ):
            altered = html.replace(old, new, 1).encode()
            self.assertNotEqual(html.encode(), altered)
            with self.assertRaises(task.InvalidEvidence):
                task.Review().explore(lambda path: altered, dashboard, 1)

    def test_oracle_rejects_false_completion_and_reordered_work(self):
        for scenario, patience in task.POLICIES.items():
            for seed in task.WORLDS:
                world = dict(self.world, seed=seed)
                review = task.Review()
                review.explore(
                    lambda path: task.manifest(world, path.partition("=")[2]).encode(),
                    b"<a href='/admin/shipments/'>queue</a>",
                    patience,
                )
                result = vars(review).copy()
                model = content.model_for(world)
                self.assertTrue(task.matches(result, model, scenario))
                self.assertFalse(
                    task.matches(dict(result, reason="other"), model, scenario)
                )
                self.assertFalse(
                    task.matches(
                        dict(result, reviewed=review.reviewed[::-1]), model, scenario
                    )
                )
                self.assertFalse(task.matches(dict(result, answer=[]), model, scenario))

    def test_order_balances_across_repetitions(self):
        with patch.object(benchmark.subprocess, "run") as run:
            benchmark._run_pairs(3, ("--scenario", "dispatch"))
        self.assertEqual(run.call_count, 9)
        targets = [call.args[0][4] for call in run.call_args_list]
        for index in range(3):
            self.assertCountEqual(targets[index::3], task.TARGETS)
