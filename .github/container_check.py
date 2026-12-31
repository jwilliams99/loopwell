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
if first:
    _, public = crypto.generate_pem_pair(2048)
    (state / "test-public.pem").write_text(public)
stats.generate_server_keys(state)
assert (state / "server-key.pem").stat().st_mode & 0o777 == 0o600
recorder = stats.Recorder(
    stats.load_public_key(state / "test-public.pem"),
    state / "server-key.pem",
    state / "records.jsonl",
)
store = server.Store(state, "fixture", content.model_for(server._config()))
if first:
    store.provision("a" * 64)
else:
    assert store.lookup("a" * 64).role == "dispatcher"
recorder.record("container-test")
assert recorder._load_chain_state()[0] == (2 if first else 3)
print("Volume check passed", sys.argv[1], "UID", os.getuid(), sys.version.split()[0])
