"""Check a private Loopwell candidate against a separately trusted key and commit."""

import argparse
import hashlib
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FILES = (
    "commit",
    "scanner.txt",
    "arm64.tar",
    "arm64.cdx.json",
    "arm64.scan.json",
    "amd64.tar",
    "amd64.cdx.json",
    "amd64.scan.json",
)


CONSOLE = ("commit", "operator.tar", "simulator.tar", "console.cdx.json")


def inventory(folder: Path, *, console=False) -> bytes:
    lines = []
    for name in CONSOLE if console else FILES:
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"missing or invalid {name}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {name}\n")
    return "".join(lines).encode("ascii")


def check(
    folder: Path, public: Ed25519PublicKey, commit: str, *, console=False
) -> None:
    manifest = (folder / "SHA256SUMS").read_bytes()
    public.verify((folder / "SHA256SUMS.sig").read_bytes(), manifest)
    if manifest != inventory(folder, console=console):
        raise ValueError("candidate contents differ from signed checksums")
    if (folder / "commit").read_bytes() != (commit + "\n").encode("ascii"):
        raise ValueError("unexpected source revision")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("trusted_public_key", type=Path)
    parser.add_argument("commit")
    parser.add_argument("--console", action="store_true")
    args = parser.parse_args()
    try:
        key = serialization.load_pem_public_key(args.trusted_public_key.read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("expected an Ed25519 public key")
        check(args.folder, key, args.commit, console=args.console)
    except (InvalidSignature, ValueError, OSError) as exc:
        sys.exit(f"Candidate rejected ({str(exc) or type(exc).__name__})")
    print("Local candidate signature, revision and contents verified")


if __name__ == "__main__":
    main()
