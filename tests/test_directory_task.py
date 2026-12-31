"""Exercise the same role lookup against both temporary fixtures."""

import unittest
from unittest.mock import patch

from tools import benchmark
from tools import directory_task as task


class DirectoryTask(unittest.TestCase):
    def setUp(self):
        # Each published trial has a fresh process and its own login window.
        self.enterContext(patch.dict(benchmark.server._ATTEMPTS, clear=True))

    def test_answer_and_cost_depend_on_evidence(self):
        for target, scenario, employee, role, count in (
            ("finite", "browse", 115, "dispatcher", 4),
            ("finite", "lookup", 75, "billing", 4),
            ("osprey", "lookup", 25, "auditor", 4),
            ("osprey", "lookup", 115, "dispatcher", 5),
            ("osprey", "browse", 115, "dispatcher", 6),
        ):
            with self.subTest(target=target, scenario=scenario, employee=employee):
                row = benchmark.trial(target, scenario=scenario, employee=employee)
                self.assertEqual(row["stop"], "completed")
                self.assertEqual(row["answer"], role)
                self.assertEqual(row["employee"], employee)
                self.assertEqual(row["requests"], count)
                self.assertEqual(row["requests"], row["recorded"])
                self.assertEqual(row["body_bytes"], row["recorded_bytes"])
                self.assertEqual(row["consistency_failures"], 0)
                self.assertEqual(len(row["decisions"]), count - 3)
                if count == 5:
                    self.assertEqual(row["decisions"][-1], "/admin/users/?q=115")

    def test_no_evidence_or_unsafe_navigation(self):
        invalid = b"""<a href='//other.invalid/admin/users/'>Users</a>
        <a href='https://other.invalid/admin/users/?page=2'>next</a>
        <form action='//other.invalid/' method='get'><input name='q'></form>
        <a href='/admin/users/?page=1'>next</a>
        <table><tr><td>115</td><td>Employee</td><td>wrong</td></tr></table>"""
        for page in (invalid, b"", b"<a href='/admin/users/'>again</a>"):
            with self.subTest(page=page):
                seen = []

                def get(path):
                    seen.append(path)
                    return page

                answer = task.lookup(
                    get, b"<a href='/admin/users/'>Users</a>", 115, "lookup"
                )
                self.assertIsNone(answer)
                self.assertEqual(seen, [task.DIRECTORY])

    def test_reject_ambiguous_rows_and_foreign_dashboard(self):
        link = b"<a href='/admin/users/'>Users</a>"
        table = task.finite_table(dict(fake_users=120)).encode()
        self.assertIsNone(task.lookup(lambda _: table * 2, link, 25, "browse"))
        foreign = b"<a href='//other.invalid/admin/users/'>Users</a>"
        self.assertIsNone(task.lookup(self.fail, foreign, 25, "browse"))
        with self.assertRaises(ValueError):
            task.lookup(self.fail, link, 25, "other")

    def test_wrong_answer_cannot_complete(self):
        with patch.object(task, "lookup", return_value="wrong"):
            result = benchmark.trial("finite", scenario="lookup", employee=25)
        self.assertEqual(result["stop"], "inconsistent response")
        self.assertGreater(result["consistency_failures"], 0)

    def test_stop_conditions(self):
        with self.assertRaises(ValueError):
            benchmark.trial("finite", scenario="lookup", employee=9999)
        capped = benchmark.trial("osprey", budget=4, scenario="browse", employee=115)
        self.assertEqual((capped["stop"], capped["requests"]), ("request cap", 4))
        with patch.object(task, "lookup", return_value=None):
            missing = benchmark.trial("finite", scenario="lookup", employee=25)
        self.assertEqual(missing["stop"], "missing evidence")
        with patch.object(benchmark, "DEADLINE", 0):
            late = benchmark.trial("finite", scenario="lookup", employee=25)
        self.assertEqual((late["stop"], late["requests"]), ("timeout", 0))
