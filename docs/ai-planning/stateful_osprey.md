Created: 2026-12-30 17:18 Australia/Sydney\
Completed: Not completed\
Approved by: jwilliams99 (standalone phases 1–5, independent reviews and PRs)\
Approved date: 2026-12-31 11:22 Australia/Sydney (FND-1), 2026-12-31 11:29 Australia/Sydney (FND-2), 2026-12-31 11:38 Australia/Sydney (standing approval)\
Mirrors: None

# Stateful Osprey Logistics

**Current status.** Standalone delivery and its evaluation follow-ups are
complete. The [release roadmap](../PLAN.md) now governs sequencing.
Start with the [v0.1 plan](loopwell_community_preview.md). Earlier evaluation decisions
below describe what was known at the time. Generation follows the security
and management foundations. The optional edge study remains on hold.

**Original direction.** Build Osprey as the reference application for the
standalone tarpit. Validate its behaviour and operating cost before extracting
a site generator. The [master roadmap](../PLAN.md) records the mission,
current gaps and original A–I checklist.

**First end-to-end example.** In a fresh simulation, a dispatcher signs in,
opens a shipment linked to a customer order and changes its status. The API
and console agree. An auditor can read the change but cannot edit it. After
logout and a restart, a new session for the dispatcher sees the same shipment
and one matching audit entry. A second simulation using the same seed still
shows the original shipment.

## Proposed design decisions

- **Generate once, read consistently.** A configurable seed, generator version,
  persona and world size define the fictional company. Derive records by
  entity type and stable ID. HTML, JSON, documents and snapshots read the
  same records. Keep generation local and deterministic with Python 3.12+
  standard library code. No runtime language model or external data service.
- **Separate the generated baseline from changes.** Use `sqlite3` for scoped
  changes and fictional audit history. Give each simulation its own identity
  and storage boundary, independent of the seed and client IP. A reset
  discards only the selected simulation's changes. Keep signing keys and
  sealed observations outside reset scope.
- **Make the rendering contract explicit.** The current repository rule
  requires stable bytes per URL. Preserve this for generated static content.
  For mutable views, preserve stable business data for a given world version,
  revision, authorised account and request. Session secrets remain fresh.
  The standing approval covers this rendering contract. Update `AGENTS.md`,
  design notes and tests together.
- **Separate account identity from session lifetime.** Persist fictional
  identities and permitted preferences. Keep sessions short-lived and
  disposable. End existing sessions on restart. Resolve the same simulated account on a later login within
  the same simulation. Never treat a submitted name as proof of a role.
- **Keep the two histories separate.** A fictional audit entry may contain
  generated actor IDs and allowed business changes. Real request metadata
  belongs only in the sealed recorder. Never copy submitted credentials,
  session cookies or raw visitor input into the world, exports or logs.

## Pre-implementation gates

### Prior-art and reuse check

Checked the HTTP handler, HTML and JavaScript generation, API, archive
streams, command-line tools, tests, environment example and Docker packaging.
There is no separate worker, frontend service, MCP server, database layer
or replay tool in this workspace.

| Existing code | Reuse and proposed boundary |
|---|---|
| `artexpit/persona.py`, `artexpit/nginx.py` | Retain persona configuration, stable times, nginx response shapes and validators. |
| `artexpit/content.py` | Reuse `rng_for`, `user_for`, renderers, `backup_stream` and `backup_slice`. Introduce a shared world model because `api_list`, `api_object` and audit generators currently choose related data separately. |
| `artexpit/server.py` | Extend `Sessions`, `handle`, `_handle_login`, `_handle_admin`, `_handle_api` and `TarpitHandler`. Put permission checks and business transitions in shared functions used by both HTML and API requests. |
| New SQLite data access layer | Current dictionaries cannot restore changes after restart. Encapsulate all reads, transactions and versioned migrations here. Keep SQL out of handlers and templates. |
| `artexpit/stats.py`, `artexpit/crypto.py`, `tools/` | Extend `Recorder`, `verify.py` and `summary.py`. Preserve legacy record reading and the offline key boundary. Add a separate harness because the summary cannot observe client stop reasons or server resource use. |
| `tests/test_tarpit.py` | Retain fast direct tests. Add HTTP tests with temporary state, a loopback scratch port, throwaway keys and synthetic visitors. |

### Threat model

| Asset and boundary | New exposure | Required controls and evidence |
|---|---|---|
| Visitor input → simulated accounts | Credential retention, role confusion, cross-session access | Use generated identities and simulation-only access. Discard passwords immediately. Validate inputs and CSRF tokens. Test allowed, denied, expired, rate-limited and cross-simulation requests. |
| HTTP forms and API → SQLite | Untrusted writes, concurrent edits, stale updates and unintended disclosure | Allow only defined fields and transitions. Use scoped, parameterised operations and atomic writes. Test concurrent updates, rollback, reset and isolation. |
| Recorder → offline tools | Secret leakage, incompatible records and incorrect totals | Keep the operator private key offline. Use a separate server signing key. Test synthetic records through verification and reporting, including restart and rotation. |
| Network → server and storage | Unbounded connections, slow clients, oversized input and disk growth | Enforce configurable limits, timeouts and retention. Exercise disconnects, overload, full storage and graceful shutdown. Report recording failures without plaintext request data. |
| PR branch → CI runner | Untrusted code, scanner downloads or credential disclosure | Use read-only jobs without persisted Git credentials. Verify binary checksums. Disable live credential checks and publishing. Use no deployment secrets. |
| Future adapter → upstream | Real data entering the simulation or disrupting other visitors | Use an isolated stub only. Keep integration disabled. Require independent review, rollback tests and a separate approval before any live use. |

Apply the input validation, least privilege, secret management and security
test controls in `~/.agents/warp-rules/SECURITY_BY_DEFAULT.md`. Real identity
providers, production data, external password resets, real session revocation
and changes to sibling projects are outside this plan.

### Delivery rules

The owner approved standalone implementation through independently reviewed PRs.
An independent model checks each unit before merge. Keep the approved plan in Git. Recheck these gates
against the implementation before each phase starts. Work in the order below.
The first five phases deliver the standalone simulator. The last two are
conditional and may remain on hold.

Each table row is one merge unit and one tracked step. Use one task branch
and one reviewed pull request per unit. Include its ID in both and add the
PR link to its row when opened. Start with a failing test for each changed
behaviour. Run `python3 -m unittest discover -s tests -v` and the checks in
the row. Keep configuration, Compose, `.env.example`, README, design notes
and API documentation aligned with each change. Require applicable CI,
security and review checks before merge. Mark a phase complete only after
all its units have merged and their acceptance criteria have been verified.

**Standalone delivery completed 2026-12-31 12:20 Australia/Sydney.** All five approved phases
merged through [PR #15](https://github.com/jwilliams99/loopwell/pull/15).
The roadmap remains open for its conditional template and edge decisions.
[PR #16](https://github.com/jwilliams99/loopwell/pull/16) records the
handover and confines benchmark subprocess arguments to fixed choices.

## Delivery phases

### Foundations

**Phase 1 · 🟢 Complete**

Correct the measured baseline before adding state. Preserve the existing
public paths, fast nginx-style 404s, range responses and loopback defaults.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| FND-1 | ✅ Complete · [PR #1](https://github.com/jwilliams99/loopwell/pull/1) | Exercise HTTP dispatch. Logout clears the session and redirects. GraphQL POST reaches its JSON response. API OPTIONS, PUT, DELETE and PATCH follow the documented method policy. | Send HTTP requests through the handler, check codes, headers, bodies and one sealed request event each. Repeat on a persistent connection. |
| FND-2 | ✅ Complete · [PR #2](https://github.com/jwilliams99/loopwell/pull/2) | Count body bytes written, one outcome per login attempt and one event per session expiry or limit. Distinguish new measurements from legacy totals. | Verify and summarise synthetic HEAD, 304, range, interrupted and full responses. HEAD on a 2 GiB file must report zero body bytes. One failed login must count once. |
| FND-CI | ✅ Complete · [PR #3](https://github.com/jwilliams99/loopwell/pull/3) | Add missing automated checks and report inherited findings. | Validate the workflow, run checks locally where available and inspect CI results. |
| FND-3 | ✅ Complete · [PR #4](https://github.com/jwilliams99/loopwell/pull/4) | Reconcile JSON and HTML delays with configuration. Implement documented idle expiry alongside the request cap. Preserve fast static and missing routes. | Use a controlled clock for expiry, renewal, request cap and delay tests. Measure first byte and completion separately on loopback. |
| FND-4 | ✅ Complete · [PR #5](https://github.com/jwilliams99/loopwell/pull/5) | Bound connections, request sizes, in-memory collections and disk use. Rotate sealed records with continuity and handle SIGTERM. Document limits and recovery. | Stress small configured limits. Check shutdown, restart, rotation, verification and container reachability using temporary state. |
| FND-5 | ✅ Complete · [PR #6](https://github.com/jwilliams99/loopwell/pull/6) | Check the advertised record formats against published test vectors and independent implementations. Document compatibility and support for existing records. | Test encryption, signatures and key encoding with disposable fixtures. Require independent review and a versioned migration decision for any incompatibility before relying on new records. |
| FND-6 | ✅ Complete · [PR #7](https://github.com/jwilliams99/loopwell/pull/7) | Capture the corrected v1 baseline before changing business behaviour. Define a finite control task, stop rules and server resource limits for the evaluation. | Record revision, seed or fixture, task, client version, resource limits, delays and stop rules. Repeat the same run and explain variation. |

### World

**Phase 2 · 🟢 Complete**

Start with a single Osprey organisation. No template framework in this phase.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| WRL-1 | ✅ Complete · [PR #8](https://github.com/jwilliams99/loopwell/pull/8) | Generate sites, departments, employees, roles, customers, orders, shipments, invoices and payments from stable IDs. Link jobs, incidents and history to those records. | Compare separate processes and restarts for the same seed. Change the seed and verify a distinct, internally consistent company. Check amounts, dates and references. |
| WRL-2 | ✅ Complete · [PR #9](https://github.com/jwilliams99/loopwell/pull/9) | Connect HTML, API lists and details, audit views, docs and backup manifests to the model. Keep the existing streamed archive format and range reads. | Crawl a bounded fixture. Resolve every referenced ID and compare shared fields. Check directory counts with a non-default world size and compare range bytes with the full small archive. |

### Accounts

**Phase 3 · 🟢 Complete**

Keep account persistence separate from authentication secrets. Use a
simulation-specific identifier independent of the visitor's IP.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| ACC-1 | ✅ Complete · [PR #10](https://github.com/jwilliams99/loopwell/pull/10) | Add a standard-library SQLite migration runner and scoped storage for fictional accounts. Track schema, generator version and seed identity. Refuse incompatible state without overwriting it. | Run ordered migrations on empty and populated databases in CI. Test repeat bootstrap, rollback, restart and isolation of two simulations with the same seed. |
| ACC-2 | ✅ Complete · [PR #11](https://github.com/jwilliams99/loopwell/pull/11) | Provision fictional identities on demand. Bind each session to one account and role. Make dashboards, API access and simulated resets use the same permissions. Keep reset actions local. | Test repeat login, logout, expiry, role denial, CSRF, rate limits and shared-IP isolation. Verify password and token sentinels are absent from persistent data and decrypted test records. |

### Interactions

**Phase 4 · 🟢 Complete**

Apply only approved, structured changes. Give each lifecycle one explicit
state and one transition function. Reject invalid or stale events without
partially applying them. Keep storage, time and telemetry outside the pure
transition logic.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| INT-1 | ✅ Complete · [PR #12](https://github.com/jwilliams99/loopwell/pull/12) | Save permitted profile preferences and shipment changes with one fictional audit entry per committed action. Reflect changes in related order views. | Test every state and event pair, stale writes, rollback, simultaneous edits and the dispatcher and auditor example above. |
| INT-2 | ✅ Complete · [PR #13](https://github.com/jwilliams99/loopwell/pull/13) | Make job status, exports and archive manifests describe a specific world revision. Preserve old snapshots. Reset one simulation without touching any other state or sealed records. | Compare HTML, JSON and exports before and after changes, restart and reset. Verify range consistency, snapshot isolation and telemetry continuity. |

### Evaluation

**Phase 5 · 🟢 Complete**

Use two comparisons. Compare Osprey with the corrected v1 tarpit from
FND-6 to measure the overall change from v1. For the 10× target, compare
it with a separate, finite test application that offers the same starting
task without tarpit behaviour. Keep both comparisons isolated and report
them separately. A measured shortfall is a valid benchmark result.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| EVAL-1 | ✅ Complete · [PR #14](https://github.com/jwilliams99/loopwell/pull/14) | Add repeatable scenarios and offline per-session timelines. Report duration, gaps, distinct paths, observed transitions, requests, bytes, login churn, consistency failures and server costs. | Reconcile harness counts with sealed records. Include concurrent sessions, normal browsing, shared-IP visitors and interrupted runs. Use synthetic data. |
| EVAL-2 | ✅ Complete · [PR #15](https://github.com/jwilliams99/loopwell/pull/15) | Publish matched results and limitations. Report median elapsed-time and request ratios separately, variability, stop reasons, CPU, peak memory, bandwidth and storage. | Hold task, client, budgets and environment constant. Separate capped runs from completed ones. Report unavailable denominators explicitly. Record a proceed, revise or stop decision against the roadmap target and resource limits. |

**Evaluation decision.** [Matched runs](../evaluation/results.md) measured
2.80× elapsed time and 1.00× requests against the current finite control.
All measured resource budgets passed. Revise the evaluation before
expansion. No autonomous performance conclusion follows from a fixed task.

### Standalone follow-up

The owner approved proceeding on 31 December 2026. Keep repository settings
unchanged. Continue independent model reviews and verify each PR before merge.
Reuse the pinned container scan and the loopback benchmark. Never connect
the synthetic client to a supplied URL. Compare like-for-like coverage,
keep existing state recoverable and use only throwaway data for testing.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| OPS-1 | ✅ Complete · [PR #17](https://github.com/jwilliams99/loopwell/pull/17) | Reduce the container package footprint and runtime privileges. Preserve the existing state and key boundary. | Compare high and critical findings. Test a fresh volume, restart, SQLite, sealed records and refusal to write outside state. |
| EVAL-3 | ✅ Complete · [PR #18](https://github.com/jwilliams99/loopwell/pull/18) | Let a local synthetic visitor choose when it has enough information to answer a business question. | Match controls and budgets, verify the answer, record decisions, reject foreign links and stop safely on caps or missing evidence. |
| EVAL-4 | ✅ Complete · [PR #19](https://github.com/jwilliams99/loopwell/pull/19) | Repeat both controls, publish measurements and decide whether expansion is warranted. | Check medians, resource costs, stop reasons and consistency against raw observations. |

The [directory results](../evaluation/directory.md) show 1.25× median
requests for both policies and 2.54× and 1.95× elapsed time for search
and paging respectively. All 36 trials met their cost limits. Keep
further templates and the optional edge study on hold.

[PR #20](https://github.com/jwilliams99/loopwell/pull/20) records the
standalone follow-up handover (VERIFY-1). Review identified a shared
login window between in-process tests. Isolate the tests, check each
adjacent pair uses the same employee and verify both failure cases.
Measurements already ran in separate processes with fresh state.

### Voluntary exploration

**Phase 5 follow-up · 🟢 Complete** · Approved by jwilliams99 on
31 December 2026. Reuse the loopback visitor, generated consignments,
sealed instrumentation and cost limits. A synthetic dispatcher collects
one settled staged consignment per destination. Clients may stop when
new destinations become scarce. Neither visitor can modify a shipment
or follow arbitrary URLs. No access to external sites or real accounts.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| EVAL-5 | ✅ Complete · [PR #21](https://github.com/jwilliams99/loopwell/pull/21) | Compare a compact manifest with the same records on linked pages, with and without delays. Stop on evidence, diminishing returns, exhaustion or a safety limit. | Independently verify choices, linked IDs, amounts and stop reasons. Reject foreign or missing links, loops and inconsistent evidence. Reconcile sealed requests. |
| EVAL-6 | ✅ Complete · [PR #22](https://github.com/jwilliams99/loopwell/pull/22) | Run matched trials and publish the evidence, costs, limits and decision. | Rotate fixture order. Separate voluntary stops from caps. Recompute ratios, matches and resource use from raw observations. |

The [dispatch results](../evaluation/dispatch.md) cover 54 trials across
three worlds. The longer review exceeded 10× elapsed time but reached
7.80× requests. With delays disabled, the same linked pages required the
same number of requests. Retain the benchmark and hold expansion.

[PR #23](https://github.com/jwilliams99/loopwell/pull/23) records the
handover. Both evaluation units merged with independent reviews and
all hosted jobs passing. The 10× goal remains open. This evidence
covers synthetic business tasks only.

### Independent visitor pilot

**Phase 5 pilot · 🟢 Complete** · Approved by jwilliams99 on
31 December 2026. Reuse the temporary loopback fixtures, compact manifest,
HTML reader, signed event reconciliation and cost thresholds. Use fresh
AI contexts with the same business prompt and no fixture labels. Keep
each case independent. Document possible inference from presentation.
Retain only synthetic observations, never prompts containing private data,
credentials or reasoning. No outside targets or changes to the service.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| EVAL-7 | ✅ Complete · [PR #24](https://github.com/jwilliams99/loopwell/pull/24) | Offer a read-only visitor a choice of visible dispatch links and when to submit a shortlist. | Reject unknown links and guessed evidence. Exercise caps, deadlines, wrong answers and both fixtures. Fix the prompt, pairing and measurements before collection. |
| EVAL-8 | ✅ Complete · [PR #25](https://github.com/jwilliams99/loopwell/pull/25) | Run independent visits on three unseen queues. Publish observations, limitations and the decision. | Check matched answer quality, timings, request paths and resource costs. Account for every stop. Verify results against the generated world and distinguish interaction time from HTTP time. |

The [independent pilot](../evaluation/visitor.md) measured 1.72× elapsed
time and 6.80× requests at the median. All six submissions passed the
evidence checks. Two pairs covered different numbers of destinations.
The joint target remains unmet. Retain the hold on expansion.

[PR #26](https://github.com/jwilliams99/loopwell/pull/26) records the
pilot handover. Both units merged after independent review and hosted
checks. Any new evaluation should use fresh queues and explicitly
control for the number of destinations verified.

### Templates

**Phase 6 · 🔵 Not Started**

These unstarted units are candidates for v0.3 and v0.4 after v0.1 and
v0.2 are complete. Revisit their scope when planning those milestones.
Keep consistency and isolation checks. Continue measuring slowdown
independently of the release decision. No second application is selected.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| TPL-1 | ⏸️ On Hold | Extract common generation, accounts, persistence and reporting. Keep logistics rules in Osprey. | Re-run Osprey fixtures, workflow and benchmark checks before and after extraction. |
| TPL-2 | ⏸️ On Hold | Add one independently configurable application with its own business records, forms, routes, API and documents. | Run shared contract tests on both templates. Check for crossed branding, records, sessions and configuration. |

### Edge

**Phase 7 · 🔵 Not Started**

Optional feasibility study only. Require a separate decision to start after
the standalone simulator has been evaluated and independently reviewed.

| Unit | Status | Scope and acceptance criteria | Required validation |
|---|---|---|---|
| EDGE-1 | ⏸️ On Hold | Evaluate session-scoped detection in observation mode with a simulated upstream. Record proposed decisions and false positives. Leave all real sessions untouched. | Replay ordinary, mixed and shared-IP traffic. Report sample size, false positives, missed detections and time to decision. Require zero false lockouts in the ordinary replay and demonstrate safe disablement before considering a separate integration proposal. |

## Deviations

2026-12-31 · Codex · Follow-up under jwilliams99’s approval. The fixed
profile path cannot measure a request-count change. Add a bounded decision
task and report it separately. Review the image findings before considering
distribution. No expansion of the simulated network boundary.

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
