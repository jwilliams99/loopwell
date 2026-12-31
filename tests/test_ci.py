"""Failure cases for the same gates used by both hosted Python jobs."""

import runpy
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import Mock, patch

GATES = Path(__file__).resolve().parents[1] / ".github/gates.py"


class QualityGates(unittest.TestCase):
    def setUp(self):
        # Synthetic comparison output must not be mistaken for the CI result.
        self.enterContext(patch("builtins.print"))

    def test_test_runner_rejects_skips_and_failures(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        tests = folder / "tests"
        tests.mkdir()
        for statement, success in (
            ("pass", True),
            ("self.skipTest('fixture')", False),
            ("self.fail()", False),
        ):
            (tests / "test_example.py").write_text(
                "import unittest\nclass Example(unittest.TestCase):\n"
                f"    def test_example(self):\n        {statement}\n"
            )
            result = subprocess.run(
                [sys.executable, "-B", GATES, "test"],
                cwd=folder,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_exact_coverage_comparison(self):
        check = runpy.run_path(str(GATES))["compare"]
        measure = Mock(side_effect=[Fraction(90001, 100000), Fraction(9, 10)] * 2)
        with self.assertRaisesRegex(SystemExit, "coverage decreased"):
            check(measure)
        self.assertEqual(measure.call_count, 4)

    def test_coverage_repeats_both_sides_only_on_a_drop(self):
        check = runpy.run_path(str(GATES))["compare"]
        measure = Mock(
            side_effect=[
                Fraction(9, 10),
                Fraction(8, 10),
                Fraction(9, 10),
                Fraction(9, 10),
            ]
        )
        check(measure)
        self.assertEqual(
            [call.args[0] for call in measure.call_args_list], ["base", "head"] * 2
        )
        measure = Mock(side_effect=[Fraction(8, 10), Fraction(9, 10)])
        check(measure)
        self.assertEqual(measure.call_count, 2)
