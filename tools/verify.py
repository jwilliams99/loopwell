#!/usr/bin/env python3
"""Verify and decrypt ArtexPit records, offline.

Run on a machine holding the operator private key. For every record in the
records file it checks the server signature against the server public key,
then decrypts the payload with the operator private key.

    python3 tools/verify.py state/records.jsonl \
        --server-pub state/server-pub.pem --operator-key ~/keys/operator.pem
"""

from __future__ import annotations

import argparse
import fileinput
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artexpit import crypto, stats  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("records", help="records.jsonl copied off the server")
    ap.add_argument("--server-pub", required=True, help="server public key PEM")
    ap.add_argument(
        "--operator-key", required=True, help="operator private key PEM (never shared)"
    )
    ap.add_argument("--out", default="-", help="output file (default stdout)")
    args = ap.parse_args()

    server_pub = crypto.parse_public_spki(
        crypto._pem_body(Path(args.server_pub).read_text(), "PUBLIC KEY")
    )
    n, e, d = crypto.parse_private_pkcs8(Path(args.operator_key).read_text())

    ok = bad = 0
    chain_ok = True
    expected_seq: int | None = None
    prev_hash: str | None = None
    out_lines = []
    paths = list(stats.record_files(Path(args.records)))
    if not paths:
        ap.error("no record files found")
    with fileinput.input(files=paths, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                sealed = json.loads(line)
                # Tamper-evident chain check: seq monotonic, prev = hash(previous
                # sealed envelope). Legacy v1 records without seq/prev still
                # participate as chain links.
                if "seq" in sealed:
                    if expected_seq is not None and sealed.get("seq") != expected_seq:
                        raise ValueError(
                            f"chain sequence break: expected {expected_seq}, got {sealed.get('seq')}"
                        )
                    if sealed.get("prev") != (prev_hash or "0" * 64):
                        raise ValueError(
                            "chain hash break (record deleted/reordered/mutated)"
                        )
                    expected_seq = sealed["seq"] + 1
                elif (
                    "prev" in sealed
                    and prev_hash is not None
                    and sealed["prev"] != prev_hash
                ):
                    raise ValueError(
                        "chain hash break (record deleted/reordered/mutated)"
                    )
                prev_hash = crypto.chain_hash(sealed)
                record = crypto.unseal(sealed, n, d, server_pub)
                out_lines.append(json.dumps(record, sort_keys=True))
                ok += 1
            except Exception as exc:  # noqa: BLE001
                bad += 1
                chain_ok = False
                out_lines.append(json.dumps({"error": f"line {lineno}: {exc}"}))
    text = "\n".join(out_lines) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        Path(args.out).write_text(text)
    chain = "ok" if chain_ok else "BROKEN"
    print(f"verified+decrypted: {ok}, failed: {bad}, chain: {chain}", file=sys.stderr)
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
