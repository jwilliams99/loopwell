"""Finite control and simulator use the same bounded synthetic client."""
import unittest

from tools import benchmark


class Benchmark(unittest.TestCase):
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
