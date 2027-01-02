"""Serve only disposable loopback test state to the console browser checks."""

import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from artexpit import activity  # noqa: E402
from management import api, runtime  # noqa: E402

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch).resolve()
    home = root / "private"
    feed = root / "counters"
    feed.mkdir()
    now = int(time.time())
    with patch("artexpit.activity.now", return_value=now - 2100) as clock:
        counts = activity.Counters()
        for minute in range(36):
            clock.return_value = now - (35 - minute) * 60
            for _ in range(5 if minute == 0 else (minute % 3) + 1):
                counts.add(404 if minute % 4 == 0 else 200, 120)
        counts.publish(feed, SimpleNamespace(failed=False))
    runtime.initialise(home)
    ready = runtime.prepare(home)
    with patch("artexpit.activity.now", return_value=now), api.Server(
        ready, 0, feed
    ) as server:
        print(
            json.dumps(
                dict(
                    origin="https://" + server.authority,
                    code=server.service.bootstrap(),
                    certificate=(home / "secrets/local.pem").read_text(),
                )
            ),
            flush=True,
        )
        try:
            server.serve_forever(0.05)
        except KeyboardInterrupt:
            pass
