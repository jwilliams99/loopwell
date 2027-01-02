# Local management runtime

The v0.2 runtime currently checks its storage and TLS configuration
offline. It opens no port, creates no account and changes no trust store.
The simulation and [optional counters](../README.md#optional-local-activity-counters)
can run independently.

## First run

Use an unprivileged local account dedicated to management. Keep the
simulator in its own container or under a different account. Never give
either process the operator decryption key. Keep the management directory
outside the checkout, simulator, counter mount and backups. Its parent
must belong to the management account and deny group and other writes.
Use a local POSIX filesystem and an absolute path without links. Startup
rejects recognised simulator files in the directory or its ancestors.
The operating system accounts and mount boundaries enforce isolation.

From a trusted checkout with the [locked Python dependencies](../README.md#python-dependencies)
installed, run the first command once and the second on each restart.

```sh
python3 -B -m management.runtime init --directory "$HOME/loopwell-management"
python3 -B -m management.runtime launch --directory "$HOME/loopwell-management"
```

Initialisation requires a new directory. It creates private directories
(mode 0700) and files (0600). Launch refuses missing or mismatched
material. If initialisation stops halfway, inspect the directory and
keep it for recovery. Use a fresh path for a genuinely new installation.
Never initialise over a missing or damaged installation.

## Local trust and secrets

The secrets backend is the service account's private `secrets/` directory
on encrypted local storage. Only the management service may access it.
Use neither environment files nor shell arguments for secret values.
Back up this directory separately from `operator.sqlite3`.

- `seed.key` is 32 random bytes reserved for protecting MFA seeds. The
  database stores its fingerprint to reject the wrong backup. The local
  administrator owns rotation at least annually and on suspected exposure.
  Preserve the old key for offline recovery. Never replace it on a live
  store. A populated installation requires a verified re-enrolment or
  re-encryption procedure before key replacement.
- `tls-key.pem` is the private key for a 90-day TLS certificate.
  `local.pem` is the matching public certificate for 127.0.0.1 only.
  The startup check uses this leaf as its explicit trust anchor and
  verifies the IP and certificate lifetime over TLS 1.3 in memory.
  Compare the displayed certificate fingerprint via a trusted local
  terminal. This check establishes no browser trust. Never bypass
  certificate warnings or import the private key into a browser.
- Before expiry or after suspected TLS exposure, the local administrator
  must stop management and replace both TLS files as a pair. Generate
  fresh material in a separate, disposable installation, copy only
  the TLS pair with the same ownership and mode, then verify the new
  fingerprint and retire trust in the old certificate. Keep the original
  seed key and database together. Review audit history after any incident.

## Storage and recovery

[Ordered migrations](../management/storage.py) run transactionally at
startup. Version 1 stores the installation identity and audit history.
Version 2 adds the age index. The index migration is reversible. Version 1
is the minimum recoverable schema because dropping it loses history.
On each audit write, discard events older than 30 days and keep at most
10,000 events. Reads also exclude expired events. Audit metadata includes
time, numeric actor and target references, a fixed action and outcome.
There are no visitor fields.

Stop the writer before copying the database, including any sidecars.
Retain a separate protected copy of matching secrets. Rehearse on a
private copy. Restore ownership and permissions before running the
offline checks. On failure keep the failed copy, return to the previous
software and restore the matching backup. Do not edit SQLite manually.
Before enabling access after any restore, follow the
[revocation checks](ai-planning/loopwell_operator_console.md#verification-and-rollback).
Keep access closed without trusted current evidence of accounts and factors.
