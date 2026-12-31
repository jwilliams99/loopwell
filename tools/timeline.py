"""Offline per-session timing for verified, decrypted JSONL on stdin."""

import json
import sys
from collections import Counter, defaultdict


def _row(trace, requests):
    requests.sort(key=lambda row: row["started_ms"])
    start = end = requests[0]["started_ms"]
    gaps = []
    paths = []
    for row in requests:
        if paths:
            gaps.append(max(0, row["started_ms"] - end))
        end = max(end, row["started_ms"] + row["duration_ms"])
        paths.append(row["path"])
    return dict(
        trace=trace,
        requests=len(requests),
        span_ms=end - start,
        gaps_ms=gaps,
        distinct_paths=len(set(paths)),
        transitions=[list(pair) for pair in zip(paths, paths[1:])],
        body_bytes=sum(row["bytes"] for row in requests),
        interrupted=sum(row.get("completed") is False for row in requests),
    )


def analyse(events):
    groups = defaultdict(list)
    auth = Counter()
    unassigned = invalid = 0
    for row in events:
        if not isinstance(row, dict) or not isinstance(row.get("event"), str):
            invalid += 1
            continue
        if row["event"] == "auth":
            if row.get("outcome") in ("created", "failed"):
                auth[row["outcome"]] += 1
            else:
                invalid += 1
        elif row["event"] in ("session_limit", "session_expired"):
            auth[row["event"]] += 1
        elif row["event"] == "http-request":
            trace = row.get("trace")
            if not trace:
                unassigned += 1
                continue
            if (
                not isinstance(trace, str)
                or not isinstance(row.get("path"), str)
                or any(
                    type(row.get(k)) is not int or row[k] < 0
                    for k in ("started_ms", "duration_ms", "bytes")
                )
            ):
                invalid += 1
                continue
            groups[trace].append(row)
    return dict(
        sessions=[_row(key, rows) for key, rows in groups.items()],
        login_churn=dict(auth),
        unassigned=unassigned,
        invalid=invalid,
    )


def _lines(stream):
    for line in stream:
        try:
            yield json.loads(line)
        except ValueError:
            yield None


if __name__ == "__main__":
    print(json.dumps(analyse(_lines(sys.stdin)), indent=2))
