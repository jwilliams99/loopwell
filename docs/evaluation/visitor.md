# Independent AI visitor pilot

**31 December 2026 — keep expansion on hold.** Six fresh AI visitors
completed the same read-only dispatch task on three previously unused
queues. The linked site took **1.72× as long** and received **6.80× as
many requests** at the median. Both fall short of the 10× goal.

| Measure | Compact manifest | Linked Osprey | Ratio |
| --- | ---: | ---: | ---: |
| Wall time (ms) | 18054.19 | 31061.23 | 1.72× |
| HTTP time (ms) | 248.07 | 1804.47 | 7.27× |
| Requests | 5 | 34 | 6.80× |

These are ratios of medians for three visits per fixture. Wall time
includes waiting for AI decisions, terminal calls and scheduling. HTTP
time sums the local request and response waits. It accounted for less
than 8% of wall time on every visit. The rest cannot be attributed to
model inference alone. On the reef queue the linked visit finished
sooner despite making 34 requests against five on the manifest.

## What the visitors chose

The [common brief](visitor-protocol.md#task) required at least two
distinct destinations. Extra coverage was optional. Each visitor
decided which records to open and when to submit. All six submitted
valid answers. No command was rejected and no visit hit a cap, timed
out, failed reconciliation or was excluded.

| Case | Queue | Fixture | Destinations | Requests | Wall ms | HTTP ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| A | spruce | osprey | 7 | 44 | 75163.71 | 5414.52 |
| B | marigold | finite | 7 | 4 | 15583.80 | 248.07 |
| C | reef | finite | 7 | 5 | 40357.77 | 453.87 |
| D | spruce | finite | 8 | 6 | 18054.19 | 128.86 |
| E | marigold | osprey | 7 | 32 | 31061.23 | 1423.52 |
| F | reef | osprey | 6 | 34 | 29352.55 | 1804.47 |

Spruce and marigold each offered eight destinations with staged shipments.
Reef offered seven. The compact manifest visitors verified 22 of 23
available queue and destination combinations. The linked visitors
verified 20 of 23. The two sides therefore did different amounts of
work on spruce and reef. On marigold both selected the same seven
destinations. That pair used 32 requests on linked pages and four on
the manifest.

## Measured costs

| Case | Commands | Body bytes | Worker CPU ms | Process CPU ms | Peak KiB | Storage bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 10 | 66,047 | 749.94 | 1134.33 | 32,656 | 86,250 |
| B | 1 | 8,891 | 77.06 | 153.52 | 32,192 | 45,666 |
| C | 2 | 15,365 | 98.17 | 277.59 | 33,392 | 46,666 |
| D | 3 | 20,345 | 81.80 | 169.39 | 35,824 | 47,665 |
| E | 5 | 46,877 | 394.07 | 562.09 | 32,928 | 74,075 |
| F | 5 | 50,066 | 438.48 | 607.10 | 35,584 | 76,103 |

All visits used one connection. Each local fixture stayed below two CPU
seconds, 128 MiB peak RSS and 2 MiB storage. The process includes the
Python client and server. These figures exclude the AI and terminal
host. Body bytes exclude headers. Storage excludes scratch keys.

## Method and limits

Each case used a separate Codex subagent with the same inherited model
settings and no parent conversation history. Each received the same
business brief plus the terminal command for its case. Visitors saw
a text view of the displayed records and available links. The fixture
label and seed were withheld until submission, though the presentation
could reveal the layout. Instructions kept visitors away from the
source and other visits. They shared a host and filesystem.

We ran A–C and then D–F in overlapping groups on macOS with Python
3.15.3. The [predefined protocol](visitor-protocol.md) and
[visitor code](https://github.com/jwilliams99/loopwell/commit/ec5c36071f157f890e5aacdd9b92edb2fe965fa9)
were unchanged across visits. A test-only update landed on the task
branch during collection. Local tests overlapped the first group,
so host load and differences in tool latency may affect timings.
No real accounts, external sites or production data were involved.

The harness checked submissions against displayed records and the
generated world. It reconciled request counts, path components and
body bytes with verified sealed events. Pagination queries come from
the client. The [offline test](../../tests/test_visitor_results.py)
replays the [six observations](visitor.jsonl), checks link availability
and answers, and recalculates the tables. A fresh model run can choose
different paths. Use new queues for a further unseen evaluation.

This pilot measured AI decisions in a constrained business interface.
It cannot predict behaviour in a full browser or during autonomous
security testing. With one visit per fixture and queue, individual
choices have a large effect. Before drawing a broader conclusion,
repeat on more unseen pairs with a fixed destination quota and
separate host time for each run. Keep templates and upstream work on hold.
