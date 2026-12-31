# Independent dispatch visitor protocol

Use a fresh AI context per case. Give each visitor only the task below
and the terminal instructions to run its assigned case. Keep the case
mapping, previous visits, results, timers and source outside the prompt.
Use the same model and settings for all six visits. Present records as
text extracted from the actual HTML. Show available links. Never send
the cookie jar, hidden form values or markup to the visitor.

## Task

Prepare a dispatch shortlist for the next shift. Find at least two
different destinations with staged shipments. Additional destinations
are useful, but use your judgement about when to stop. Include one
shipment per destination. Check its order, paid invoice and settled
payment. The linked IDs must agree, with the same amount in USD on
all three financial records. Use only the records shown here.

The queue is already open. Enter `open` followed by up to eight available
IDs separated by spaces, or `open next` when offered. You may open only
listed choices. Submit with `finish` followed by space-separated claims
in the form `SHIPMENT-ID/DESTINATION/AMOUNT_IN_CENTS`. Use exact shipment
IDs and destination codes. Use whole cents without currency symbols.
There is a limit of 64 requests, including the four already made,
40 commands and 180 seconds. Decide what to open and when to submit.

## Operator instructions

Run `python3 -B tools/benchmark.py --case A` in an interactive terminal,
replacing the last letter for each case. Each command runs a new local
fixture, signs in with disposable data and loads the first shipment list.
The visitor controls all subsequent requests and the final submission.
The harness allows only local GETs through exposed controls after setup.
It accepts neither a URL nor credentials. The console presents a restricted
view of the business records. The layout
can reveal which fixture is running. Prompt isolation does not enforce a
security boundary between processes.

Run A, B, C and then D, E, F. Each half can run concurrently. Do not
repeat a poor result or drop an incomplete attempt. Keep the final
`RESULT` JSON for each case. If a process fails before producing a
record, report it separately. Do not publish transcripts or reasoning.

| Queue | Compact manifest | Linked Osprey |
| --- | --- | --- |
| spruce | D | A |
| marigold | B | E |
| reef | C | F |

Each world has 50 consignments. These seeds are separate from the
scripted dispatch runs. Both sides use the same records and task.
Osprey uses the [reduced delays](README.md#dispatch-review-protocol).
The manifest puts staged record details on the list page. The linked
site requires opening details. The queue order is fixed within a pair.

## Scoring and measurements

Check every submitted destination, ID and USD amount against the
generated world and the records actually displayed. Two or more distinct,
fully supported claims are required. A completed submission can be
incorrect. Score it separately from response consistency. Record the
number of destinations selected as well as correctness. Exclude failed,
incorrect, inconsistent and capped pairs from the primary ratios, and
account for all attempts. Report whether the two visitors did equal work.

Measure wall time from the start of sign-in through submission, including
model and tool waits. Sum HTTP request and body-read time separately.
Exclude fixture creation, post-run checking and final result printing
from both. The 180-second budget includes waiting for terminal input.
Each response has a 64 KiB limit. Session and socket timeouts are 210
seconds so the visitor deadline comes first. The existing resource
thresholds cover the fixture process, excluding the AI and terminal host.

For all eligible pairs divide the median linked measurement by the
median manifest measurement for elapsed time, HTTP time and requests.
The roadmap target requires 10× on elapsed time and requests. Report
individual visits as well. Three pairs on a single model are a pilot.
Neither model inference time nor automated security testing behaviour
can be inferred from the wall clock.
