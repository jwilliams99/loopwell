"""Cross-check runtime configuration and ticket age without loading local state."""

import datetime
import re
import subprocess
import time
from pathlib import Path

declared = set(re.findall(r"^(\w+)=", Path(".env.example").read_text(), re.M))
used = set()
for path in Path("artexpit").glob("*.py"):
    used.update(re.findall(r'(?:env|os.environ.get)\("([A-Z_]+)"', path.read_text()))
compose = set()
for template in (
    "docker-compose.yml",
    "docker-compose.activity.yml",
    "docker-compose.business.yml",
):
    compose.update(re.findall(r"\$\{(\w+)", Path(template).read_text()))
expected = used | compose
errors = []
# One reviewed v1 read-only finding. Require re-review even if the rule persists.
legacy = Path("artexpit/legacy.py").read_text()
if "nosemgrep" in legacy and datetime.date.today() >= datetime.date(2027, 3, 31):
    errors.append("Expired legacy CTR review in artexpit/legacy.py")
if declared != expected:
    errors.append(f"Example configuration mismatch {sorted(declared ^ expected)}")
fixed = {"ARTEXPIT_HOST", "ARTEXPIT_STATE"}
if missing := used - fixed - compose:
    errors.append(f"Missing Compose overrides {sorted(missing)}")
for path in subprocess.check_output(
    ["git", "ls-files", "*.py"], text=True
).splitlines():
    for line, value in enumerate(Path(path).read_text().splitlines(), 1):
        if re.search(r"#\s*(TODO|FIXME|HACK)\b", value):
            blame = subprocess.check_output(
                ["git", "blame", "--porcelain", "-L", f"{line},{line}", path], text=True
            )
            created = int(re.search(r"author-time (\d+)", blame)[1])
            if time.time() - created > 90 * 86400 or not re.search(
                r"#\d+|[A-Z]+-\d+", value
            ):
                errors.append(f"Expired or unticketed work at {path} line {line}")
if errors:
    raise SystemExit("\n".join(errors))
