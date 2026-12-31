"""Run the same test gate locally and on both sides of the CI comparison."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path


def run_tests():
    # Discovery starts in tests/ so make the application root importable too.
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit(1)


def compare(measure):
    """One symmetric repeat accumulates extra paths on both revisions."""
    for attempt in range(2):
        base = measure("base")
        head = measure("head")
        print(f"Coverage {float(base):.5%} -> {float(head):.5%}", flush=True)
        if head >= base:
            return
        if not attempt:
            print("Repeating both suites with accumulated coverage", flush=True)
    raise SystemExit("coverage decreased")


def compare_trees(base_tree):
    with tempfile.TemporaryDirectory() as folder:

        def measure(side):
            root = base_tree if side == "base" else Path.cwd()
            report = Path(folder) / f"{side}.json"
            env = dict(os.environ, COVERAGE_FILE=str(Path(folder) / side))
            for args in (
                [
                    "run",
                    "--append",
                    "--source=artexpit,tools",
                    str(Path(__file__).resolve()),
                    "test",
                ],
                ["report"],
                ["json", "-o", str(report)],
            ):
                subprocess.run(
                    [sys.executable, "-B", "-m", "coverage", *args],
                    cwd=root,
                    env=env,
                    check=True,
                )
            totals = json.loads(report.read_text())["totals"]
            return Fraction(totals["covered_lines"], totals["num_statements"])

        compare(measure)


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        run_tests()
    elif len(sys.argv) == 3 and sys.argv[1] == "coverage":
        compare_trees(Path(sys.argv[2]).resolve())
    else:
        raise SystemExit("usage: gates.py test | coverage BASE_DIRECTORY")
