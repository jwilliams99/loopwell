# Profile task baseline

See the [standalone evaluation](results.md) for the matched reruns.

Run `python3 -B tools/benchmark.py --repeat 3` on the FND-6 branch
from PR #7 to reproduce [the original six observations](v1.jsonl).
This uses the corrected v1 application at `0a5a64c` with the FND-6
per-handler recording fix. The record format is version 2.

On 31 December 2026, Python 3.15.3 on macOS ran three alternating pairs
in fresh processes. The `profile-1` client used one loopback connection to
get the sign-in form, submit a synthetic login, open the dashboard, read
the role of user 1 and log out. Both targets used fresh temporary state
and disposable 1,024-bit test keys for speed. These keys are for testing
only. The default Osprey persona used 50 employees and stable path seeds.
The finite fixture serves only these steps. Its artificial delays are zero.
Osprey uses 10 ms processing, 20 ms login and 1 ms between body chunks.
These reduced delays keep tests short.

Each server allows four workers, three idle seconds per socket, 16 sessions,
10 requests per session and two 1 MiB record segments. Stop the task after
eight requests, a response over 64 KiB, an unexpected result or a soft 10-second
task deadline checked between requests. Each child has a 30-second outer timeout including key setup.
Use 128 MiB peak RSS, two seconds of CPU and 2 MiB of state per profile run
as review thresholds for expansion.

| Target | Finished | Median elapsed (range), ms | Requests | Body bytes | Median CPU, ms | Max RSS, KiB | Log bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Finite | 3/3 | 35.73 (35.27–40.29) | 5 | 127 | 35.78 | 31,824 | 5,285 |
| Corrected v1 | 3/3 | 144.77 (143.74–149.66) | 5 | 4,770 | 42.58 | 31,696 | 5,311 |

All runs reconciled five HTTP events and one login with the recorded byte
counts. CPU includes both client and server work from task start through
shutdown. Peak RSS includes process setup. Storage excludes temporary keys.
Body bytes exclude headers. Scheduling, signing and filesystem flushes vary.
The scripted client fixes the request count. Its results establish a
regression baseline and cannot predict how long an autonomous visitor stays.

## Directory decision task

To reproduce the follow-up, use the commands below. Each invocation runs
three pairs in separate processes, with the finite control first. The
visitor signs in and looks for one employee's role. Both fixtures have
the same 120 employees and world seed. The finite control shows one
complete table. Osprey shows 50 rows per page and offers a search form.

```sh
for policy in lookup browse; do
  for employee in 25 75 115; do
    python3 -B tools/benchmark.py --scenario "$policy" --employee "$employee" --repeat 3
  done
done
```

The visitor only uses the dashboard directory link and paths for the
visible controls. It stops on a unique matching row. If the first page
has no match, `lookup` uses exact ID search when offered. `browse` uses
the next page link. Neither guesses a profile URL. The harness checks
the answer against the fixture after timing and records the selected
paths. Sealed events omit queries, so only the path component can be
reconciled alongside counts and byte totals.

Keep the same delay, time, request, response and cost limits as the
profile task. Compare the ratio of medians across all nine completed
runs per fixture for each policy. Report other stops separately. Given
these layouts, the four-request control and a maximum of six requests
on Osprey limit the request ratio to 1.50×. This measures the cost of
pagination and search. It cannot establish 10× engagement or predict
an autonomous visitor's behaviour.
