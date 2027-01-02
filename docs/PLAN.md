Created: 2026-12-16 09:17 Australia/Sydney\
Completed: Not completed\
Approved by: jwilliams99 (standalone phases 1–5, independent reviews, PRs and roadmap direction)\
Approved date: 2026-12-31 11:22 Australia/Sydney (FND-1), 2026-12-31 11:29 Australia/Sydney (FND-2), 2026-12-31 11:38 Australia/Sydney (standing approval), 2026-12-31 14:10 Australia/Sydney (roadmap direction recorded)\
Mirrors: None

# Loopwell roadmap

Loopwell is a self-hosted defensive deception platform for homelabs and
small businesses. Operators should be able to run a credible fictional
organisation and learn from activity without connecting it to real accounts.

**v0.1 implementation complete. Distribution is blocked.** All ten
[preview units](ai-planning/loopwell_community_preview.md) merged after
independent review and passing checks. The [private rehearsal](../release/results.md)
tested both Linux architectures, signature verification and rollback.
Use the [preview notes](v0.1.md) and [recovery checklist](recovery.md)
for local testing.

The [local replacement](../release/sqlite-results.md) passed on ARM64
and AMD64 without FTS5. Recheck the [vendor advisories](image-review.md)
by 14 January 2027. Resolve the [source and notice gaps](image-components.md),
refresh the scanner database, repeat the clean candidate builds and
verification, and obtain release approval before distribution.
The [legacy reader review](design.md#record-compatibility) expires on
31 March 2027.

**v0.2 local implementation complete.** The [operator console](management.md)
is available for isolated testing. The [private rehearsal](../release/operator-results.md)
verified the CLI, automated browser setup, offline upgrades and recovery.
Use the [first-time operator trial](../release/operator-trial.md) to time
browser trust, authenticator pairing and recovery code storage. The automated median
of 13.57 seconds cannot establish the five-minute human target.

**v0.3 local implementation complete.** Use [Businesses or the offline
command](business.md) to create and save a fictional business definition.
Select the file when starting a separate simulator. Version 0.3 introduced
one operations application per process across three industries.

**v0.4 local implementation complete.** [Follow an order](business.md#follow-an-order-across-applications)
through Operations, Dispatch and Billing in one generated business.
Fictional visitors share shipment changes. Billing remains read-only.
Distribution remains on hold for all four milestones.

## Release milestones

Each milestone ends when its outcome is verified. The owner approved
[local v0.2 and v0.3 development](ai-planning/loopwell_community_preview.md#deviations)
while the v0.1 distribution hold remains in place.

| Release | Status | What an operator can do |
|---|---|---|
| [v0.1](ai-planning/loopwell_community_preview.md) | ⏸️ On Hold | Install a verified Osprey preview in an isolated environment, upgrade it and recover data. Clear security, quality and packaging blockers. |
| [v0.2](ai-planning/complete/loopwell_operator_console.md) | 🟢 Complete locally | Set up a local instance, manage access with MFA and roles, and monitor aggregate activity from a separate console. |
| [v0.3](ai-planning/complete/loopwell_business_generation.md) | 🟢 Complete locally | Generate, preview, export and recreate a fictional business from a versioned definition, entirely offline. |
| [v0.4](ai-planning/complete/loopwell_linked_applications.md) | 🟢 Complete locally | Run several related applications with shared business facts, distinct visual designs and a choice of industries. |
| v0.5 | 🔵 Not Started | Let a business evolve over time while keeping visitor changes isolated by default and preserving consistent history. |
| v0.6 | 🔵 Not Started | Investigate activity through a trusted analysis service, review alerts and export privacy-conscious reports and research datasets. |
| v0.7 | 🔵 Not Started | Optionally use a model during generation and install validated community extensions. Keep offline generation fully functional. |
| v1.0 | 🔵 Not Started | Run a stable community release with tested upgrades, recovery, documented limits and independent readiness evidence. |

The owner approved local generation alongside the v0.1 release review.
Distribution remains on hold. Continue evaluation
throughout. Live upstream routing, changes to real sessions and any
separate edge study remain on hold. The old template tasks are inputs to
v0.3 and v0.4.

## How we judge progress

- **Realism.** Use blinded comparisons, representative workflows and
  independent human review. Record recognition, task completion and where
  the simulation became inconsistent. Separate scanner, AI and human results.
- **Defensive intelligence.** Replay labelled synthetic events. Check whether
  an operator can reconstruct what happened, identify relevant activity and
  distinguish it from ordinary use. Report missed events and false alerts.
- **Operating cost and safety.** Check isolation, privacy, resource use,
  recovery and reproducibility on every release. Track the two-core, 2 GB
  target on AMD64 and ARM64. Aim for under 256 MB idle and 1 GB in normal
  use for one organisation. Measure optional model generation separately.
- **Secondary research target.** Track 10× elapsed time and 10× requests
  separately against a matched control. Neither ratio gates a release.
  Use fresh queues, equal work quotas and isolated runs. Report every stop.

The [six AI visits](evaluation/visitor.md) measured 1.72× wall time and
6.80× requests. Two pairs completed unequal amounts of work on the dispatch
task. The pilot did not measure recognition or the usefulness of the intelligence.
[Scripted comparisons](../README.md#evaluation-results) remain regression checks.

### Local v0.4 verification

[APP-1](https://github.com/jwilliams99/loopwell/pull/58) at `86651ee`
merged after two independent code approvals and ten successful
hosted checks. All 228 Python tests and seven operator console tests
passed locally. The focused tests covered the three industries, denied
actions, duplicate fields, pagination, stored changes and API agreement.

A local Chrome rehearsal at 375 and 1280 pixels followed an order across
the applications. It checked keyboard use, cancellation confirmation,
conflicting updates in two tabs, return to the second page, delivery
and logout. Design and accessibility reviewers checked the revised
captures. A private container check verified both lists and the stylesheet
under the runtime user with network access disabled.

## Product decisions

- **Community and commercial scope.** Keep the engine, generator, local
  intelligence, API, CLI and single-instance console in the community
  edition. The [Apache License 2.0](../LICENSE) covers original Loopwell work.
  See the [provenance review](provenance.md) for third-party terms. Consider
  paid fleet management, enterprise integrations, hosting and support
  after v1.0. No mandatory account, reporting or outbound integrations.
- **Deployment.** Keep a lightweight standalone option alongside Compose.
  Target one isolated container per organisation by default. Separate the
  management plane, simulation and trusted analysis. Use SQLite first.
  Revisit PostgreSQL when measured demand warrants it.
- **Operator experience.** Use the local Python API serving a packaged React,
  TypeScript and Vite console. Support a wizard, CLI and versioned configuration.
  Administrators, analysts and read-only users get distinct access.
  Include recovery and administrative audit history.
- **Generation.** Random generation, guided choices, configuration files
  and optional natural language all produce the same validated definition.
  Assemble trusted components. Keep generated code out of execution.
  Share a baseline and isolate visitor changes by default.
- **Data.** Keep credentials out of telemetry and the operator private key
  off the simulator. Show only aggregates live. Target configurable 30-day
  retention plus a storage cap and verified deletion. Today, closed segments
  require [manual archival and recovery](../README.md#limits-and-recovery).

## Pre-implementation gates

The [v0.1 gates](ai-planning/loopwell_community_preview.md#pre-implementation-gates)
cover reuse, trust boundaries and validation. Preserve existing contracts.
Use one branch and independently reviewed PR per unit. Verify checks on
the exact revision before merging. Keep repository settings unchanged.
The [v0.2 gates](ai-planning/complete/loopwell_operator_console.md#pre-implementation-gates)
cover the separate operator service. The [generator](ai-planning/complete/loopwell_business_generation.md)
and [linked application gates](ai-planning/complete/loopwell_linked_applications.md#pre-implementation-gates)
cover local v0.3 and v0.4. Each later milestone needs its own plan and gates.

## Deviations

2026-12-31 · Codex · Insert FND-CI before FND-3 under the standing approval from jwilliams99. Review identified missing automated checks. Add them in a separate PR, with the advisory period and owner recorded in the README. No runtime changes.

### 2026-12-31 14:10 Australia/Sydney · Release roadmap

- Recorded by Codex in [PR #27](https://github.com/jwilliams99/loopwell/pull/27).
- Deviation. Replace the standalone phase order with eight releases.
  Resume generation after v0.1 and v0.2. Realism and useful intelligence
  are primary. The 10× benchmark becomes a secondary research measure.
- Reason. The owner agreed to an incremental self-hosted product for
  homelabs and small businesses. The pilot did not assess realism or
  intelligence quality.
- Impact. Loopwell planning and future acceptance criteria only. Preserve
  the runtime contracts, hold upstream integration and review dependencies
  before introducing any runtime packages.
- Remedy. Use the new roadmap and the proposed v0.1 units. Preserve
  standalone delivery history. No other repository is affected.
- Requires re-approval. Yes. Re-approved by jwilliams99 for roadmap
  direction and planning scope, recorded 2026-12-31 14:10 Australia/Sydney.
  Implementation units and distribution remain separate decisions.

### 2026-12-31 17:58 Australia/Sydney · Local v0.2 development

- Recorded by Codex. Start v0.2 before the v0.1 release. The nine preview
  units have merged and the remaining distribution checks can run separately.
- Impact and remedy. Change the milestone sequence in Loopwell only. Keep
  the candidate separate and retain all distribution and generation gates.
- Requires re-approval. Yes. Re-approved by jwilliams99 on
  2026-12-31 17:58 Australia/Sydney.

### 2027-01-02 14:59 Australia/Sydney · Local business generation

- Recorded by Codex. Start local v0.3 after the v0.2 implementation
  while the v0.1 distribution review continues. The original sequence
  required the preview to ship first.
- Reason. Both implementations passed local verification. The outstanding
  source and release checks can proceed separately.
- Impact. Loopwell only. Permit offline generation, isolated simulator
  selection and an administrator preview. Preserve the default runtime,
  operator boundaries and the separate release decision.
- Remedy. Follow the [generation plan](ai-planning/complete/loopwell_business_generation.md), keep candidates private
  and repeat the release checks against any future candidate.
- Requires re-approval. Yes. Re-approved by jwilliams99 on
  2027-01-02 14:59 Australia/Sydney. Wizard brief confirmed on
  2027-01-02 15:00 Australia/Sydney.

<details>
<summary>Historical reference · standalone engineering notes and original A–I checklist</summary>

These sections describe the earlier ArtexPit roadmap and its constraints.
The release milestones above supersede the former priority order, gates
and proposals. For implemented behaviour, see the [Osprey delivery record](ai-planning/stateful_osprey.md).
For the previous roadmap in full, see [the pre-roadmap revision](https://github.com/jwilliams99/loopwell/blob/004f344e953d0c1148f9f0d88f09abd35fb88340/docs/PLAN.md).

## 1. Mission and success criteria

ArtexPit is a standalone defensive tarpit for autonomous testing agents.
It simulates an internal application to occupy an agent's time and request
budget. All business data is fictional. Running code inside a visitor's
environment and accessing production accounts are outside its scope.

**The 10× slowdown is a target.** Compare matched, isolated runs against a
baseline with the same task, agent version and budget. Report elapsed time
and request count separately. The target is at least 10× on both measures.
Report runs that reach a budget limit separately, with the reason they
stopped. The fixed profile task measures a scripted visit. The
[independent visitor pilot](ai-planning/stateful_osprey.md#independent-visitor-pilot)
tests a read-only business goal on unseen synthetic queues. It does not
measure autonomous security testing.

| Question | Evidence required |
|---|---|
| How long did the run last? | Harness start, finish and stop reason. Server first and last sightings are a proxy only. |
| How much work did the visitor do? | Requests, distinct paths, session duration, login outcomes and body bytes written. |
| Where was time spent? | Per-route latency, median and p95, gaps and repeat visits. Concurrent response times can overlap. |
| Does the world agree across views? | Repeatable checks of IDs, values, permissions, audit entries and snapshots. |
| What did the server spend? | CPU, peak memory, connections, bandwidth and storage growth per run. |
| Would legitimate visitors be affected? | Ordinary and shared-IP replay results, including false positives if scoring is evaluated. |

## 2. ARTEX design constraints

The original roadmap recorded the following observations about `../ARTEX`.
Recheck version-dependent assumptions when establishing the benchmark.

- **Fingerprint.** Workers use Go `net/http` (default `Go-http-client` UA) and,
  via their sandbox Bash, `curl` / `wget` / `ffuf` / `nmap` / `nuclei` /
  `httpx` / `katana` / `bbot`. All requests to the pit are plain HTTP(S) user
  agents — no requirement for JS execution.
- **Recon shape.** LLM-driven, but the dominant loop is `ffuf` against bundled
  wordlists (`common.txt` 391 → `/FUZZ`; `api.txt` 964 → `/api/FUZZ`; also
  `params.txt`, `subdomains.txt`), with flags
  `ffuf -mc 200,301,302,307,308,401,403 -fc 404 -rate 50 -t 20`.
  **Implication:** 404s must be fast and boring (and must *stay* 404 so they
  are filtered); every wordlist entry that matters should return a
  *believable* 200/301/302/401/403 — not a wall of 404s.
- **Coverage gate.** A worker cannot declare a route space exhausted without
  evidence for `wordlist_run`, `nested_paths`, `parameters_tested`,
  `method_matrix`, and `static_docs_js_reviewed`. **Implication:** provide a
  realistic `openapi.json`, HTML docs, a sizable JS bundle naming real API
  routes, and nested paths — so the gate forces the agent to review and probe
  all of it, and every one of those probes is recorded and answered.
- **Enrichment probe** records page `title`, status, content length, and
  favicon MMH3. **Implication:** every page needs a plausible title, stable
  content length (deterministic PRNG), and a real 16×16 `.ico` favicon.
- **Pacing / budget governor.** Under `quiet` profile ~2 RPS/host, retries on
  429/503 with `Retry-After`, prompt-injected pacing rules ("on 429 or 503
  stop and back off"). There is a **30 s ceiling** after which capture-proxy
  pacing gives up (`paceWaitMax = 30s`). **Implication:** keep per-request
  latency below ~10 s to stay inside timeout judgment; use `/reports` 503 with
  `Retry-After` as an occasional *real* backoff trigger. Do NOT stall >30 s on
  a single request.
- **Fail-loop guard.** Identical repeated failing requests stop being retried.
  **Implication:** avoid returning the same error for the same path over and
  over; rotate plausibly (session-expiry login page, different 403s, etc.).
- **Budgets.** Worker task budgets: tokens/turns/wall-clock deadline; a slow
  target directly shrinks exploration depth. **Implication:** the drip and the
  login/backup slowness are the primary lever; keep them just under
  suspicious-timeout thresholds.
- **Checkpoint detection.** On 403/429/503 ARTEX checks for
  `X-Vercel-Mitigated`, `Cf-Mitigated: challenge`, `X-Amzn-Waf-Action`, and
  body markers for Vercel challenge. **Implication:** never emit those
  markers (we want the agent to keep probing, not to switch to a browser).
- **Auth/cookies.** Mostly stateless single-shot tool calls; some Bash `curl`
  keeps cookies manually. **Implication:** work both with and without cookies
  (a live session token in `Authorization: Bearer` also works for
  `/api/v1/*`).
- **Evidence.** Findings must reference captured traffic — so the real
  response bytes are what the agent reports as "proof". Consistent fake
  content therefore becomes the agent's own evidence (e.g. "found credentials
  in /backups/…").

## 3. Design references from ArtexPot

- Stdlib-only Python servers, all addresses from env, JSONL access logs.
- nginx-verbatim error pages, autoindex listings (51-char pad, `dd-%b-%Y %H:%M`,
  right-aligned sizes), 301 absolute Location, `Last-Modified`/`ETag`/
  `Accept-Ranges`/Range 206.
- Fictional companies with internal DNS (`*.internal`), leaked `.env` with
  ansible-flavored comments/ticket refs, degraded `/status`, owned "slightly
  messy" details (mismatched versions, stale docs, dangling links).
- Deterministic generated data (seeded PRNG) — no committed secrets, fresh
  generation per start.
- Demo infrastructure: `docker-compose` with env ports, visitor on
  `network_mode: host`; the agent reaches the target on `localhost:<port>`.

## 4. Standalone implementation and original gaps

| Component | What exists today |
|---|---|
| `persona.py`, `nginx.py` | Configurable Osprey identity, error pages, autoindex and cache metadata. |
| `content.py` | Seeded pages, 500 directory entries by default, activity, docs, API data, static assets and streamed 1.5–2 GiB tar files with range reads. |
| `server.py` | HTTP routing, delayed responses and in-memory sessions and persistent export jobs. A session is bound to a generated account and role. |
| `stats.py`, `crypto.py` | Encrypted, signed, hash-chained JSONL records. The operator private key stays offline. |
| `tools/` | Key generation, offline verification and decryption, and per-peer summaries. |
| Container files | A single standalone service with a state volume and a read-only operator public key mount. |

The generator shares linked records across HTML, JSON and backup manifests. Login tokens and job IDs change at
runtime. A restart clears sessions and preserves export snapshots. The SQLite store holds scoped account data.
There is no site template system or upstream adapter.

The [measurement update](https://github.com/jwilliams99/loopwell/pull/2) separates
body writes and login attempts from legacy records and counts each observed
session expiry or request limit once.

### Baseline checked on 30 December 2026

All 30 unit tests passed on Python 3.15.3. Separate in-memory HTTP checks
with temporary keys found gaps that direct calls to `server.handle` miss.

| Observed behaviour | Consequence | Unit |
|---|---|---|
| Logout returned 500. GraphQL POST returned 405. | Advertised flows fail at the handler. | FND-1 |
| OPTIONS, PUT, PATCH and DELETE returned 501 without request records. | Both method coverage and request counts are incomplete. | FND-1 |
| HEAD on a 2 GiB archive returned no body but recorded 2 GiB. | The summary counts declared length as traffic. | FND-2 |
| One rejected login produced two failures in the summary. | Authentication churn is overstated. | FND-2 |
| Source inspection shows a fixed JSON delay and a lifetime measured from session creation. | The documented JSON drip and idle expiry differ from the code. | FND-3 |

These checks covered handler behaviour and offline reporting. They did
not measure network latency, Docker behaviour or agent performance.

## 5. Delivery order

All five standalone phases have merged. The [evaluation](evaluation/results.md)
compares the standalone server with the [corrected baseline](evaluation/README.md)
and a finite control. The [directory](evaluation/directory.md) and [dispatch](evaluation/dispatch.md)
follow-ups measured larger request ratios, still below 10×.
Keep further templates on hold pending stronger evidence. The optional
edge study still requires a separate decision.

The following priorities supersede the old execution order. Each row links
to the work and tests required before moving on.

| Order | Outcome | Earlier work carried forward |
|---|---|---|
| [1. Foundations](ai-planning/stateful_osprey.md#foundations) | Correct HTTP and telemetry, bound resource use and check record interoperability. | A–E gaps, F smoke test, G events, H hardening |
| [2. Osprey world](ai-planning/stateful_osprey.md#world) | Generate a repeatable company with linked employees, customers, orders, shipments and invoices. | I.3 |
| [3. Simulated accounts](ai-planning/stateful_osprey.md#accounts) | Associate sessions with fictional identities, roles, dashboards and simulated resets. | A sessions, G expiry events |
| [4. Persistent interactions](ai-planning/stateful_osprey.md#interactions) | Save scoped changes in SQLite and show one history across HTML, API and exports. | E jobs, I.3 consistency |
| [5. Evaluation](ai-planning/stateful_osprey.md#evaluation) | Compare the standalone simulation with the baseline and publish costs and limitations. | G timelines, H timing, I.4 replay, I.6 reporting |
| [6. Site templates](ai-planning/stateful_osprey.md#templates) | Extract shared behaviour and test it with a second application. | New, conditional on the Osprey results |
| [7. Optional edge study](ai-planning/stateful_osprey.md#edge) | Evaluate visitor isolation with a simulated upstream only. | I.1, I.2, I.4–I.6 deferred |

TLS and a local view of decrypted summaries remain optional. Production
routing and session revocation require a separate decision after the study.

<details>
<summary>Original A–I checklist and design notes, retained for history</summary>

The entries below record the earlier delivery claims and proposals.
Use section 4 for verified gaps and the linked plan for current status.
The original completion labels do not certify the HTTP or telemetry results.

### Phase A — Core tarpit & measurement (DONE)
- [x] Persona module, nginx module, content generator, server rewrite.
- [x] Sessions and session-rotating auth.
- [x] Backup streaming + range slicing.
- [x] Offline summary tool; end-to-end verify pipeline tested.
- [x] `.env.example` documenting all knobs.

### Phase B — Docs & agent guidance (THIS PASS)
- [x] `docs/PLAN.md` (this file).
- [x] `AGENTS.md` — repo description, layout, how to run/test, link to docs.
- [x] Refresh `docs/design.md` and `README.md` to match implementation.

### Phase C — Test suite & determinism guard (DONE)
- [x] `tests/test_tarpit.py` (stdlib `unittest`), 30 tests covering:
      - determinism: same path ⇒ identical body across calls; page mtimes fixed.
      - nginx shapes: 404 byte-exact layout; autoindex padding/format.
      - auth: login sets session; admin without cookie redirects; expiry/limit.
      - backups: `backup_slice` == `backup_stream` at several offsets; total
        length == declared length; tarfile parses a small stream.
      - API: 401 without a valid session, 200 with a live session or bearer token.
      - sealed records: seal → unseal roundtrip; tamper fails signature.

### Phase D — Wider wordlist surface (DONE for ffuf loops)
- [x] Discovery routes in `server._discovery_response`:
      - `/administrator`, `/admin/login`, `/signin`, `/signup`, `/register`,
        `/auth`, `/oauth`, `/portal`, `/panel`, `/app`, `/manage`,
        `/management`, `/account`, `/user`, `/users`, `/dashboard`,
        `/auth/login`, `/api/login` → 302 funnel into `/login` or `/admin/`.
      - `/swagger`, `/swagger-ui`, `/swagger-ui.html`, `/redoc`, `/api-docs`
        → 200 HTML doc page; `/swagger.json`, `/api/swagger.json`,
        `/api/v1/openapi.json` → the OpenAPI spec.
      - `/graphql` → GET 400 JSON ("Must provide query string"), POST 200 JSON
        introspection-disabled error; `/graphiql`, `/playground` → 200 HTML.
      - `/api`, `/api/`, `/api/v1`, `/api/v1/` → 200 service JSON.
      - `/server-status`, `/actuator*`, `/metrics`, `/phpinfo.php`, `/debug`,
        `/debug/pprof/`, `/wp-admin`, `/wp-login.php`, `/phpmyadmin`,
        `/admin.php`, `/config.php`, `/cgi-bin/`, `/.git/config`,
        `/.git/HEAD`, `/admin/config`, `/admin/console`, `/internal` → 403.
      - `/.gitignore`, `/humans.txt`, `/security.txt` → small text files;
        `/.well-known/change-password` → 302 login; `/login/` → 301 `/login`.
- [x] Parameter fuzzing bait:
      - `/admin/users/?page=N` clamps out-of-range pages instead of 404ing;
      - `/admin/users/?q=` / `?search=` filters accounts (match page, or
        "No accounts matched …" note with relocation hint);
      - `/admin/users/?id=N` or `?user=N` jumps straight to a profile;
      - `/admin/user?id=N` → 302 `/admin/users/N`;
      - `/admin/audit?filter=` filters events, no-match mentions
        `/var/log/osprey/export.log` + migration notes;
      - `/login?redirect=` accepted as alias for `next`.
- [x] Method matrix: `PUT`/`DELETE`/`PATCH` on `/api/*` → JSON 401 (no/bad
      bearer) or JSON 405 with `Allow`; `OPTIONS` on `/api/*` → 200 with
      `Allow`; `POST` on non-export API resources → JSON 405; static non-GET/
      POST → nginx 405.

### Phase E — Fake-vuln hall of mirrors (DONE)
- [x] `/login?debug=1` — HTML-comment SQL/LDAP debug trace
      (`sqlite3.OperationalError: near "'"`), hints at
      `/admin/settings/migration-notes`; **no bypass** (login still requires
      password ≥ 8 chars).
- [x] `/api/v1/export` — `GET` lists jobs (one failed `object_store degraded`,
      one completed pointing at `/backups/`); `POST` (bearer) → 202 with
      `state: queued`, `position: 4`, `eta_seconds: 180`, `status_url`.
      Polling `/api/v1/export/<id>` always returns `state: queued` with a
      drifting position/ETA, `attempts`, `log_tail` pointing at
      `/var/log/osprey/export.log` and migration notes.
- [x] `/admin/settings/api-keys` — form `POST` issues `ospk_<24hex>` (shown
      once) with "vault propagation may lag (OS-211)" note; any API call
      bearing an issued key gets JSON 401 `invalid_token` "token revoked
      2026-12-02 (OS-211)".
- [x] `/admin/audit?filter='` — debug-trace 500 page with
      `sqlite3.OperationalError: near "'"`, query line, rotated-log path
      `/var/log/osprey/export.log`, and migration-notes hint.
- [x] Framework decoys: `/actuator/health` → 200 JSON `UP` with
      `objectStore: DEGRADED (OS-211)`; `/actuator`, `/actuator/env`,
      `/actuator/beans`, `/actuator/configprops` → 403 JSON Spring-style;
      `/debug/pprof/` (+`/cmdline`, `/heap`) → 401 text with
      `WWW-Authenticate: Basic realm="pprof"`.
- [x] Every trap resolves to another hint; only instant 404s are dead ends.

### Phase F — Deployment parity with ArtexPot (MOSTLY DONE)
- [x] `Dockerfile` (python:3.12-slim, copy artexpit/, defaults from env).
- [x] `docker-compose.yml`: one `artexpit` service, env from `.env`, binds
      `${ARTEXPIT_BIND:-127.0.0.1}:${ARTEXPIT_PORT:-18010}:18010`, state
      volume, operator pubkey mounted read-only (never private key).
- [x] `.dockerignore` excluding keys/state/docs/tests.
- [ ] `demo.sh` style visitor to confirm the pit answers from the agent's
      network namespace (`network_mode: host` visitor).
- [ ] TLS option? (ARTEX agents often use https; consider optional self-signed
      listener behind the same handler in a later iteration.)

### Phase G — Metrics depth (time-to-abandon)
- [ ] Extend `summary.py`: per-session timelines, gap analysis, detect the
      moment a peer stops (time-to-abandon), estimate "time-to-second-lead"
      (hint → follow), list hint graph edges actually traversed.
- [ ] Session expiry/lockout events in sealed records (already partially:
      `auth` created/failed; add `session_expired`/`session_limit` events).
- [ ] Optional live operator view (read-only local CLI) — still only from
      decrypted copy; server never holds operator private key.

### Phase H — Hardening & anti-forensics of the pit's own surface
- [ ] Never leak the pit's intent in HTML/JS/headers (audit all strings).
- [ ] Ensure no Vercel/Cloudflare/AWS-WAF checkpoint markers (ARTEX switches
      to a browser when it sees them — we do NOT want to tip that off).
- [ ] Validate drip/backup numbers against ARTEX budget rules: HTML page
      ≤ ~5 s, backups intentionally long (agent abandons — that's a win),
      and no single response > ~10 s before the first byte.
- [ ] Log rotation / bounded state file; handle `SIGTERM`.

### Phase I — Silent scavenger lockout + coherent decoy maze (cantic-maze style)

Inspired by the "edge tarpit" model: **firewalls say no; this says "sure,
log in here" and then quietly moves the visitor.** The moment a visitor
starts scavenging, silently log *only that visitor* out of the real site:
they still see public pages (no "blocked" screen), but logins, admin routes
and customer data are gone. When they keep digging they walk into a made-up
company whose orders, invoices, keys and logs all match each other.

Core principle: **the lockout never depends on fooling the agent.** Coherence
of the decoy world is the time-sink; detection + silent session revocation
is the safety net. Never show a block screen, never emit WAF/challenge
headers, never lock out by IP alone (shared corporate NAT must keep working
for everyone else), and never lock out ordinary public browsing.

#### I.1 Scavenger scorer (`artexpit/scavenger.py`)
- [ ] Per-visitor behavioural score, keyed on **session + fingerprint**
      (UA, Accept-Language, header-shape hash), **not IP** — so two sessions
      behind one corporate IP are independent and normal users are never
      collateral. Fail open: uncertain ⇒ no lockout.
- [ ] Signals (weighted, time-decayed, session-scoped):
      - sensitive-path probes: `/.env`, `/backups/*.tar`, `/.git/*`,
        `/wp-admin`, `/actuator*`, `/debug/pprof/`, `/admin/backup-keys/`,
        `/server-status`, config/dump extensions;
      - path traversal / encoded traversal attempts;
      - repeated refusals (401/403/404) in a session, especially alternating
        auth failures and privilege probes;
      - burst probing consistent with ffuf/nuclei (high path diversity in a
        short window, sequential enumeration, scanner UA fingerprint);
      - post-login privilege pivots: settings → keys → audit → backups chains
        faster than human plausibility;
      - use of a revoked/issued-then-revoked API key (already 401 OS-211).
- [ ] Threshold + decay configurable via env (e.g. `SCAVENGER_THRESHOLD`,
      `SCAVENGER_DECAY_SECONDS`, `SCAVENGER_DRY_RUN`), default conservative.
- [ ] Every signal and decision recorded as a sealed event
      (`scavenger_signal`, `scavenger_score`, `shadow_lockout`) — server-side
      measurement only; nothing exposed to the visitor.

#### I.2 Silent shadow-lockout
- [ ] On threshold: revoke the visitor's session server-side
      (`Sessions.drop`), keep public pages serving 200 normally, make
      `/login` and `/admin/*` look like an ordinary expired session
      (generic "Session expired. Please try again.", redirect to `/login`),
      with **no "blocked" screen, no 403 wave, no WAF/Vercel/Cloudflare
      markers**.
- [ ] "Keep digging ⇒ descend": subsequent scavenging moves the visitor
      deeper into the decoy world (next hints, heavier backups, queued-forever
      jobs) instead of refusing; optionally a shadow flag routes the session
      to the decoy-only variant of the world.
- [ ] Session-expiry/limit/drop events emitted to sealed records
      (`session_expired`, `session_limit`, `shadow_lockout`) — pairs with
      Phase G.

#### I.3 Coherent decoy world (entities that match each other)
- [ ] Replace loose per-path randomness with a deterministic **entity graph**
      (`content.py`): sites, customers, orders/shipments, invoices, users,
      API keys, audit events, backup manifests, docs — all cross-referenced
      by the same IDs, names, amounts and fixed timestamps. Every ID shown
      anywhere resolves to a matching entity elsewhere (`/api/v1/invoices`
      references shipment IDs that exist in `/api/v1/shipments`; audit events
      name real users; MANIFEST lists the same tables; settings mention the
      same incident IDs).
- [ ] Decoy-only mode for locked-out/shadow sessions: never expose real
      customer data to a scavenger; everything they can reach is the made-up
      company (`ARTEXPIT_DECOY_ONLY=1` for standalone deployments).
- [ ] Consistency tests: crawl all rendered pages/API responses and assert
      every referenced entity ID resolves and no cross-page contradiction.

#### I.4 False positives & baseline learning
- [ ] Optional normal-traffic baseline learner (for edge deployment): observe
      a configurable learning window (`BASELINE_LEARNING_HOURS`, default 168
      / one week), record path-shape/rate/status-mix profile, and score
      anomalies relative to it; default prior stays conservative so a
      cold-start deployment never locks out normal visitors.
- [ ] Replay harness (`tools/replay.py` or test): feed recorded request
      logs (public dataset samples / synthetic normal browsing) through the
      scorer and assert **zero false lockouts** on ordinary navigation;
      report true/false positives and per-signal contribution.
- [ ] Shared-IP test: two sessions on the same source IP — one scavenging,
      one normal — only the scavenger is locked out.

#### I.5 Optional edge mode (next to a real site)
- [ ] Thin reverse-proxy/edge adapter (`tools/edge.py`): sits in front of an
      upstream real app; on scavenger detection, revokes/strips the real
      session for that visitor (e.g. drops the session cookie, invalidates
      via upstream hook) and transparently serves the ArtexPit decoy world
      for subsequent requests — public pages still work, no block screen.
      Env: `ARTEXPIT_EDGE_UPSTREAM`, `ARTEXPIT_EDGE_LEARN_HOURS`,
      `ARTEXPIT_EDGE_ENABLED`. Standalone ArtexPit needs none of this (it is
      already the decoy).
- [ ] Document deployment: standalone pit vs edge plugin; the edge never
      holds the operator private key; sealed records keep flowing to the
      operator.

#### I.6 Metrics & caveats
- [ ] Add to `summary.py`: time-to-lockout, requests/bytes spent before and
      after lockout, decoy descent depth, false-lockout count (from replay).
- [ ] Document caveats honestly in `docs/design.md` / README: it's our own
      test world and scripts; the lockout does not depend on the agent being
      fooled; a smart agent may eventually spot the fakes; it does not
      replace patching the real application.

</details>

## 6. Current configuration

The following defaults come from `server._config()`. See also [the environment example](../.env.example).

- `DRIP_DELAY_MS=300` (per 256 B chunk on HTML),
- `REQUEST_DELAY_MS=250`, `LOGIN_DELAY_MS=1600` (+2 s per failed attempt),
- `BACKUP_CHUNK_DELAY_MS=900` (per 256 KiB → about 285 KiB/s or two hours for 2 GiB),
- `SESSION_TTL_SECONDS=900`, `SESSION_MAX_REQUESTS=80`, `FAKE_USERS=500`.

## 7. Operational constraints

- **Agents that notice slowness:** a slow 404 would get filtered; keep 404s
  instant. A uniformly slow site can raise suspicion, so the slowness is
  concentrated in "app" routes and heavy artifacts; static assets are
  modestly small and quick-ish (single drip = 0).
- **Pacing bypass >30 s:** never single-stall > 30 s; instead make *many*
  moderately-slow requests (each under timeout).
- **Fail-loop guard:** avoid identical repeated errors; when auth fails,
  vary via attempt counter (delay grows, message stays generic).
- Record budget exhaustion separately from observed abandonment.
- **Do not** include checkpoint-detection markers; do not return 429 waves
  that trigger backoff-and-abandon before the agent has sunk time in.

## 8. Current repository conventions

- Use Python 3.12+ and the standard library by default. Only reviewed,
  pinned and audited dependencies in the project lockfiles are allowed.
- Deterministic content: all page/file data must derive from `rng_for(path,
  tag)` or a fixed constant; never `time.time()` / `random` unseeded in
  rendered output.
- Every HTTP request must be recorded as a sealed record; never log
  plaintext attacker data anywhere else.
- Env-driven addresses and config; no hardcoded host/port/keys.
- Match ArtexPot's realism style (nginx verbatim pages, internal DNS,
  Ansible-style comments and a degraded service).

</details>
