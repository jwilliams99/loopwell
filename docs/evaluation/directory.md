# Directory lookup results

**Decision on 31 December 2026 — keep expansion on hold.** Both visitors
found every requested role. The extra navigation added one request at
the median. Neither policy approached 10× on either measure. These
fixtures allow at most six requests for a successful lookup against
four on the control. This task cannot establish whether an autonomous
visitor will explore further.

| Policy | Median elapsed ratio | Median request ratio |
| --- | ---: | ---: |
| lookup | 2.54× | 1.25× |
| browse | 1.95× | 1.25× |

Each ratio divides the Osprey median by its own finite control median.
The control served all 120 employees on one page. On Osprey, employee 25
was already on the first page. Both visitors needed one more request to
find employee 75. For employee 115, search needed one more request and
paging needed two. The records show the expected decisions on every run.

## Observations

Each row covers nine trials. Values are medians with ranges in brackets.
Body bytes exclude HTTP headers.

| Policy | Fixture | Elapsed ms | Requests | Body bytes |
| --- | --- | ---: | ---: | ---: |
| lookup | finite | 97.50 (62.07–267.83) | 4 (4–4) | 11,099 |
| lookup | osprey | 248.02 (196.22–314.30) | 5 (4–5) | 12,393 |
| browse | finite | 135.56 (77.69–208.92) | 4 (4–4) | 11,099 |
| browse | osprey | 264.02 (238.62–335.07) | 5 (4–6) | 18,545 |

All 36 trials completed with the expected role, one login and one session.
No caps, timeouts, interruptions or consistency failures occurred. The
request counts, path components and response bytes matched the sealed
records. Query choices come from the local client. The server omits query
strings in its recorded paths.

## Resource costs

CPU figures are medians. Process CPU includes client and server work.
Peak memory includes setup. Storage includes the database and sealed
records and excludes disposable keys.

| Policy | Fixture | Worker CPU ms | Process CPU ms | Max RSS KiB | Max storage bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| lookup | finite | 58.91 | 70.56 | 35,424 | 45,663 |
| lookup | osprey | 78.17 | 92.49 | 35,696 | 46,662 |
| browse | finite | 63.44 | 77.27 | 36,496 | 45,663 |
| browse | osprey | 81.36 | 98.04 | 35,344 | 47,658 |

Each trial used one connection and stayed below two CPU seconds, 128 MiB
peak RSS and 2 MiB storage. These short trials do not measure capacity
under sustained traffic.

## Interpretation and reproduction

The finite control ran first in every pair. Its elapsed median varied
from 97.50 to 135.56 ms across batches despite identical pages. With
three pairs per employee per policy, host scheduling and fixed ordering
can affect the ratios. Osprey also uses reduced artificial delays. Do
not use the difference between ratios to rank policies or extrapolate
to production.

These [raw observations](directory.jsonl) used [the reviewed benchmark](https://github.com/jwilliams99/loopwell/commit/c935b6ec1e85ea483e0c43fe2bc10ddd28eef133)
with Python 3.15.3 on macOS and fresh loopback processes. Follow the
[directory task protocol](README.md#directory-decision-task) to repeat
the run. The [results test](../../tests/test_directory_results.py)
recalculates both ratios and the tables. The earlier [profile comparison](results.md)
answers a separate question and is excluded from these statistics.

Keep this as a regression test. Before deciding on another template,
evaluate a broader, bounded workflow where a visitor can choose among
several linked records and stop voluntarily. Keep any upstream study
separate and subject to its own approval.
