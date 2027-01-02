"""Run the same test gate locally and on both sides of the CI comparison."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path


def check_lock(data):
    """Allow only exact PyPI releases and SHA-256 hashes, including continuations."""
    entries = data.replace("\\\n", " ").splitlines()
    pattern = (
        r"[a-z0-9][a-z0-9._-]*==[0-9]+(?:\.[0-9]+)*(?: +--hash=sha256:[0-9a-f]{64})+"
    )
    if not entries or not all(re.fullmatch(pattern, line) for line in entries):
        raise ValueError("expected an exact version and SHA-256 wheel hashes per entry")


def check_dependencies():
    check_lock(Path("requirements.txt").read_text())
    developer = Path(".github/requirements.txt").read_text()
    check_lock(developer)
    dockerfile = Path("Dockerfile").read_text()
    pip = re.search(r"^pip==(\S+) (.*)$", developer.replace("\\\n", " "), re.M)
    if not pip or not any(
        f"ADD --checksum=sha256:{digest} " in dockerfile
        and f"/pip-{pip[1]}-py3-none-any.whl /pip.whl" in dockerfile
        for digest in re.findall("sha256:([0-9a-f]+)", pip[2])
    ):
        raise ValueError("align the Docker build wheel with the audited pip pin")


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
            sources = ["artexpit", "tools"]
            sources.extend(
                name for name in ("release", "management") if (root / name).is_dir()
            )
            for args in (
                [
                    "run",
                    "--append",
                    "--source=" + ",".join(sources),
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
    elif sys.argv[1:] == ["locks"]:
        check_dependencies()
    elif len(sys.argv) == 3 and sys.argv[1] == "coverage":
        compare_trees(Path(sys.argv[2]).resolve())
    else:
        raise SystemExit("usage: gates.py test | locks | coverage BASE_DIRECTORY")
