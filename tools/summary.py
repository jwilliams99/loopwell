#!/usr/bin/env python3
"""Summarise decrypted ArtexPit records into tarpit metrics.

Input is the plaintext JSONL produced by tools/verify.py (pipe or --in). The
metrics map to the design goal — time-to-abandon and effort spent — not
ArtexPot's hook rate:

    python3 tools/verify.py state/records.jsonl --server-pub state/server-pub.pem \
        --operator-key ~/keys/operator.pem | python3 tools/summary.py

Report measured writes and login attempts separately from legacy declared
lengths and authentication events, which may include duplicate failures.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artexpit.stats import METRICS_VERSION  # noqa: E402


def _valid_fields(rec):
    for name in ("peer", "username", "path"):
        if name in rec and not isinstance(rec[name], str):
            return False
    for name in ("duration_ms", "bytes", "status"):
        if name in rec and (type(rec[name]) is not int or rec[name] < 0):
            return False
    return True


def supported_record(rec: object) -> bool:
    """Keep incomplete measurements and unknown versions out of both totals."""
    if not isinstance(rec, dict) or "error" in rec:
        return False
    if not _valid_fields(rec):
        return False
    if "metrics_version" not in rec:
        return True
    if rec["metrics_version"] != METRICS_VERSION:
        return False
    if rec.get("event") == "http-request":
        return (
            "bytes" in rec
            and "duration_ms" in rec
            and isinstance(rec.get("completed"), bool)
        )
    if rec.get("event") == "auth":
        return rec.get("outcome") in ("created", "failed")
    return True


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
        if reqs > ev["legacy_requests"]:
            print(f"  body bytes written {ev['bytes']:,}")
            print(f"  incomplete replies {ev['incomplete']}")
        if ev["legacy_requests"]:
            print(
                f"  legacy declared    {ev['legacy_bytes']:,} bytes "
                f"({ev['legacy_requests']} requests)"
            )
        print(f"  first/last seen    {ev['first']} → {ev['last']}")
        print(
            f"  total response ms  {sum(durs):,}  (mean {sum(durs) // max(1, len(durs)):,}, "
            f"p50 {percentile(durs, 50):,}, p95 {percentile(durs, 95):,})"
        )
        if ev["has_metrics"]:
            print(f"  auth attempts      {ev['auth_ok']} ok / {ev['auth_fail']} failed")
            print(f"  sessions created   {ev['sessions']}")
            print(
                f"  session ends       {ev['session_expired']} expired / "
                f"{ev['session_limit']} limited"
            )
        if ev["legacy_ok"] or ev["legacy_fail"]:
            print(
                f"  legacy auth events {ev['legacy_ok']} ok / {ev['legacy_fail']} failed"
            )
            print(f"  legacy sessions    {ev['legacy_sessions']} created")
        print(f"  4xx/5xx hits       {ev['errors']}")
        top = ", ".join(f"{p}×{c}" for p, c in Counter(ev["top_paths"]).most_common(8))
        print(f"  top paths          {top}")
        if ev["max_path"]:
            print(f"  deepest request    {ev['max_path']}")
        print()


def _count_request(e, rec, measured):
    e["requests"] += 1
    if measured:
        e["bytes"] += rec["bytes"]
        if not rec["completed"]:
            e["incomplete"] += 1
    else:
        e["legacy_requests"] += 1
        e["legacy_bytes"] += rec.get("bytes", 0) or 0
    e["durations"].append(rec.get("duration_ms", 0) or 0)
    e["top_paths"][rec.get("path", "?")] += 1
    if len(rec.get("path", "")) > len(e["max_path"]):
        e["max_path"] = rec.get("path", "")
    if rec.get("status", 200) >= 400:
        e["errors"] += 1


def _count_auth(e, rec, measured):
    outcome = rec.get("outcome")
    if outcome in ("ok", "created"):
        e["auth_ok" if measured else "legacy_ok"] += 1
        if outcome == "created":
            e["sessions" if measured else "legacy_sessions"] += 1
    else:
        e["auth_fail" if measured else "legacy_fail"] += 1


def _count_event(peers, rec):
    peer = rec.get("peer") or rec.get("username") or "?"
    e = peers[peer]
    e["first"] = e["first"] or rec.get("ts")
    e["last"] = rec.get("ts") or e["last"]
    measured = rec.get("metrics_version") == METRICS_VERSION
    if measured:
        e["has_metrics"] = True
    if rec.get("event") == "http-request":
        _count_request(e, rec, measured)
    elif rec.get("event") == "auth":
        _count_auth(e, rec, measured)
    elif rec.get("event") in ("session_expired", "session_limit"):
        e[rec["event"]] += 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--in", dest="infile", default="-", help="decrypted JSONL (default: stdin)"
    )
    args = ap.parse_args()

    peers: dict[str, dict] = defaultdict(
        lambda: {
            "requests": 0,
            "bytes": 0,
            "durations": [],
            "errors": 0,
            "has_metrics": False,
            "incomplete": 0,
            "session_expired": 0,
            "session_limit": 0,
            "legacy_requests": 0,
            "legacy_bytes": 0,
            "legacy_ok": 0,
            "legacy_fail": 0,
            "legacy_sessions": 0,
            "auth_ok": 0,
            "auth_fail": 0,
            "sessions": 0,
            "top_paths": defaultdict(int),
            "max_path": "",
            "first": None,
            "last": None,
        }
    )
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
        if not supported_record(rec):
            bad += 1
            continue
        total += 1
        _count_event(peers, rec)
    if args.infile != "-":
        stream.close()
    if not peers:
        print("no records", file=sys.stderr)
        return
    summarize(peers)
    print(f"records: {total} (unreadable: {bad})", file=sys.stderr)


if __name__ == "__main__":
    main()
