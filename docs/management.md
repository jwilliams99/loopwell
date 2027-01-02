# Local management runtime

The v0.2 runtime checks storage and TLS offline. The separate
[management API](#management-api) command starts a loopback HTTPS
listener. Neither command changes the trust store. The [browser console](#browser-setup) uses this same origin.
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
clients and the management API.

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
- The [role table](ai-planning/complete/loopwell_operator_console.md#operator-journey)
  governs every operation. Administrators can list session references
  per account and revoke access. The final active administrator cannot
  be disabled or demoted. Account names, passwords, seeds, tokens,
  submitted codes and recovery material stay out of audit entries.

The operator owns their authenticator and recovery codes. Re-enrol at
least annually and after suspected exposure. On compromise, revoke
sessions, change the password, replace factors and review the audit
history. Never send a real password to the simulated Osprey login.

## Browser setup

For a timed evaluation, use the [trial worksheet](../release/operator-trial.md)
before initialising a new installation.

Build from a trusted checkout with Node 24 or 26 and npm on a build
machine. Use a clean tree. Vite replaces the generated directory
`management/static/`. Keep this directory read-only for the service.
Node, the npm cache and the build tools stay on the build machine.

```sh
cd console
node tests/locks.mjs
npm ci --ignore-scripts --no-fund
npm run check
```

From the repository root, `make console-check` repeats installation,
checks formatting, types, tests, build and dependency audit, runs a
desktop and phone flow in headless Chrome, generates a CycloneDX
inventory in `console/dist/` and checks duplication. Set `CHROME` to
the executable path if needed. The test uses a disposable server and
pins its certificate in a test transport. It does not change or verify
the browser's own certificate store. The simulated second origin is
a local test fixture.

1. Verify the [public TLS certificate](#local-trust-and-secrets) and
   establish trust for that certificate in a dedicated local client
   profile. Stop if the client cannot verify it.
2. Start the [API](#management-api). Open its exact HTTPS origin and
   choose **Set up or join**. Use a fresh [terminal code](#operator-access)
   or an invitation and the assigned name.
3. Choose a unique password. Add the displayed key to a compatible
   authenticator with SHA-256, six digits and a 30-second period.
   Complete verification within ten minutes. Store all eight recovery
   codes offline. A new sign-in requires a fresh authenticator code.
4. Administrators can check the installation ports and download a
   non-secret JSON file. Use it with the [setup command](../README.md)
   for a new installation. A preview validates values only. The host
   command checks port availability, the key and the destination.
5. Sign out before closing the tab. Reloading drops the in-memory
   token without revoking the server session. With a lost factor,
   choose **Recover access** and enter the password and an unused
   recovery code. Interrupted setup needs a fresh code.

## Monitoring and access

**Overview** refreshes from local counters about every five seconds.
Read-only operators see up to 60 minutes of totals. Analysts and
administrators can select the last 15 or 60 minute buckets and inspect
the HTTP classes and minute table. Times use the browser’s local zone.
The first and last minute may be partial. The totals start no earlier
than the most recent recorder start. A changed start time flags a
restart, including a counter reset after a clock change.

Treat counts as advisory. Missing or invalid feeds and a failed connection
show no totals. A report older than 30 seconds shows its original time and
a delay warning. A recording failure requires a [storage check](recovery.md).
Automatic activity requests do not extend the 15-minute session idle
deadline. An open dashboard can sign you out. Outside the overview,
private screens check the session every ten seconds and close on a
failed check. If sign-out fails, the browser drops its token locally.
After reconnecting, sign in and revoke the old session. Sign in again for sensitive
actions more than five minutes after authentication.

**My account** lists active sessions and lets you revoke a session,
change your password or replace your authenticator. Complete replacement
within five minutes of sign-in. Cancel to keep the current factor.
Confirmation issues a new session and replaces all recovery codes.

Administrators can use **Businesses** to [preview and download a fictional
business](business.md#download-from-the-console). The preview uses generated
examples only. It cannot read or change the running simulation.

Administrators can issue a ten-minute invitation in **Access**. Pass
the assigned operator name and single-use code privately to the recipient.
Refresh the list after enrolment. **Manage** can change a role, revoke
a session or permanently disable an account. Role changes and disablement
also cancel that operator’s sessions and pending invitations. The server
protects the last administrator. **Audit** lists recent administrative
events, including denials, by time and numeric references. Match operator
numbers with the Access list. Use the offline tools for visitor records.

## Management API

Run one API process under the management account. Give it a trusted
copy of the non-secret `loopwell.json` from setup named `console-settings.json`
and, optionally, the dedicated read-only counter mount. Never mount the simulator directory.
Use only a local isolated test host. The server uses Python’s
[HTTP handlers](https://docs.python.org/3/library/http.server.html) for
local testing. Do not expose the service through a proxy or public interface.

```sh
python3 -B -m management.api --directory "$HOME/loopwell-management" \
  --config "$HOME/console-settings.json" --activity-directory "$HOME/activity"
```

Omitting `--config` selects the default console port 18011. Without
`--activity-directory` the API reports missing data. Stop with Ctrl+C.
Pin the verified `local.pem` certificate in the client. Use the exact
origin printed on startup. Send one HTTP/1.1 POST to `/api/v1/ACTION`
with a UTF-8 JSON object (up to 16 KiB), `Content-Type: application/json`,
`X-Loopwell: 1` and the exact `Origin`. Use an empty object for actions
without fields. Omit cookies. Use `Authorization: Bearer TOKEN` for
authenticated requests. Keep tokens in memory. Never put credentials
in a shell command, URL or persistent browser storage.

| Action | Fields | Result and access |
|---|---|---|
| `enrol` | name, password, code | Exchange setup or invitation code for ticket and seed. |
| `confirm` | ticket, otp | Verify a fresh authenticator code. Returns token and recovery codes. Include the originating bearer for voluntary changes. |
| `login` | name, password, otp | Return a new token after both factors pass. |
| `recover` | name, password, code | Exchange one recovery code for a new ticket and seed. |
| `me`, `sessions`, `logout` | None | View own permissions or session references, or revoke the current token. |
| `password`, `factor` | password for password changes, none for factor changes | Replace own password or begin re-enrolment. Requires fresh authentication. |
| `current`, `trends` | None | Current rolling totals for all roles. Minute rows only for analysts and administrators. Missing and invalid feeds have no counts. Stale data carries its original update time. |
| `settings`, `preview` | None for settings, config object for preview | Administrator reads the local settings or validates changes. Apply locally with the host launcher. |
| `business_choices` | None | Administrator reads available industry, size and complexity options. |
| `business_preview` | config object | Administrator generates a bounded fictional preview. Accepts optional industry, size, complexity and seed from [version 1](business.md#version-1). Empty config randomises all choices. Only the definition belongs in the download. |
| `accounts`, `audit` | None | Administrators list operators or recent audit entries. |
| `user_sessions` | account | Administrators list a specific operator’s session references. |
| `invite`, `role`, `disable` | name and role, account and role, or account | Fresh administrator session required. Roles are admin, analyst and viewer. |
| `revoke` | session | Fresh authentication required. Revoke a numeric session reference. Only administrators can revoke another operator’s session. |

Responses use 200 for success, 400 for invalid fields, 401 for an absent
or expired session, 403 for denied access, 404 for unsupported paths,
405 for unsupported methods, 413 for excessive bodies, 415 for other
content types, 429 for throttling and 503 for unavailable storage.
Errors contain no submitted data. The API limits connections to eight,
requests to 180 per minute and each connection to ten seconds.
Only the packaged index and allowlisted JS and CSS assets use GET.
No cross-origin access or remote assets are permitted.

## Restore operator access

Keep the API stopped. Before a planned change, take a complete cold
backup, including secrets stored separately. For the access checkpoint,
require a cleanly closed database with no sidecars. Record the SHA-256
of `operator.sqlite3` independently with its installation, time and
last verified access changes. Invalidate the checkpoint after further
changes. A digest from the backup itself cannot establish freshness.

Quarantine any older backup for investigation. Reconcile with the latest
trusted records of accounts, enabled flags, roles and enrolled factors.
Require a complete current database and matching secrets in a new,
private working copy. Without them keep management closed. Never remove
sidecars to make an incomplete copy pass. Supply the independently
trusted current digest.

```sh
python3 -B -m management.runtime reconcile --directory "$working_copy" \
  --current-sha256 "$trusted_current_digest"
```

The command refuses a digest mismatch, sidecars or a missing active
administrator. It verifies the private store and TLS material, then
invalidates sessions, unfinished claims, invitations and recovery codes
in one transaction. It records the reconciliation. A historical database
alone cannot recover subsequent revocations. Normal startup cannot
detect a deliberate rollback by the host. Restrict launch access and
never point the API at an unverified restore.

After success verify the correct roles, disabled accounts and factors on
the isolated copy. Re-enrol authenticators to issue fresh recovery codes,
reissue authorised invitations and take a new cold checkpoint. Preserve
separate historical evidence. If any check fails, keep access closed.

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
[revocation checks](ai-planning/complete/loopwell_operator_console.md#verification-and-rollback).
Keep access closed without trusted current evidence of accounts and factors.
