#!/usr/bin/env python3
"""Generate the ArtexPit operator key pair.

Run this on your own machine. The private key stays wherever you put it
(offline); only the public key goes onto the server.

    python3 tools/keygen.py --out-dir ~/keys/artexpit
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artexpit import crypto  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="./keys", help="directory for the key files")
    ap.add_argument("--name", default="operator", help="base name for the files")
    ap.add_argument("--bits", type=int, default=4096)
    args = ap.parse_args()

    out = Path(args.out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    priv_path = out / f"{args.name}.pem"
    pub_path = out / f"{args.name}-pub.pem"
    if priv_path.exists() or pub_path.exists():
        sys.exit("refusing to overwrite an existing key")

    print(f"generating an RSA-{args.bits} key...")
    private, public = crypto.generate_pem_pair(args.bits)
    with os.fdopen(
        os.open(priv_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as fh:
        fh.write(private)
    with pub_path.open("x") as fh:
        fh.write(public)
    print(f"private key: {priv_path} (keep offline)")
    print(f"public key: {pub_path} (point OPERATOR_PUBKEY at it)")


if __name__ == "__main__":
    main()
