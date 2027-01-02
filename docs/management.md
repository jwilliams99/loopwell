# Local management runtime

The v0.2 runtime checks storage and TLS offline. It opens no port and
changes no trust store. The operator access service is available to local
Python callers. HTTP sign-in and the browser console are still pending.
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

## Operator access

Use SQLite 3.35 or newer. From a private terminal under the management
account, run `python3 -B -m management.access --directory "$HOME/loopwell-management"`
to issue the first administrator's setup code. Never redirect or share
this output. The code expires after ten minutes. A new issue cancels any
unfinished first sign-up. Once an operator exists, issuance is closed.

The [access service](../management/access.py) accepts a fixed set of
actions. Run one service instance per store. The CLI issues the initial
grant only. The following describes the service contract for local
clients and the planned management API.

- Exchange a setup or invitation code for a one-time ticket and enrolment
  seed. Choose a pseudonym of 3–48 lower-case ASCII letters, digits,
  underscores or hyphens beginning with a letter. Use a unique password
  of 15–256 characters. The service stores a salted Argon2id hash.
- Configure the authenticator for a Base32 secret, SHA-256, six digits
  and a 30-second period. Confirm with a fresh code within ten minutes.
  Store the eight recovery codes offline. The service accepts the current
  and previous step once per account and stores encrypted seeds. Keep
  host and authenticator clocks in sync. Eight failed public attempts
  within a minute temporarily throttle all public sign-in flows. Wait
  a minute after repeated failures.
- Recovery requires the password and one unused recovery code. It
  revokes sessions immediately. Confirm the new factor to retire the
  previous seed and recovery codes. A voluntary factor change must
  finish in the same active session within five minutes of sign-in.
- Sessions expire after 15 minutes idle or eight hours total. Sign in
  again for sensitive changes after five minutes. Each account has at
  most eight live sessions. Restart, role or credential changes and
  disablement invalidate prior access. Logout and individual revocation
  also cancel any factor replacement tied to the session.
- The [role table](ai-planning/loopwell_operator_console.md#operator-journey)
  governs every operation. Administrators can list session references
  per account and revoke access. The final active administrator cannot
  be disabled or demoted. Account names, passwords, seeds, tokens,
  submitted codes and recovery material stay out of audit entries.

The operator owns their authenticator and recovery codes. Re-enrol at
least annually and after suspected exposure. On compromise, revoke
sessions, change the password, replace factors and review the audit
history. Never send a real password to the simulated Osprey login.

## Storage and recovery

[Ordered migrations](../management/storage.py) run transactionally at
startup. Version 1 stores the installation identity and audit history.
Version 2 adds the age index. Version 3 adds operator access tables.
The index migration is reversible. Once access data exists, the
downgrade guard requires a matched backup to avoid reopening setup. Version 1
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
