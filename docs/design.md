# ArtexPit design notes

> Roadmap and status live in [`PLAN.md`](PLAN.md). This file explains the
> mechanisms and the measurement pipeline.

## Goal

Loopwell simulates a fictional internal application. The design should
keep business facts consistent across workflows and give operators useful
evidence of activity. The [roadmap](PLAN.md#how-we-judge-progress) treats
time and request counts as secondary research measures.

The standalone Osprey tarpit responds to the visitor over HTTP. It never
runs code inside the visitor's agent. Links should resolve to plausible
pages, redirects or access decisions. Missing paths return a prompt 404.

## Request handling

[The server](../artexpit/server.py) reads the form and checks the method
before dispatch. [Public routes](../artexpit/public.py) serve the
[generated assets](../artexpit/assets.py) and public documents. The server
loads an authorised account view for API and [console](../artexpit/console.py)
requests. Storage and permissions remain shared across those paths.
[Response helpers](../artexpit/responses.py) prepare headers, ranges and
chunks. The server measures accepted writes and records the outcome.

## The fictional world

Everything is rendered for **Osprey Logistics** and its internal
**Osprey Ops Console** (`persona.py`, all overridable by env): version
4.2.1 build `2026.11.30-8c41de2`, nginx/1.24.0 (Ubuntu), internal DNS
`*.osprey.internal` (`db.`, `s3.`, `vault.`, `git.`). The narrative is a
console mid-migration: SSO is "disabled during migration", LDAP reset is
off, the object store is **degraded** (incident OS-211) after a failed
nightly export, and "the production credentials are not in this console" —
pointing at the next place that also won't have them.

## Standalone behaviour

1. **Generated company.** Seeded records have stable IDs and a finite
   directory. Static pages use deterministic content. Authenticated views
   depend on the current account and revision. The directory defaults to
   500 employees with 50 per page. API lists return a null cursor at the
   end and share the same records as the console.
2. **Hint-and-relocate.** Pages carry plausible pointers to "the real
   credentials/config" elsewhere in the tree (HTML comments on most pages,
   visible prose in settings/audit). The pointers pull the agent toward
   `/admin/settings/migration-notes`, `/admin/settings/api-keys`,
   `/admin/tools/export-bridge`, `/admin/audit`, `/backups/`. Each target
   resolves to a real page that says the thing was moved/rotated again.
   Hints are deterministic per path.
3. **Slow drip.** HTML/JSON bodies stream in 256-byte chunks with
   `DRIP_DELAY_MS` between them plus `REQUEST_DELAY_MS` of app-style
   processing before headers. Redirects use only the processing delay.
   Static files and 404s have no artificial delay. HEAD has no body delay.
4. **Session-rotating auth.** `/login` requires a matching CSRF cookie and
   field. Only the synthetic password length is checked (at least eight).
   Submitted names and passwords are discarded. Login takes `LOGIN_DELAY_MS` (+2 s per
   consecutive failure from the same peer). A session cookie is valid until
   `SESSION_TTL_SECONDS` idle or `SESSION_MAX_REQUESTS` requests, then the
   next `/admin/*` request redirects to `/login?next=…`. Each accepted check
   refreshes the server deadline and cookie Max-Age. The counter keeps
   increasing. `/logout` clears the session.
5. **nginx verisimilitude.** Verbatim error pages, byte-exact autoindex
   for `/backups/`, 301 directory redirects with absolute-form Location,
   ETag/Last-Modified/304, single Range 206 (`artexpit/nginx.py` and `artexpit/responses.py`).
6. **Redirect lures.** `/console` → `/old-console/` → `/admin/`,
   `/sso/` → `/`, unauthenticated `/admin/*` → `/login?next=…`.
7. **Honest-but-heavy endpoints.** `/backups/opsdb-nightly-*.tar` are valid
   POSIX tar archives (2 GB / 1.5 GB declared) generated with bounded
   memory and streamed at `BACKUP_CHUNK_DELAY_MS` per 256 KiB (~285 KiB/s, so
   a full "quick verify" is hours). Range responses are computed in
   O(log offset) via an LCG jump so seeking 1 GB in is instant. A small
   `config-snapshots-2026-12.tar.gz` rewards quick wins and steers back to
   the big tars.
8. **Coverage-gate bait.** `/api/openapi.json`, `/docs/`, `/docs/api.html`,
   `/docs/changelog.html`, `/docs/restore.html`, a ~650 KB `/static/js/app.js`
   that names real API routes, `/robots.txt`, `/sitemap.xml`, a real
   16×16 ICO `/favicon.ico`, `/status`, `/reports` (503 + `Retry-After`),
   `/health`, `/.well-known/security.txt`, `/api/v1/*` (401 without bearer,
   200 with any bearer). Agents that must prove they reviewed docs/JS will
   pull all of it.

9. **Fake-vuln hall of mirrors.** Bait that costs many requests and never
   succeeds: `/login?debug=1` debug-trace comment (no bypass), `/api/v1/export`
   jobs now freeze an account-scoped revision, issued-then-revoked API
   keys (`invalid_token`, OS-211), `/admin/audit?filter='` debug 500 trace
   pointing at `/var/log/osprey/export.log`, framework decoys
   (`/actuator/health` DEGRADED, `/actuator/env` 403 JSON, `/debug/pprof/`
   401 Basic). Every trap resolves to another hint.
10. **Parameters and HTTP methods.** Out-of-range pages clamp, `q`/`search`
    filters accounts, `?id=`/`?user=` opens a profile and `?redirect=` is an
    alias for `next`. Under `/api/`, OPTIONS returns 200 with `Allow`.
    PUT, DELETE and PATCH return JSON 401 for missing or revoked credentials
    and JSON 405 with `Allow` for accepted credentials. POST to `/graphql`
    returns a JSON error with HTTP 200. Posting to static files returns 405.

The HTTP handler consumes each fixed-length request body once, including
rejected requests, before it reads the next request on the connection.
It parses only supported form routes. Repeated, invalid or incomplete
lengths and unsupported transfer encodings result in 400 and connection
closure. Each of the seven supported methods uses the same sealed recorder.

## Stats pipeline

The operator holds an RSA-4096 key pair:
- **Private key**: offline, never in the repo, never on the server.
- **Public key**. Supply it to the server via `OPERATOR_PUBKEY`. Keep key files out of Git.

The server generates its own RSA-4096 signing key at first start
(`state/server-key.pem`).

Every observation — every HTTP request (`method`, `path`, `status`, `peer`,
`ua`, `bytes`, `route`, `duration_ms`), every auth event, and future
scavenger/edge events — becomes a **sealed record** (JSONL, one per line):

```
{"v": 2,
 "enc": {"alg": "RSA-OAEP-SHA256+A256GCM", "iv", "ct", "wrapped_key"},
 "seq": 12, "prev": "<sha256 of previous sealed envelope>",
 "sig": {"alg": "RSASSA-PSS-SHA256", "salt_len": 32, "value"}}
```

- **Confidentiality**: AES-256-GCM with a per-record key; the record key is
  wrapped with RSA-OAEP-SHA256 to the operator public key. Only the operator
  private key can read the contents — the server cannot.
- **Integrity/origin**: the sealed envelope is signed with the server key
  (RSASSA-PSS, salt 32). Pin the server public key separately to verify
  origin. The operator private key is used for decryption.
- **Tamper-evidence**: records are hash-chained — `seq` starts at 1 and
  increments, `prev` is the SHA-256 of the previous sealed envelope (genesis
  `0…0`); both fields are covered by the server signature. Deleting,
  reordering or mutating a line breaks the chain, which `tools/verify.py`
  reports (`chain: ok` / `BROKEN`). The chain resumes across restarts from
  `state/records.jsonl`; legacy unchained lines still participate as links.
  Every record is flushed and `fsync`ed before the next one.

### Record compatibility

FND-5 writes version 2 with the associated data `artexpit-v2`. It retains
the old reader for version 1 because the old counter initialisation and
signature encoding differ from the published formats. Version 1 is a
Loopwell-specific format. Both versions can share one sequence. Updating
the reader first lets operators verify either without rewriting history.
Reject unknown versions. No fallback to a different version after a
signature or decryption error.

**Legacy scanner review.** The single `nosemgrep` in
[`artexpit/legacy.py`](../artexpit/legacy.py) applies to
`python.cryptography.security.mode-without-authentication.crypto-mode-without-authentication`.
The [rule](https://github.com/semgrep/semgrep-rules/blob/develop/python/cryptography/security/mode-without-authentication.yaml)
looks for HMAC after CTR. The v1 reader authenticates the complete payload
with AES-GCM before starting the historical counter stream. A test checks
that an invalid tag prevents any counter processing. New records use
AES-GCM directly. Owner jwilliams99. Review expires 31 March 2027.
The [CI hygiene check](../.github/hygiene.py) blocks an expired exception.

Tests use [NIST AES-GCM example 2 for AES-256, pages 22–23](https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Standards-and-Guidelines/documents/examples/AES_GCM.pdf)
and OpenSSL for [RSA signatures and key wrapping](https://www.rfc-editor.org/rfc/rfc8017).
These are interoperability checks. The implementation has no independent
cryptographic certification.

### Telemetry event catalogue

New HTTP, login and session events carry `metrics_version: 2` inside the
encrypted payload. The payload version is independent of the envelope version.

| event | fields | meaning |
|---|---|---|
| `http-request` | `method`, `path`, `status`, `peer`, `ua`, `bytes`, `declared_bytes`, `completed`, `route`, `duration_ms`, `started_ms`, `trace` | One event per handled response, including interrupted writes. |
| `auth` | `outcome` (`created` or `failed`), `peer`, `account_id`, `duration_ms` | One outcome per login attempt. A successful login creates a session. |
| `session_expired`, `session_limit` | `peer` | The first admin or API request that removes an expired or exhausted session. |
| `api_key_issued` | `peer` | fake key issued by the hall-of-mirrors form |
| (planned) `scavenger_signal`, `scavenger_score`, `shadow_lockout` | Optional edge study | Behavioural detection. |

`bytes` counts body bytes accepted by the local socket. It excludes headers
and cannot establish how many bytes the client received. `declared_bytes`
is the response length before HEAD suppression. HEAD and 304 write zero body
bytes. A successful header-only reply counts as complete. A failed write
sets `completed` to false and retains the count up to that point.

The session store checks expiry and request limits on use. A client that
never returns produces no expiry event. Replaying an already removed token
does not create another event. Session events contain no cookie values.

The offline summary separates unversioned HTTP lengths and authentication
events from measured writes and attempts. Historical failures may appear
twice. Without a unique attempt ID they cannot be reconciled reliably.
Unknown measurement versions and records missing required measurement
fields count as unreadable.

All fields are attacker-originated data; they live only inside sealed
records, never in server logs.

[Record handling](../artexpit/crypto.py) uses the [locked library](../requirements.txt)
for RSA keys, OAEP, PSS and AES-256-GCM. The recorder and offline reader
validate private keys when loading them and reuse the loaded key.
The [v1 reader](../artexpit/legacy.py) retains the original public
signature check and uses the library for the legacy counter stream.
Both versions verify the server signature before opening the record.
Authentication must succeed before decoding a v1 payload. Keep the
operator and server keys distinct. A damaged key requires recovery
from a trusted backup.

The `Recorder` is thread-safe (one lock around seal+append). Startup
checks the retained chain and compares the signing key with the saved
public key before opening the database or listening. Operators still
need an independent trusted public key. See [recovery](recovery.md).

## Tools

- `tools/keygen.py` — operator key generation (run on your own machine).
- `tools/verify.py` — offline: verify server signatures, decrypt records.
- `tools/summary.py` — per-peer metrics from the decrypted JSONL: requests,
  bytes, wall-clock span, mean/p50/p95 response duration, auth attempts,
  sessions created, 4xx/5xx hits, top paths, deepest path.

## What is measured

The metric set maps to *time-to-abandon* and *actions spent* rather than
ArtexPot's hook rate: request counts, total response duration, bytes served,
session/login churn, and first-to-last-seen span per peer serve as proxies
for agent effort.

### Resource boundaries

See [limits and recovery](../README.md#limits-and-recovery). The server
caps admitted workers and interrupts them on shutdown. Requests rejected
before parsing cannot produce HTTP records. Paths and user agents in
the sealed stream are limited to 2,048 and 512 characters respectively.
Record storage uses numbered, signed segments with one continuous sequence.
Startup accepts a retained suffix after operator archival. Offline
verification expects the entire chain. Preserve an independent copy of
the last known sequence to detect loss of a complete final segment.

### Generated records

`artexpit.world.World` version 1 derives each consignment from one seed,
company, domain, employee count and order ID. Money is stored as integer
US cents. There is one customer, shipment, invoice, payment, manifest job,
incident and audit event per order. A shared order state describes the
shipment. Employee IDs are decimal. The first employee is a dispatcher and
the second, when present, is an auditor. Roles belong to generated records.
IDs are stable across seeds so the simulation must also check world identity.
Lookup generates only the requested group. Use full snapshots on small
fixtures only. Supported sizes are 1–10,000 employees.

### Account persistence

The SQLite access layer owns transactions and ordered migrations. Version 1
stores the scope and world fingerprint with generated accounts. Version 2
adds per-account display preferences. CI exercises both directions, including
upgrading a database that already contains an account. Creation serialises
the lookup and allocation of the next employee. The employee supplies the
role. A simulation has at most one account per generated employee.

### Committed changes

Migration 3 adds shipment overrides and a fictional audit trail. The
store serialises each edit in one immediate transaction. It checks the
generated account role and the current object revision, writes one
permitted change, advances the world revision and inserts one audit entry.
Any failure rolls the whole transaction back. Order and shipment views
apply the same override. The latest 50 visible events include shared
shipment changes and the signed-in employee's own preferences. The
generated audit dataset remains separately available under
`/api/v1/audit-events`.

### Export lifetime

Migration 4 records an immutable shipment delta and revision in one
transaction. Exports complete at creation. Data is reconstructed from
the pinned generator and delta. An export belongs to its creator, and
the snapshot limit rejects creation instead of discarding old results.
The public nightly tar uses revision zero. The offline reset deletes only
fictional rows from one selected database in a transaction. Stop the
service first so old in-memory sessions cannot survive a reset.

### Offline timelines

Each session gets a separate random correlation ID that grants no access.
Only the encrypted request payload carries it. A successful sign-in starts
the trace. Activity before sign-in and legacy requests remain unassigned.
The timeline uses millisecond wall-clock start times and monotonic elapsed
durations. Concurrent requests overlap, so gaps use the latest prior finish.
A path transition records consecutive observations, without inferring a
visitor's intent. Login and expiry totals include events outside a trace.
Worker CPU measures HTTP threads including recording. Process CPU and peak
resident memory also include the local client and harness.

## Local activity snapshot

The [optional publisher](../artexpit/activity.py) receives only HTTP
status and sent body bytes after the sealed recorder returns. A separate
thread replaces a single file every five seconds, even when idle.
This local feed is advisory. A compromised writer could report false
numbers. Use the offline verifier for evidence.

Version 1 is exactly 2,901 bytes in network byte order. The header contains
`LWA1`, start and update times in whole Unix seconds (two unsigned 64-bit
integers) and one byte for recording health (1 available, 0 failed).
Sixty rows end with the current UTC minute, oldest first. Each row has
six unsigned 64-bit values for counts of 1xx through 5xx responses and
total body bytes sent. Disconnects contribute the actual bytes sent.
The reader removes zero padding before startup. The first and last observed
minutes may be partial.

Read only `activity.bin` on the dedicated read-only mount using
`activity.read`. Reject unsafe files, future updates and malformed data.
Treat missing or invalid data as unavailable. Data over 30 seconds old
is stale. A new process or a backwards clock step starts a fresh window.
Do not fill earlier gaps or compare across starts. A recording failure
stops new counts and sets the health flag on the next update. A failed
publication leaves the previous file to age out and never blocks recording.
An interrupted temporary file can be inspected with the simulator stopped.
Keep the [installation boundaries](../README.md#optional-local-activity-counters)
in place even when running locally.
