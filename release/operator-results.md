# Private operator rehearsal

2 January 2027 · Australia/Sydney · Local testing only

The [operator workflow](operator.md) built from independently reviewed
Git tree `11a81e723ec9c2d4fa451c147529acdf75c9d5f3` during OPS-8.
The application inputs were unchanged by the subsequent documentation.
No release keys, public images or real visitor data were used.

## Setup timing

Starting with extracted, verified software, installed dependencies and
an operator public key, the test timed each fresh run from launching
the host setup to the first visible recorded request in headless Chrome.
Each run used new directories, scratch loopback ports and a fresh TLS
identity. The harness checked the public key fingerprint, applied the
configuration, ran the offline checks and read a new code through a
private pseudo-terminal. It matched the certificate to the CLI fingerprint
and pinned the leaf in the HTTPS transport. It enrolled the administrator,
generated a TOTP, counted eight recovery codes, acknowledged them, checked
Settings, started the simulator and sent one local health request.

| Run | Launch to visible request | Health response to visible count |
|---|---:|---:|
| 1 | 13.57 s | 9.63 s |
| 2 | 13.68 s | 10.12 s |
| 3 | 11.87 s | 9.14 s |
| Median | 13.57 s | 9.63 s |

The build took 14.49 seconds on a prepared machine. Generating the test
public key took 0.32 seconds. Dependency preparation, archive review,
signing, host account provisioning and extraction were outside the timer.
The first harness attempt counted codes before React rendered them. It
stopped before launching the simulator. After adding an explicit wait,
the three timed runs completed without intervention. A fourth, CLI-only
installation used a pinned Python HTTPS client and verified the single
2xx counter, settings round trip and logout.

These are automated timings. The test client verified TLS for the browser
requests. It did not install trust into a normal browser profile, time a
person pairing a physical authenticator or test saving codes to secure
offline storage. The five-minute human setup target remains unverified.
The local timing harness ran both processes under the test account.
Use separate accounts in operation. Independent five-second publication
and refresh intervals can produce just over ten seconds of display lag.

## Linux operation and upgrade

The [signed v0.1 archives](results.md) passed verification against the
separately held public key and revision `074662a`. Docker ran native
ARM64 and emulated AMD64 under Linux with no external network, a read-only
root, no added privileges, dropped capabilities, two CPUs and 2 GiB RAM.
Both runtime inventories listed 35 system and three Python packages.
The application archives were mounted separately and read-only. Python
loaded the new application from the mount and used the existing locked
runtime dependencies. The simulator ran as UID 65532 and the management
test as UID 65531 in separate containers.

On each platform the v0.1 volume test created fictional simulator accounts, an
export and a signed event. The v0.2 simulator opened that volume and
the previous application reopened it again. The checks retained the
dispatcher and auditor roles, restricted export visibility, read the
original snapshot and advanced the record chain across both transitions.
The rollback check expected sequence four after the third write.
These tests used disposable volumes and no production backup.

The management test fetched the local index over verified HTTPS,
enrolled an administrator, confirmed MFA, read the identity, made 20
counter requests without an attached feed, signed out and reconciled
the stopped copy. The end-to-end count was tested separately on the host.

| Platform and service | Idle RSS (KiB) | After workflow (KiB) |
|---|---:|---:|
| ARM64 simulator, counters off | 39,520 | 41,992 |
| ARM64 simulator, counters on | 42,728 | 45,136 |
| ARM64 management | 48,008 | 74,888 |
| AMD64 simulator, counters off | 58,944 | 62,036 |
| AMD64 simulator, counters on | 58,696 | 62,104 |
| AMD64 management | 69,296 | 91,268 |

The [20-request probe](probe.py) measured the simulator process.
Management measurements include the in-process test client. Summing
separate readings with counters enabled gives 90,736 KiB idle and
120,024 KiB after the workflows on ARM64. AMD64 gives 127,992 and
153,372 KiB. These estimates sit below the 256 MB idle and 1 GB
normal targets. They exclude the browser and host. One sample per
configuration cannot establish a steady-state cost or sustained capacity.

## Restored access

Both Linux platforms repeated the [restore tests](../tests/test_access.py).
A restored copy predating disablement, analyst demotion and administrator
factor replacement failed reconciliation against the trusted current
checkpoint. A matching stopped copy preserved all three revocations.
The replacement factor worked. Old sessions, a pending invitation and
a previously valid recovery code failed. An empty store could not reopen
setup through reconciliation. Without trusted current evidence, leave
management offline. A normal restart cannot identify a host rollback.

## Artefacts and limits

A disposable in-memory Ed25519 key signed the separate application
manifest. Verification checked the signature, revision and four hashes.
The CycloneDX inventory had 117 npm components including developer tools.
The browser runtime includes React and React DOM 19.3.1 and Scheduler
0.28.0. The build and npm audit reported no known vulnerabilities.

| Rehearsal item | SHA-256 |
|---|---|
| Operator application | `8ef1e14ece727303d0bf64abba3bbce47d69cb551a93a28e1e495f285f1bb252` |
| Simulator application | `c329613fd27fd44c227b6b60a99641475508d41e75db518555e339773aeca7c4` |
| Console inventory | `c42b552b713ae3cd10469f264b3db21cce70b8e6069913270de19dcec05208ec` |
| Rehearsal public key | `011b753165dc57dd5285ec1c804d2fc899a5db010c78dfb1f5c4c35c70a1eb07` |

These identify one local run. No reproducible tar digest is claimed.
The [image](../docs/image-review.md) and [notice](../docs/provenance.md)
reviews and a separate owner decision still block distribution.
