"""Exercise an isolated CI volume twice, with the application's runtime user."""
import os
import sys
from pathlib import Path

from artexpit import content, crypto, server, stats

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
