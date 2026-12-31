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
import sys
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
    if keys.exists() or pub.exists() or any(state_dir.glob("records.jsonl*")):
        raise ValueError("restore the original server key pair before starting")
    private, public = crypto.generate_pem_pair()
    with os.fdopen(
        os.open(keys, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as fh:
        fh.write(private)
    pub.write_text(public)
    os.chmod(keys, 0o600)


def open_recorder(
    state: Path, operator_public: Path, segment_bytes: int, segments: int
) -> "Recorder":
    """Check the signing identity and retained chain before accepting traffic."""
    operator = load_public_key(operator_public)
    generate_server_keys(state)
    recorder = Recorder(
        operator,
        state / "server-key.pem",
        state / "records.jsonl",
        segment_bytes,
        segments,
    )
    if recorder.server_key[:2] != load_public_key(state / "server-pub.pem"):
        raise ValueError("restore the matching server signing key pair")
    return recorder


def record_files(path: Path):
    """Closed segments named by final sequence number, then the active log."""
    yield from sorted(path.parent.glob(path.name + "." + "[0-9]" * 20))
    if path.exists():
        yield path


class Recorder:
    """Appends sealed records to a JSONL file. Thread-safe.

    Records are hash-chained: each sealed envelope carries a monotonically
    increasing ``seq`` and ``prev`` (the ``chain_hash`` of the previous sealed
    record), both covered by the server signature.  Deleting, reordering or
    mutating a line breaks the chain during offline verification.
    """

    GENESIS = "0" * 64

    def __init__(
        self,
        operator_pub: tuple[int, int],
        server_key_pem: Path,
        records_path: Path,
        segment_bytes: int = 16777216,
        segments: int = 8,
    ):
        self.segment_bytes = segment_bytes
        self.segments = segments
        if segments < 2:
            raise ValueError("at least two record segments are required")
        self.fault = records_path.with_suffix(".stopped")
        if self.fault.exists():
            raise OSError("restore storage and acknowledge the recording fault")
        self.failed = False
        self.operator_pub = operator_pub
        self.server_key = crypto.load_private_key(server_key_pem.read_text())
        self.records_path = records_path
        self._lock = threading.Lock()
        self._seq, self._prev = self._load_chain_state()

    def _check_record(self, line: str, seq: int | None, prev: str) -> tuple[int, str]:
        if not line.endswith("\n"):
            raise ValueError("incomplete sealed record")
        sealed = json.loads(line)
        if not isinstance(sealed, dict):
            raise ValueError("invalid sealed record")
        expected_prev: str | None = prev
        if seq is None:
            seq = sealed.get("seq", 1)
            if seq != 1:
                expected_prev = sealed.get("prev")
        if (
            sealed.get("seq", seq) != seq
            or sealed.get("prev", expected_prev) != expected_prev
        ):
            raise ValueError("record sequence or previous hash mismatch")
        crypto.verify_envelope(sealed, self.server_key[:2])
        prev = crypto.chain_hash(sealed)
        seq += 1
        return seq, prev

    def _check_capacity(self, paths):
        self.closed = sum(p != self.records_path for p in paths)
        if self.closed >= self.segments or any(
            p.stat().st_size > self.segment_bytes for p in paths
        ):
            raise OSError("existing records exceed configured capacity")

    def _load_chain_state(self) -> tuple[int, str]:
        """Resume an existing chain after a restart (or start at seq 1)."""
        paths = list(record_files(self.records_path))
        self._check_capacity(paths)
        seq = None
        prev = self.GENESIS
        for path in paths:
            with path.open() as fh:
                for line in fh:
                    seq, prev = self._check_record(line, seq, prev)
            if path != self.records_path and (
                seq is None or not path.name.endswith(f".{seq-1:020d}")
            ):
                raise ValueError("invalid closed segment")
        return seq or 1, prev

    def _append(self, line: bytes, seq: int):
        path = self.records_path
        if len(line) > self.segment_bytes:
            raise OSError("record exceeds segment size")
        if path.exists() and path.stat().st_size + len(line) > self.segment_bytes:
            if self.closed + 1 >= self.segments:
                raise OSError("archive closed segments before restarting")
            path.rename(path.with_name(f"{path.name}.{seq-1:020d}"))
            self.closed += 1
        if self.closed >= self.segments:
            raise OSError("too many stored segments")
        with path.open("ab") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def record(self, event: str, **fields) -> None:
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": event,
            **fields,
        }
        with self._lock:
            if self.failed:
                raise OSError("recording suspended")
            seq, prev = self._seq, self._prev
            sealed = crypto.seal(
                rec,
                self.operator_pub,
                (self.server_key[0], self.server_key[2]),
                seq=seq,
                prev=prev,
            )
            line = json.dumps(sealed, separators=(",", ":")) + "\n"
            try:
                self._append(line.encode(), seq)
            except OSError:
                self.failed = True
                print("Sealed recording unavailable. Check storage.", file=sys.stderr)
                self.fault.touch(mode=0o600)
                raise
            self._seq = seq + 1
            self._prev = crypto.chain_hash(sealed)

    def record_event(self, event: str, **fields) -> None:
        self.record(event, **fields)

    def record_session(
        self, outcome: str, peer: str, account_id: str, duration_ms: int
    ) -> None:
        self.record(
            "auth",
            metrics_version=METRICS_VERSION,
            outcome=outcome,
            peer=peer,
            account_id=account_id,
            duration_ms=duration_ms,
        )
