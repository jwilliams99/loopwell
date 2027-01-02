"""Exercise an isolated CI volume twice, with the application's runtime user."""

import os
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from artexpit import content, crypto, server, stats

if not __debug__:
    raise RuntimeError("Container checks require Python assertions")
assert not any(shutil.which(name) for name in ("cc", "gcc", "g++", "clang"))
with closing(sqlite3.connect(":memory:")) as db:
    assert sqlite3.sqlite_version == "3.55.0"
    enabled = db.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()
    assert enabled == (0,), "FTS5 enabled"
    assert ("fts5",) not in db.execute("PRAGMA module_list")
    try:
        db.execute("CREATE VIRTUAL TABLE temp.probe USING fts5(body)")
    except sqlite3.OperationalError as exc:
        assert str(exc) == "no such module: fts5", exc
    else:
        raise AssertionError("FTS5 unexpectedly available")
print("SQLite", sqlite3.sqlite_version, "without FTS5")

state = Path("/state")
first = sys.argv[1] == "first"
assert os.getuid() != 0, "runtime must be unprivileged"
assert not os.access("/app", os.W_OK), "the application must be read-only"
assert os.access(state, os.W_OK), "state volume must be writable"
assert not (state / "operator.pem").exists()
assert not Path("/app/management").exists()
assert not Path("/app/console").exists()
assert "Apache License" in Path("/app/LICENSE").read_text()
assert "Loopwell" in Path("/app/NOTICE").read_text()
assert "Nginx, Inc." in Path("/app/NGINX-LICENSE").read_text()
if first:
    _, public = crypto.generate_pem_pair(2048)
    (state / "test-public.pem").write_text(public)
cfg = server._config()
recorder = stats.open_recorder(
    state, state / "test-public.pem", cfg["segment_bytes"], cfg["segments"]
)
assert (state / "server-key.pem").stat().st_mode & 0o777 == 0o600
store = server.Store(state, "fixture", content.model_for(cfg))
if first:
    dispatcher = store.provision("a" * 64)
    store.provision("b" * 64)
    store.export(dispatcher, 2)
else:
    dispatcher = store.lookup("a" * 64)
    auditor = store.lookup("b" * 64)
    assert dispatcher.role == "dispatcher" and auditor.role == "auditor"
    job = store.exports(dispatcher.id)[0]["id"]
    assert store.snapshot(dispatcher.id, job)["revision"] == 0
    assert store.snapshot(auditor.id, job) is None
recorder.record("container-test")
assert recorder._load_chain_state()[0] == (2 if first else 3)
print("Volume check passed", sys.argv[1], "UID", os.getuid(), sys.version.split()[0])
