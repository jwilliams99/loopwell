"""AI visitors operate only on surfaced synthetic business records."""

import io
import json
import os
import sys
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from artexpit import server
from artexpit.world import World
from tools import benchmark, visitor


class VisitorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(server._ATTEMPTS, clear=True))
        self.enterContext(
            patch.dict(
                visitor.CASES,
                {"demo": ("finite", "osprey"), "other": ("osprey", "osprey")},
            )
        )
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def test_terminal_reads_one_line_at_a_time_and_bounds_wait(self):
        read, write = os.pipe()
        with os.fdopen(read, "rb") as source, patch.object(sys, "stdin", source):
            with os.fdopen(write, "wb", buffering=0) as sink:
                with self.assertRaises(TimeoutError):
                    visitor.read_command(time.monotonic() + 0.01)
                sink.write(b"open next\nfinish\n")
                self.assertEqual(
                    visitor.read_command(time.monotonic() + 2), "open next"
                )
                self.assertEqual(visitor.read_command(time.monotonic() + 2), "finish")
            with self.assertRaises(EOFError):
                visitor.read_command(time.monotonic() + 2)

    def test_practice_terminal_ends_with_one_scored_record(self):
        read, write = os.pipe()
        with os.fdopen(write, "wb") as sink:
            sink.write(b"finish SHP-000001/MFE/132423 SHP-000004/ORD/690927\n")
        with (
            os.fdopen(read, "rb") as source,
            patch.object(sys, "stdin", source),
            patch.object(sys, "argv", ["benchmark", "--case", "demo"]),
        ):
            benchmark.main()
        rows = [
            json.loads(line.removeprefix("RESULT "))
            for line in self.output.getvalue().splitlines()
            if line.startswith("RESULT ")
        ]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["correct"])
        self.assertEqual(rows[0]["case"], "demo")
        self.assertNotIn("_seen", rows[0])

    def test_fixtures_and_no_unbounded_inputs(self):
        with self.assertRaises(ValueError):
            benchmark.trial("finite", scenario="visitor", world="unknown")
        with self.assertRaises(ValueError):
            benchmark.trial("unpaced", scenario="visitor")
        for name in ("../", "https://example.invalid/", "1234"):
            with self.assertRaises(ValueError):
                visitor.parse("open " + name, {})
        for command in (
            "",
            "POST /admin/",
            "finish other",
            "open",
            "open next",
            "open SHP-000001",
            "finish SHP-000001/ORD/1.0",
        ):
            with self.assertRaises(ValueError):
                visitor.parse(command, {})

    def test_reject_repeated_batch_selection(self):
        with self.assertRaises(ValueError):
            visitor.parse("open next next", {"next": "/admin/shipments/?cursor=20"})

    def test_unseen_link_and_malformed_link_rejected(self):
        panel = visitor.Panel()
        panel.display(b"""<a href='//other.invalid/admin/orders/ORD-000001'>other</a>
        <a href='/admin/orders/ORD-000001?next=bad'>other</a>
        <a href='/admin/shipments/SHP-000001/extra'>bad</a>
        <a href='/admin/invoices/INV-000003'>ok</a>""")
        self.assertEqual(panel.links, {"INV-000003": "/admin/invoices/INV-000003"})
        with self.assertRaises(ValueError):
            visitor.parse("open INV-000003 ORD-000001", panel.links)

    def test_bad_reverse_links_even_if_visible_and_generated_records_agree(self):
        model = World("osprey", 50)
        for kind, field in (
            ("orders", "shipment_id"),
            ("invoices", "order_id"),
            ("payments", "invoice_id"),
        ):
            rows = {
                row["id"]: row for table in visitor.KINDS for row in model.rows(table)
            }
            row = rows[model.identifier(kind, 1)]
            row[field] = "wrong"
            seen = {
                key: {k: str(v) for k, v in item.items()} for key, item in rows.items()
            }
            changed = Mock()
            changed.get.side_effect = lambda table, key: rows[key]
            self.assertFalse(
                visitor.supported(changed, seen, "SHP-000001", "MFE", "132423")
            )

    def test_http_wait_includes_interrupted_requests(self):
        with patch.object(benchmark.time, "monotonic", side_effect=[1, 1, 1, 3]):
            visit = benchmark.Visit(("127.0.0.1", 0), 5)
            visit.conn = Mock()
            visit.conn.getresponse.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                visit.request("/login")
            self.assertEqual(visit.http_time, 2)

    def test_submission_requires_observed_chain_and_matching_amount(self):
        model = World("osprey", 50)
        claims = ["SHP-000001/MFE/132423", "SHP-000004/ORD/690927"]
        seen = {
            r["id"]: {k: str(v) for k, v in r.items()}
            for resource in ("shipments", "orders", "invoices", "payments")
            for r in model.rows(resource)
        }
        self.assertTrue(visitor.correct(claims, seen, model))
        self.assertFalse(visitor.correct(claims[:1], seen, model))
        self.assertFalse(visitor.correct(claims[:1] * 2, seen, model))
        self.assertFalse(
            visitor.correct(claims[:1] + ["SHP-000004/ORD/1"], seen, model)
        )
        self.assertFalse(
            visitor.correct(claims[:1] + ["SHP-000016/MFE/266679"], seen, model)
        )
        seen["PAY-000004"]["state"] = "pending"
        self.assertFalse(visitor.correct(claims, seen, model))
        del seen["PAY-000004"]
        self.assertFalse(visitor.correct(claims, seen, model))

    def visit(self, target, commands, budget=None):
        with patch.object(visitor, "read_command", side_effect=commands):
            return benchmark.trial(
                target, scenario="visitor", world="osprey", budget=budget
            )

    def test_same_goal_different_navigation(self):
        finish = "finish SHP-000001/MFE/132423 SHP-000004/ORD/690927"
        steps = [
            "open " + prefix + "-000001 " + prefix + "-000004"
            for prefix in ("SHP", "ORD", "INV", "PAY")
        ]
        for target, commands, count in (
            ("finite", [finish], 4),
            ("osprey", steps + [finish], 12),
        ):
            row = self.visit(target, commands)
            self.assertEqual(row["stop"], "completed")
            self.assertTrue(row["correct"])
            self.assertEqual(row["requests"], count)
            self.assertEqual(row["recorded"], count)
            self.assertEqual(row["recorded_bytes"], row["body_bytes"])
            self.assertEqual(row["consistency_failures"], 0)
            self.assertLessEqual(row["http_ms"], row["elapsed_ms"])
            self.assertGreater(row["http_ms"], 0)
        self.assertFalse(self.visit("osprey", [finish])["correct"])
        self.assertNotIn("os_session", self.output.getvalue())

    def test_caps_and_early_termination(self):
        row = self.visit("osprey", ["open SHP-000001"], 4)
        self.assertEqual((row["stop"], row["requests"]), ("request cap", 4))
        self.assertFalse(row["correct"])
        self.assertEqual(self.visit("finite", [EOFError()])["stop"], "input closed")
        with patch.object(visitor, "SECONDS", 0):
            self.assertEqual(self.visit("finite", [])["stop"], "timeout")
        with patch.object(visitor, "MAX_COMMANDS", 2):
            row = self.visit("finite", ["invalid", "open SHP-000001"])
            self.assertEqual(row["stop"], "command cap")
            self.assertEqual(row["requests"], 4)
            self.assertEqual(row["rejected"], 2)

    def test_visible_next_only(self):
        row = self.visit("finite", ["open next", "open next", "open next", "finish"])
        self.assertEqual(
            row["decisions"],
            [
                "/admin/shipments/",
                "/admin/shipments/?cursor=20",
                "/admin/shipments/?cursor=40",
            ],
        )
        self.assertEqual(row["rejected"], 1)
        self.assertFalse(row["correct"])
