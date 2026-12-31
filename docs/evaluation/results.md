# Standalone Osprey evaluation

**Decision on 31 December 2026 — revise the evaluation before expanding.**
The standalone simulator passed the consistency and resource checks for this
task. The measured ratios fall short of the 10× target for both time and
requests. Keep additional site templates on hold. The optional edge study
needs a separate decision. No production systems or autonomous agents
participated.

## Completed profile task

| Comparison | Median elapsed | Median requests | Interpretation |
| --- | ---: | ---: | --- |
| Current Osprey / current finite control | **2.80×** | **1.00×** | Distance from the roadmap target on the same task |
| Current Osprey / corrected v1 | **1.34×** | **1.00×** | Change since the foundations phase |

The scripted visitor made exactly five requests to sign in, visit the
dashboard, read employee 1's role and sign out. A fixed path cannot test
whether a visitor chooses to explore additional links. Slowing each reply
cannot increase this client's request count. A future evaluation should use
a bounded client that can choose when it has enough information. Until then,
autonomous duration and request ratios are unavailable.

## Observations

Elapsed times are medians with minimum and maximum in milliseconds.
Each row is a separate set of runs. A shared run has two simultaneous
clients on one IP. An interrupted run ends deliberately after the dashboard.
Neither group contributes to the ordinary profile comparison.

| Revision and task | Runs | Median elapsed (range) | Requests | Body bytes | Stop |
| --- | ---: | ---: | ---: | ---: | --- |
| Earlier finite, profile | 5 | 37.70 (35.52–71.43) | 5 | 127 | Completed |
| Corrected v1, profile | 5 | 148.14 (141.95–158.36) | 5 | 4,770 | Completed |
| Current finite, profile | 5 | 70.80 (54.59–93.27) | 5 | 127 | Completed |
| Current Osprey, profile | 5 | 198.05 (166.23–229.64) | 5 | 5,632 | Completed |
| Current finite, shared | 3 | 109.66 (89.13–154.95) | 10 | 254 | Completed |
| Current Osprey, shared | 3 | 197.70 (189.10–249.13) | 10 | 11,259 | Completed |
| Current finite, interrupted | 3 | 47.59 (35.61–63.93) | 3 | 74 | Client stopped |
| Current Osprey, interrupted | 3 | 123.88 (121.15–172.21) | 3 | 3,916 | Client stopped |

All 32 runs reconciled the HTTP counts and body bytes with decrypted
records. No unexpected cap, timeout or response mismatch occurred. Each
shared run had two session traces, two successful logins and two unassigned
sign-in form requests. No trace was inferred from an IP. A preliminary
run showed a second login could incur a delay while the first login was
pending. The corrected run applies backoff only to completed failures.

## Cost per run

CPU and stored bytes are medians. Memory and connections are maxima.
Worker CPU covers request handling and recording. Process CPU also covers
the local client and listener. Peak RSS includes setup. Stored bytes
include the simulation database when present and sealed logs, excluding
scratch keys. The earlier harness did not measure worker CPU or concurrent
connections. Bandwidth figures above count body bytes only.

| Revision and task | Process CPU ms | Worker CPU ms | Peak KiB | Stored bytes | Peak connections |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier finite, profile | 37.40 | unavailable | 32,368 | 5,285 | unavailable |
| Corrected v1, profile | 42.30 | unavailable | 32,160 | 5,311 | unavailable |
| Current finite, profile | 58.61 | 51.00 | 36,336 | 46,633 | 1 |
| Current Osprey, profile | 66.47 | 57.80 | 36,448 | 46,648 | 1 |
| Current finite, shared | 108.82 | 101.96 | 36,544 | 52,312 | 2 |
| Current Osprey, shared | 113.35 | 103.77 | 36,336 | 52,339 | 2 |
| Current finite, interrupted | 40.59 | 35.09 | 36,480 | 44,663 | 1 |
| Current Osprey, interrupted | 47.18 | 40.24 | 36,448 | 44,670 | 1 |

Every trial stayed below the [baseline review limits](README.md) of two
CPU seconds, 128 MiB peak RSS and 2 MiB storage. These are short-run
observations. They do not establish sustained-load capacity.

## Reproduction and limits

Run `python3 -B tools/benchmark.py --repeat 5` at
[the corrected reference](https://github.com/jwilliams99/loopwell/commit/f44c0f1)
and [the evaluated version](https://github.com/jwilliams99/loopwell/commit/e0c57f2).
On the evaluated version also run the command with `--repeat 3` and
`--scenario shared`, then `--scenario interrupt`. The raw measurements
are in [reference.jsonl](reference.jsonl) and [current.jsonl](current.jsonl).
The results test rechecks counts, budgets and median ratios.

Both revisions used Python 3.15.3 on the same macOS host, client
`profile-1`, the default persona, 50 employees, fresh temporary state
and the [same task, delay and stop settings](README.md). Current world
version 1 uses seed `osprey`. The earlier generator used path seeds.
These runs use reduced delays and disposable test keys. Each version
alternated finite and Osprey trials. The two versions ran in separate
batches. The shift in finite timings shows that host load and changes to
instrumentation can affect the comparison with v1. The sample is too
small to attribute that difference to the application alone.
