"""Serve only disposable loopback test state to the console browser checks."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from management import api, runtime  # noqa: E402

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch).resolve()
    home = root / "private"
    feed = root / "counters"
    feed.mkdir()
    runtime.initialise(home)
    ready = runtime.prepare(home)
    with api.Server(ready, 0, feed) as server:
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
