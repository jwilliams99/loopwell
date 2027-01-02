Created: 2026-12-31 17:40 Australia/Sydney\
Completed: 2027-01-02 14:15 Australia/Sydney\
Approved by: jwilliams99\
Approved date: 2026-12-31 17:58 Australia/Sydney\
Mirrors: None

# Loopwell operator console

**v0.2 local implementation complete.** All eight units merged after
independent reviews and ten successful hosted checks per PR. The timed
installation target was exercised with an automated local client.
Human setup and native browser trust still need a usability trial.
Distribution remains on hold.

**Operator goal.** A homelab or small-business operator can set up one
Osprey instance, enrol a second factor and see the first recorded request
in about five minutes. A second operator can sign in with less access.
Everything works offline once the software is available locally.

The owner approved all eight units through independently reviewed PRs
and an [early local start](../loopwell_community_preview.md#deviations).
The [distribution hold](../../image-review.md) remains in place for the
image and derived bundles. Use isolated local tests only.

## Operator journey

1. Run a local command to check prerequisites, choose an empty installation
   directory and validate an offline operator **public** key. Show the
   fingerprint and the proposed loopback addresses before writing anything.
2. Use a short-lived code from the terminal to open first-run setup. Choose
   an administrator password, verify a time-based one-time password (TOTP)
   and save single-use recovery codes offline. Close setup atomically.
3. Confirm the configuration in the wizard or CLI. The local launcher
   applies the validated settings and starts the simulation. Show whether
   fresh counters have arrived and when they were last updated.
4. Invite a colleague locally, change access or revoke a session. Check the
   administrative history. Keep visitor investigations in the existing
   offline tools.

| Permission | Read-only | Analyst | Administrator |
|---|---|---|---|
| View current counts, recording health and freshness | Yes | Yes | Yes |
| Compare recent time windows and HTTP status classes | No | Yes | Yes |
| Manage installation settings, invitations, roles and other sessions | No | No | Yes |
| View administrative audit history | No | No | Yes |

All roles manage their own password, factors and sessions with fresh
verification. Nobody can read sealed records, raw requests or operator
private keys through the console. Keep the last active administrator.
Use one server-side permission table for the API and CLI. Derive the
available interface actions from it.

## Pre-implementation gates

### Prior-art and reuse check

Checked the Python API, simulated HTML and scripts, CLI, packaging,
storage, CI and tests at `1769246`. There is no real operator frontend,
identity provider, worker or separate management API. Recheck the
relevant files against main before each phase.

| Existing surface | Decision |
|---|---|
| [Server](../../../artexpit/server.py), [console](../../../artexpit/console.py) and [storage](../../../artexpit/storage.py) | Keep fictional identities, cookies, routes and SQLite migrations intact. Create a separate Python package, process, service identity and SQLite data access layer for operators. Reuse the ordered transactional migration pattern and [migration tests](../../../tests/test_storage.py). |
| [Key generator](../../../tools/keygen.py), [recorder](../../../artexpit/stats.py), [reader](../../../tools/verify.py) | Keep key generation offline. Reuse public-key validation. Count only successfully sealed HTTP events after the recorder returns. Preserve signatures, sequence, v1/v2 reading, v2 writing and storage failure handling. |
| [Configuration](../../../.env.example), [Compose](../../../docker-compose.yml), [recovery](../../recovery.md) | Map a versioned allowlist to existing simulator settings. Keep existing standalone and Compose commands working. The host launcher owns file writes and process control. The web service gets no shell, Docker socket or arbitrary paths. |
| [Python lock](../../../requirements.txt), [Makefile](../../../Makefile), [checks](../../../.github/workflows/checks.yml), [coverage](../../../.github/gates.py) | Use the locked PyCA library for password hashing, TOTP and authenticated seed encryption. Cover new packages in all checks. Build the roadmap’s React, TypeScript and Vite application separately and serve static files from the management origin. Keep Node and operator code outside the simulator image. |

### Threat model

Apply the input validation, secret management, least privilege, abuse
prevention and supply-chain controls in
`~/.agents/warp-rules/SECURITY_BY_DEFAULT.md`. Treat the simulator,
browser input, imported configuration and snapshot files as untrusted.

| Boundary and assets | Controls and tests |
|---|---|
| Terminal → first administrator | No default account. Generate a short-lived, single-use bootstrap code only for an explicitly initialised empty store. Limit retries and concurrent claims. Missing state on restart must fail closed. Never put codes in URLs, arguments or logs. |
| Browser → local API | Require loopback HTTPS with verified local trust. No silent trust-store changes or certificate bypass. Validate host, origin, methods, content type and request bounds. Deny cross-origin access, framing and unsolicited writes. Use a restrictive content security policy, CSRF defences, timeouts, rate limits, redacted errors and no caching of sensitive responses. |
| Simulator → operator session | [Cookies cross ports](https://www.rfc-editor.org/rfc/rfc6265#section-8.5). Use opaque, short-lived credentials kept in memory and sent only in explicit same-origin authorisation headers. Reject cookies as operator authentication. No browser persistence, third-party scripts or external requests. Test both directions with a real browser. |
| Operator → account store | Salt and hash passwords with [Argon2id](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Encrypt [TOTP seeds](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html) with separate management key material. Store digests of codes and session tokens. Reject replays atomically. Require password plus a recovery code to replace a lost factor. Revoke sessions, enrol a fresh factor and audit recovery. |
| Operator → privileged actions | Deny by default. Recheck identity, scope and permission on every action. Require fresh MFA for sensitive changes. Expire idle and absolute sessions, rotate on authentication and revoke on logout, disablement, role or credential change. Bound audit retention by age and size. Record actor ID, action, target ID, time and outcome without secrets or visitor data. |
| Simulator → counters | Publish an opt-in, fixed-size, versioned snapshot atomically to a dedicated directory. The service reads only that directory with read-only access. Reject links, devices, oversized or invalid data and unexpected fields. No shared database, record volume, key or control channel. Treat counts as advisory even when fresh. |
| Build → local installation | Lock and audit all dependencies including build tools. Check licences, notices, provenance, SBOMs and signatures. Use separate least-privilege identities and private directories. Document secret backend, rotation, expiry, backup and recovery. Reject missing secrets and insecure permissions. |

Use [OWASP API guidance](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
when reviewing the service. A compromised host is outside the isolation
guarantee. Exclude public access, upstream routing, fleet management,
external identities, visitor-level analytics, generation, AI and automatic
deletion of existing sealed segments. Leave repository settings unchanged.

## Delivery rules

Work in order, one branch from current main and one independently
reviewed PR per unit. Start each phase in this document before writing
code. Link the PR on opening. Verify the exact head, base and all
required checks before every merge. Update status after verification.

Write failing behaviour tests first, starting with denials. Each unit
runs the full local gates and hosted checks, including coverage, secrets,
static analysis, dependency, image and migration checks where applicable.
Use disposable keys, isolated storage, scratch ports and synthetic events.
Record skipped tests and blockers. No phase finishes with missing evidence.

## Phase 1 — guided installation and safe monitoring

**🟢 Complete** · Started 2026-12-31 17:58 Australia/Sydney.
Completed 2027-01-02 12:23 Australia/Sydney.
Rechecked the gates against `1bf46c0`. The simulator settings, public key
reader, Compose file and image boundaries are unchanged from the review.

OPS-1 passed 153 local tests and ten hosted jobs. Two independent
reviewers checked the command. A disposable installation matched the
offline fingerprint and rendered a separate Compose volume, loopback
port and read-only public key. No services started during setup.

OPS-2 passed 164 local tests, two independent reviews and ten hosted jobs.
The isolated Python server reported a success and a missing route within
5.1 seconds. A failed bind preserved the previous snapshot. The Compose
overlay rendered the dedicated mount.

OPS-3 passed 177 local tests, two independent reviews and all ten hosted
jobs. An offline TLS handshake and migration rehearsal passed. The isolated
simulator image omitted management code. Its UID 65532 could neither list
nor write a synthetic private directory owned by UID 65531.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [OPS-1](https://github.com/jwilliams99/loopwell/pull/41) | ✅ Complete | Add a versioned, non-secret configuration and a shared validator for wizard and CLI. Offer a dry run and an explicit local apply. Preserve existing state, refuse unsupported settings and avoid shell interpolation. | Test valid defaults, unknown versions, invalid keys, unsafe paths, port collisions, partial writes and repeat runs. Check standalone and Compose output against existing settings. |
| [OPS-2](https://github.com/jwilliams99/loopwell/pull/42) | ✅ Complete | Add optional aggregate publication and a strict reader. Keep a rolling hour of minute counts by HTTP status class, total bytes, recording health and update time. Refresh within ten seconds. Mark data stale after thirty seconds. | Check concurrent counts against synthetic sealed events, idle heartbeats, restart gaps, clock skew and failed recording. Test malformed files, symlinks, a full disk and disabled mode. Assert no visitor fields or new public route. |
| [OPS-3](https://github.com/jwilliams99/loopwell/pull/43) | ✅ Complete | Prepare the isolated management runtime, trusted local HTTPS setup and launch command. Add a separate SQLite store with ordered migrations, bounded audit history and private secret loading. Keep network access disabled until OPS-5. Extend CI, coverage and ownership checks to new paths. | Exercise clean, populated, repeated and interrupted migrations, rollback and restoration in CI. Check missing or weak secrets, refused non-local binds, permissions, cross-process isolation and absence of management files in the simulator image. |

## Phase 2 — management access

**🟢 Complete** · Started 2027-01-02 12:23 Australia/Sydney.
Completed 2027-01-02 12:39 Australia/Sydney.
Rechecked the gates at `ff8a17b`. Use the management store, local TLS
context and audited PyCA dependency. The fictional account and session
code remains outside the operator trust boundary.

OPS-4 passed 194 local tests and ten hosted jobs. Two independent reviewers
verified the revised session and audit boundaries. A voluntary factor change
must finish in its originating fresh session.

OPS-5 passed 207 local tests, independent HTTP and security reviews and
ten hosted jobs. Real TLS tests exercised role boundaries and refusal
of untrusted connections. Hosted Python coverage reached 93%.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [OPS-4](https://github.com/jwilliams99/loopwell/pull/44) | ✅ Complete | Implement bootstrap, local invitations, password plus TOTP enrolment and sign-in, one-time recovery, role policy, administrative audit and session revocation in one service shared by CLI and API. | Test simultaneous claims, replay, expiry, throttling, enumeration resistance, lockout recovery, last-administrator races, revocation after restart and all role and account boundaries. Check logs and backups for exposed secrets. |
| [OPS-5](https://github.com/jwilliams99/loopwell/pull/45) | ✅ Complete | Expose a versioned loopback API for setup, sign-in, account management, audit and aggregates. Serve only packaged local assets. Enforce the threat model before opening the listener. Document the API and CLI contracts. | Exercise HTTPS trust and refusal, host and origin checks, CSRF, request limits, invalid payloads and session expiry. Test every role on every endpoint, unauthenticated and forbidden responses, cross-account leakage and simulator credential rejection. |

## Phase 3 — browser console and rehearsal

**🟢 Complete** · Started 2027-01-02 12:39 Australia/Sydney.
Completed 2027-01-02 14:15 Australia/Sydney.
Rechecked the gates at `edcf957`. The operator approved a light,
high-contrast, deep blue console with guided setup and monitoring first.
Use the existing HTTPS origin, access policy and snapshot contract.
OPS-6 passed all ten hosted checks, 207 Python tests and two transition
tests. Independent design and implementation reviews led to clearer
recovery instructions, expiry handling and single-line recovery codes.
Chrome passed the 1280 px and 375 px setup, keyboard, MFA, sign-in,
settings preview, recovery and origin-isolation flows. The test transport
pinned the fixture certificate. OPS-8 tested trust during automated setup.

OPS-7 passed all ten hosted checks, 208 Python tests, seven frontend
tests and the desktop and phone browser flows. The overview counted
76 synthetic requests and 30 in the last 15 buckets. Two reviewers
checked the final fixes for idle expiry, failed sign-out, restart
detection and the overlap between session checks and factor replacement.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [OPS-6](https://github.com/jwilliams99/loopwell/pull/46) | ✅ Complete | Confirm the UI brief in root `PRODUCT.md` and `DESIGN.md`. Package the local React, TypeScript and Vite wizard, sign-in and recovery flows. Add locked frontend build, lint, formatting, type, component, browser and dependency gates. | Verify offline loading and setup parity with the CLI. Check keyboard, focus, reduced motion, desktop and phone layouts, accessible error recovery, two-origin isolation and absence of credentials from browser storage and logs. |
| [OPS-7](https://github.com/jwilliams99/loopwell/pull/48) | ✅ Complete | Add live overview, role-specific trends, access management and audit views. Show missing, stale, failed and restarting sources distinctly. Never show a missing count as zero. | Replay labelled events in a browser. Compare views by role with API results. Test revocation mid-session, lost connectivity, stale data, re-enrolment and recovery. Review accessibility, visual hierarchy and responsive behaviour for both UI units. |
| [OPS-8](https://github.com/jwilliams99/loopwell/pull/49) | ✅ Complete | Finish offline packaging, setup instructions, upgrade and rollback evidence. Time three clean guided installations. Verify one complete CLI installation and one upgrade from v0.1. | Record each time, prerequisites and any interventions. Target a median of five minutes or less from launch to first visible sealed request, including trust setup, administrator enrolment and MFA. Test offline operation, backup, restore, resource use and dependency inventories on Linux ARM64 and AMD64. Restore a backup predating an account disablement, role removal and MFA replacement. Prove all three stay revoked. Identify emulation. |

OPS-8 passed 211 Python tests, seven frontend tests, both browser
layouts and all ten hosted jobs. Two reviewers checked the recovery
command, packaging and documentation. Three clean automated installs
took 13.57, 13.68 and 11.87 seconds. A separate CLI installation
passed. Native ARM64 and emulated AMD64 passed offline operation,
upgrade, rollback and revocation tests. No release was published.

The [OPS-8 rehearsal](../../../release/operator-results.md) records automated
timings, offline platform tests, restore evidence and remaining human
validation. The [installation workflow](../../../release/operator.md)
keeps both application archives private.

## Verification and rollback

Start timing with verified software, a supported host, an authenticator
and an operator public key available. Report preparation time separately.
Compare idle and normal memory use with the [roadmap targets](../../PLAN.md#how-we-judge-progress).
Measure simulator overhead with publication on and off. Record observed
limits and unresolved risks. Keep automated timings separate from human
usability evidence.

Before upgrade, stop writers and back up both stores and their respective
keys separately. Rehearse on copies. To revert, stop management, revoke
sessions, disable publication, restore the prior simulator configuration
and matching backup if needed, and follow the [recovery checks](../../recovery.md).
Verify signing identity, chain continuity, simulation data and access.
Preserve newer evidence separately. Keep management closed during restore.
Require the operator to reconcile accounts, roles and enrolled factors
against trusted current records. If those records are missing, keep
access disabled. Invalidate all sessions, invitations and recovery codes.
Never reopen bootstrap automatically.

Completion requires all eight merges, verified acceptance evidence and
documented recovery. The owner decides distribution separately after
the [image](../../image-review.md) and [component](../../provenance.md) reviews.
Generation remains behind both roadmap milestones.

## Deviations

None recorded
