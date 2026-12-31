"""Stats recording for ArtexPit.

Records are appended to a JSONL file in the state directory. Each line is a
sealed record: encrypted to the operator's RSA-4096 public key, signed by the
server's RSA-4096 key. Neither the repo nor the server ever holds the operator
private key, so record contents are unreadable on the server; the server
signature lets the operator prove integrity and origin of the stream later.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from . import crypto

# Version of the measurement fields inside the sealed payload.
METRICS_VERSION = 2


def _read_pem(path: Path) -> tuple[bytes, str]:
    data = path.read_bytes()
    text = data.decode()
    return data, text


def load_public_key(path: Path) -> tuple[int, int]:
    """Load an RSA public key PEM into (n, e)."""
    der = crypto._pem_body(Path(path).read_text(), "PUBLIC KEY")
    return crypto.parse_public_spki(der)


def generate_server_keys(state_dir: Path) -> None:
    """Create the server RSA-4096 key pair on first start."""
    keys = state_dir / "server-key.pem"
    pub = state_dir / "server-pub.pem"
    if keys.exists() and pub.exists():
        return
    n, e, d = crypto.generate_rsa_key(4096)
    p, q = crypto._factor_pair(n, e, d)
    keys.write_text(crypto.private_key_pem(n, e, d, p, q))
    pub.write_text(crypto.public_key_pem(n, e))
    os.chmod(keys, 0o600)


class Recorder:
    """Appends sealed records to a JSONL file. Thread-safe.

    Records are hash-chained: each sealed envelope carries a monotonically
    increasing ``seq`` and ``prev`` (the ``chain_hash`` of the previous sealed
    record), both covered by the server signature.  Deleting, reordering or
    mutating a line breaks the chain during offline verification.
    """

    GENESIS = "0" * 64

    def __init__(self, operator_pub: tuple[int, int], server_key_pem: Path,
                 records_path: Path):
        self.operator_pub = operator_pub
        self.server_key = crypto.parse_private_pkcs8(server_key_pem.read_text())
        self.records_path = records_path
        self._lock = threading.Lock()
        self._seq, self._prev = self._load_chain_state()

    def _load_chain_state(self) -> tuple[int, str]:
        """Resume an existing chain after a restart (or start at seq 1)."""
        if not self.records_path.exists():
            return 1, self.GENESIS
        last = None
        count = 0
        try:
            with self.records_path.open() as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        count += 1
                        last = line
            if last is None:
                return 1, self.GENESIS
            sealed = json.loads(last)
            seq = int(sealed["seq"]) + 1 if "seq" in sealed else count + 1
            return seq, crypto.chain_hash(sealed)
        except (OSError, ValueError, KeyError, TypeError):
            return 1, self.GENESIS

    def record(self, event: str, **fields) -> None:
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "event": event, **fields}
        with self._lock:
            seq, prev = self._seq, self._prev
            sealed = crypto.seal(rec, self.operator_pub,
                                 (self.server_key[0], self.server_key[2]),
                                 seq=seq, prev=prev)
            line = json.dumps(sealed, separators=(",", ":")) + "\n"
            with self.records_path.open("a") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            self._seq = seq + 1
            self._prev = crypto.chain_hash(sealed)

    def record_event(self, event: str, **fields) -> None:
        self.record(event, **fields)

    def record_session(self, outcome: str, peer: str, username: str, duration_ms: int) -> None:
        self.record("auth", metrics_version=METRICS_VERSION, outcome=outcome,
                    peer=peer, username=username, duration_ms=duration_ms)
