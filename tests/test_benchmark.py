"""Finite control and simulator use the same bounded synthetic client."""

import unittest
from unittest.mock import patch

from tools import benchmark


class Benchmark(unittest.TestCase):
    def setUp(self):
        # Each published trial has a fresh process and its own login window.
        self.enterContext(patch.dict(benchmark.server._ATTEMPTS, clear=True))

    def test_reject_unknown_scenario_before_starting(self):
        for name in ("profile", "shared", "interrupt"):
            self.assertEqual(benchmark.scenario_args(name), ("--scenario", name))
        with self.assertRaisesRegex(ValueError, "scenario"):
            benchmark.scenario_args("other")

    def test_matched_task(self):
        for target in ("finite", "osprey"):
            with self.subTest(target=target):
                row = benchmark.trial(target)
                self.assertEqual(row["stop"], "completed")
                self.assertEqual(row["requests"], 5)
                self.assertEqual(row["logins"], 1)
                self.assertGreater(row["body_bytes"], 0)
                self.assertLess(row["elapsed_ms"], 10000)
                self.assertEqual(row["requests"], row["recorded"])
                self.assertEqual(row["body_bytes"], row["recorded_bytes"])

    def test_stop_before_request_cap(self):
        row = benchmark.trial("finite", budget=2)
        self.assertEqual((row["requests"], row["stop"]), (2, "request cap"))

    def test_concurrent_sessions_and_interrupt(self):
        row = benchmark.trial("osprey", scenario="shared")
        self.assertEqual(row["requests"], 10)
        self.assertEqual(row["recorded"], 10)
        self.assertEqual(row["body_bytes"], row["recorded_bytes"])
        self.assertEqual(row["session_count"], 2)
        self.assertGreater(row["worker_cpu_ms"], 0)
        route = ["/login", "/admin/", "/admin/users/1", "/logout"]
        self.assertEqual(
            row["transitions"], [[list(p) for p in zip(route, route[1:])]] * 2
        )
        self.assertEqual(row["login_churn"], {"created": 2})
        self.assertIn(row["peak_connections"], (1, 2))
        self.assertEqual(row["unassigned"], 2)
        self.assertEqual(row["consistency_failures"], 0)
        interrupted = benchmark.trial("osprey", scenario="interrupt")
        self.assertEqual(interrupted["stop"], "client stopped")
        self.assertEqual(interrupted["recorded"], 3)
        self.assertEqual(interrupted["requests"], 3)
        self.assertEqual(interrupted["session_count"], 1)

    def test_overlap_and_timeline(self):
        from tools.timeline import analyse

        def event(start, path):
            return dict(
                event="http-request",
                trace="fixture",
                started_ms=start,
                duration_ms=10,
                path=path,
                method="GET",
                bytes=12,
                status=200,
                completed=True,
            )

        result = analyse([event(35, "/c"), event(0, "/a"), event(2, "/b"), {}, None])
        row = result["sessions"][0]
        self.assertEqual(row["span_ms"], 45)
        self.assertEqual(row["gaps_ms"], [0, 23])
        self.assertEqual(row["body_bytes"], 36)
        self.assertEqual(row["transitions"], [["/a", "/b"], ["/b", "/c"]])
