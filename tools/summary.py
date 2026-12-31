#!/usr/bin/env python3
"""Summarize decrypted ArtexPit records into tarpit metrics.

Input is the plaintext JSONL produced by tools/verify.py (pipe or --in). The
metrics map to the design goal — time-to-abandon and effort spent — not
ArtexPot's hook rate:

    python3 tools/verify.py state/records.jsonl --server-pub state/server-pub.pem \
        --operator-key ~/keys/operator.pem | python3 tools/summary.py

Per peer (attacker) it reports: requests, wall-clock span, total and mean
response duration, p50/p95 duration, top paths, auth attempts, session
lifetime, and bytes served — the "actions spent" proxy.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict


def percentile(values: list[int], p: float) -> int:
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, int(len(s) * p / 100))
    return s[idx]


def summarize(peers: dict) -> None:
    for peer, ev in sorted(peers.items(), key=lambda kv: -kv[1]["requests"]):
        reqs = ev["requests"]
        durs = ev["durations"]
        print(f"peer {peer}")
        print(f"  requests           {reqs}")
        print(f"  bytes served       {ev['bytes']:,}")
        print(f"  first/last seen    {ev['first']} → {ev['last']}")
        print(f"  total response ms  {sum(durs):,}  (mean {sum(durs) // max(1, len(durs)):,}, "
              f"p50 {percentile(durs, 50):,}, p95 {percentile(durs, 95):,})")
        print(f"  auth attempts      {ev['auth_ok']} ok / {ev['auth_fail']} failed")
        print(f"  sessions created   {ev['sessions']}")
        print(f"  4xx/5xx hits       {ev['errors']}")
        top = ", ".join(f"{p}×{c}" for p, c in Counter(ev["top_paths"]).most_common(8))
        print(f"  top paths          {top}")
        if ev["max_path"]:
            print(f"  deepest request    {ev['max_path']}")
        print()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="infile", default="-",
                    help="decrypted JSONL (default: stdin)")
    args = ap.parse_args()

    peers: dict[str, dict] = defaultdict(lambda: {
        "requests": 0, "bytes": 0, "durations": [], "errors": 0,
        "auth_ok": 0, "auth_fail": 0, "sessions": 0,
        "top_paths": defaultdict(int), "max_path": "",
        "first": None, "last": None,
    })
    stream = sys.stdin if args.infile == "-" else open(args.infile)
    total = bad = 0
    for line in stream:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if "error" in rec:
            bad += 1
            continue
        total += 1
        peer = rec.get("peer") or rec.get("username") or "?"
        e = peers[peer]
        e["first"] = e["first"] or rec.get("ts")
        e["last"] = rec.get("ts") or e["last"]
        if rec.get("event") == "http-request":
            e["requests"] += 1
            e["bytes"] += rec.get("bytes", 0) or 0
            e["durations"].append(rec.get("duration_ms", 0) or 0)
            e["top_paths"][rec.get("path", "?")] += 1
            if len(rec.get("path", "")) > len(e["max_path"]):
                e["max_path"] = rec.get("path", "")
            if rec.get("status", 200) >= 400:
                e["errors"] += 1
        elif rec.get("event") == "auth":
            outcome = rec.get("outcome")
            if outcome in ("ok", "created"):
                e["auth_ok"] += 1
                if outcome == "created":
                    e["sessions"] += 1
            else:
                e["auth_fail"] += 1
    if args.infile != "-":
        stream.close()
    if not peers:
        print("no records", file=sys.stderr)
        return
    summarize(peers)
    print(f"records: {total} (unreadable: {bad})", file=sys.stderr)


if __name__ == "__main__":
    main()
