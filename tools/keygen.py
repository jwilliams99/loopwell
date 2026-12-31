#!/usr/bin/env python3
"""Generate the ArtexPit operator key pair.

Run this on your own machine. The private key stays wherever you put it
(offline); only the public key goes into the repo / onto the server.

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
    if priv_path.exists():
        sys.exit(f"refusing to overwrite {priv_path}")

    print(
        f"generating an RSA-{args.bits} key (pure python; a 4096-bit key "
        "can take a minute or two)..."
    )
    n, e, d = crypto.generate_rsa_key(args.bits)
    p, q = crypto._factor_pair(n, e, d)
    priv_path.write_text(crypto.private_key_pem(n, e, d, p, q))
    pub_path.write_text(crypto.public_key_pem(n, e))
    os.chmod(priv_path, 0o600)
    print(
        f"private key: {priv_path}  (keep offline; never commit, never copy to the server)"
    )
    print(f"public key:  {pub_path}  (safe to commit; point OPERATOR_PUBKEY at it)")


if __name__ == "__main__":
    main()
