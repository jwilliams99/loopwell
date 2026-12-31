"""Exercise an isolated CI volume twice, with the application's runtime user."""
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from artexpit import content, crypto, server, stats

state = Path("/state")
first = sys.argv[1] == "first"
assert os.getuid() != 0, "runtime must be unprivileged"
assert not os.access("/app", os.W_OK), "the application must be read-only"
assert os.access(state, os.W_OK), "state volume must be writable"
assert not (state / "operator.pem").exists()
# Exercise the native library on both offline starts.
cipher = AESGCM(AESGCM.generate_key(bit_length=256))
nonce = os.urandom(12)
assert cipher.decrypt(nonce, cipher.encrypt(nonce, b"check", None), None) == b"check"
if first:
    n, e, d = crypto.generate_rsa_key(1024)
    key = state / "server-key.pem"
    key.touch(mode=0o600, exist_ok=False)
    key.write_text(crypto.private_key_pem(n, e, d, *crypto._factor_pair(n, e, d)))
    (state / "server-pub.pem").write_text(crypto.public_key_pem(n, e))
    public, exponent, _ = crypto.generate_rsa_key(1024)
    (state / "test-public.pem").write_text(crypto.public_key_pem(public, exponent))
stats.generate_server_keys(state)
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
