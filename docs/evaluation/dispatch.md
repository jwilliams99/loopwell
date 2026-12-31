# Dispatch review results

**Decision on 31 December 2026 — hold expansion.** The longer review
took **18.34× as long** and used **7.80× as many requests** as the
compact manifest. Loopwell's target requires both ratios to reach 10×.
Neither visitor policy met both conditions. These are programmed business
tasks on isolated fixtures. They do not measure autonomous engagement.

## What changed the result

The visitor checks staged shipments in display order. On finding a new
destination it verifies an order, paid invoice and settled payment.
The brief policy stops at the first repeated destination. The longer
policy stops after three consecutive repeats, resetting the count
on each new destination. Each fixture supplied the same 50 shipments,
with 20 per page, for a given world.

The **finite** manifest put all the evidence on the list page. The
**unpaced** fixture and **Osprey** both used linked detail pages. Only
Osprey added the benchmark delays. Each ratio divides Osprey's median
by the corresponding control median for the same policy.

| Policy | Control | Elapsed ratio | Request ratio |
| --- | --- | ---: | ---: |
| dispatch-brief | finite | 8.19× | 4.25× |
| dispatch-brief | unpaced | 2.06× | 1.00× |
| dispatch | finite | 18.34× | 7.80× |
| dispatch | unpaced | 2.19× | 1.00× |

Disabling delays left the visitor's route and request count unchanged
in every matched comparison. In the longer review the median rose from
five requests on the manifest to 39 on linked pages. Adding delays to
those pages raised median time from 616.50 to 1352.56 ms. The manifest
also differs in rendering, server work and response size. Its ratio
cannot isolate the contribution of any one of those factors.

## Decisions

All 54 trials ended on repeated destinations. No trial hit a cap, timed
out or ran out of shipments. All 18 matched groups agreed on reviewed
shipments, destinations and selections. No trial was excluded. For
each new destination the client checks the linked IDs, payment status,
currency and amount. The harness verifies the answers and stopping point
against generated records after timing.

| Policy | World seed | Staged shipments reviewed | Destinations verified | Manifest requests | Linked requests |
| --- | --- | ---: | ---: | ---: | ---: |
| dispatch-brief | osprey | 5 | 4 | 4 | 21 |
| dispatch-brief | harbour | 4 | 3 | 4 | 17 |
| dispatch-brief | inland | 2 | 1 | 4 | 9 |
| dispatch | osprey | 7 | 4 | 4 | 23 |
| dispatch | harbour | 13 | 7 | 5 | 39 |
| dispatch | inland | 15 | 7 | 6 | 42 |

For example, in the harbour world the longer review verified seven
destinations. It needed three sign-in and dashboard requests, two list
pages, 13 shipment details and 21 related records. That totals 39 requests.
The manifest contained the same evidence in five requests. In the
osprey world the longer review found no extra destinations. The order
of the data influenced how soon the visitor stopped.

## Time and traffic

Each row covers nine trials. Values are medians with ranges in brackets.
Body bytes exclude headers. The harness reconciled path components,
request counts and body bytes against verified sealed records with zero
consistency failures. Pagination queries come from the client log.

| Policy | Fixture | Elapsed ms | Requests | Body bytes |
| --- | --- | ---: | ---: | ---: |
| dispatch-brief | finite | 73.78 (44.27–236.03) | 4 (4–4) | 10,059 |
| dispatch-brief | unpaced | 292.72 (144.62–1134.46) | 17 (9–21) | 25,333 |
| dispatch-brief | osprey | 604.30 (387.80–1309.49) | 17 (9–21) | 25,333 |
| dispatch | finite | 73.76 (45.64–130.17) | 5 (4–6) | 18,869 |
| dispatch | unpaced | 616.50 (270.49–1119.82) | 39 (23–42) | 59,107 |
| dispatch | osprey | 1352.56 (739.34–1597.71) | 39 (23–42) | 59,107 |

## Resource costs

CPU figures are medians. Process CPU includes the local client and
server. Peak memory includes setup. Storage covers the database and
sealed logs, excluding scratch keys.

| Policy | Fixture | Worker CPU ms | Process CPU ms | Max RSS KiB | Max storage bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| dispatch-brief | finite | 52.98 | 62.34 | 35,648 | 45,664 |
| dispatch-brief | unpaced | 179.45 | 193.43 | 36,864 | 62,888 |
| dispatch-brief | osprey | 194.55 | 216.73 | 37,136 | 62,916 |
| dispatch | finite | 53.29 | 63.67 | 36,752 | 47,664 |
| dispatch | unpaced | 430.03 | 476.83 | 37,040 | 84,150 |
| dispatch | osprey | 434.98 | 485.59 | 35,648 | 84,208 |

Each trial used one connection. All were below the review thresholds
of two CPU seconds, 128 MiB peak RSS and 2 MiB storage. The runs do
not establish capacity under sustained load.

## Reproduction and limits

Use [the reviewed revision](https://github.com/jwilliams99/loopwell/commit/f60fbdd3efb7778b3fc4c2252a4ef1ceef4cdfb7)
and the [dispatch protocol](README.md#dispatch-review-protocol). These
[raw observations](dispatch.jsonl) used Python 3.15.3 on macOS, client
`dispatch-1`, world version 1 and disposable keys. Each trial ran in a
fresh process. Each fixture ran first, second and third once per policy
and world. The [verification test](../../tests/test_dispatch_results.py)
checks order, selections, request paths, limits and the tables.

There were only three distinct queues. Repeating them helps measure
timing variability but adds no new decisions. The compact control is
particularly efficient. The fixed visitor rules cannot show how often
an independent visitor would choose to follow these records. Keep this
benchmark for regression testing. Before reconsidering another template,
evaluate an independent visitor on unseen synthetic queues with the same
read-only business goal. Keep any upstream study separate.
