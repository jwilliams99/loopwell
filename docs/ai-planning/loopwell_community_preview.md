Created: 2026-12-31 14:10 Australia/Sydney\
Completed: Not completed\
Approved by: jwilliams99 (implementation through independently reviewed PRs)\
Approved date: 2026-12-31 14:32 Australia/Sydney\
Mirrors: None

# Loopwell v0.1 — standalone community preview

**Outcome.** A homelab or small-business operator can verify, install,
upgrade and recover Osprey on an isolated host. Keep the existing Python
CLI and Compose workflow. The [roadmap](../PLAN.md) reserves the wizard,
management API, additional applications and AI generation for later releases.

**All ten local units have merged. Distribution is blocked.**
The [replacement rehearsal](../../release/sqlite-results.md) verified
both Linux images without FTS5. Recheck the vendor advisories and
[component gaps](../image-components.md) before any distribution.
jwilliams99 owns the follow-up by **14 January 2027**.

The owner approved implementation through independently reviewed PRs.
Each unit follows the previous unit’s merge and verification.
The owner approved Apache 2.0 for Loopwell-owned material after provenance
checks on 31 December 2026. Distribution needs a separate decision.

## Pre-implementation gates

### Prior-art and reuse check

Checked the HTTP, HTML, API, export, persistence, telemetry, CLI, packaging,
CI and test surfaces. There is no separate frontend, worker or management
service to migrate. Recheck these findings against the tip of main before
starting each phase.

| Existing boundary | Reuse and constraints |
|---|---|
| [Server](../../artexpit/server.py), [world](../../artexpit/world.py), [storage](../../artexpit/storage.py) | Preserve Python 3.12+, `artexpit`, existing environment names, routes, permissions, seeded data, simulation IDs and SQLite state. Keep business rules shared between HTML, APIs and exports. |
| [Recorder](../../artexpit/stats.py), [crypto](../../artexpit/crypto.py), [offline reader](../../tools/verify.py) | Keep the existing record and key interfaces. Test the transition to a maintained library behind that boundary. Preserve v1 and v2 reading, v2 writing, sequence continuity and signing identity. |
| [Makefile](../../Makefile), [checks](../../.github/workflows/checks.yml), [quality jobs](../../.github/workflows/quality.yml) | Extend current checks. At the planning baseline, Python checks, coverage comparison and the static scan were advisory. REL-4 makes each blocking. The image finding gate already blocks. |
| [Dockerfile](../../Dockerfile), [Compose](../../docker-compose.yml), [restart test](../../.github/container_check.py) | Reuse the pinned runtime, unprivileged UID 65532, read-only root and dedicated volume. Add a release workflow because CI currently discards the image and only prints its inventory. |

### Threat model

[REL-1 image evidence](../image-review.md) identifies two unresolved
SQLite advisories. The owner approved local testing only. Verify the affected feature and upstream fixes before
distribution. Retain the non-root restart and scan checks below.

The new exposures are dependency downloads and release signing. Apply
the input validation, least privilege, secrets management, security test
and supply-chain controls in `~/.agents/warp-rules/SECURITY_BY_DEFAULT.md`.

| Asset and boundary | Required control and evidence |
|---|---|
| Untrusted input → simulator and SQLite | Keep loopback binding, request limits and simulated permissions. Exercise invalid input, cross-account denial, overload and shutdown with synthetic data. |
| Visitor metadata → recorder → offline operator | Discard submitted passwords. Keep request data sealed and the operator private key offline. Verify failure handling, rotation and recovery without logging plaintext. Do not delete existing segments automatically. |
| Existing state → upgraded container | Back up first. Rehearse on a copy, preserve key permissions and identity, and recover the original state before switching traffic. |
| Dependencies and source → CI → operator | Pin and audit dependencies, verify downloads, keep PR jobs read-only and isolate signing from untrusted builds. Verify the exact artefact and retained software bill of materials (SBOM) before distribution. |

Use disposable keys, temporary state and scratch loopback ports. No live
upstream, real identities, external telemetry or changes to repository
settings. A schema or record-format change would require a revised plan.

## Phase 1 — resolve release blockers

**🟢 Complete** · 2026-12-31 15:08 Australia/Sydney. All four PRs merged
after independent review and ten successful hosted jobs on each final
revision. The local-only image decision satisfies the review requirement.
Distribution still requires verified fixes and release approval.

The Python 3.12 baseline before REL-2 was 12 Ruff findings, 13 files
requiring Black, nine requiring isort, 24 type errors and two unused
test fixture arguments. REL-3 covers complexity and file length,
including the effect of applying the agreed formatter. The REL-2 rerun
passed lint, formatting, imports, typing and unused-code checks across
36 Python files.

REL-3 splits public routing, response construction, console pages and
assets out of the large modules. The [request flow](../design.md#request-handling)
keeps authentication, authorisation and recording in the server. Compare
both Ruff and Radon against the complexity limit of ten.

REL-4 makes the remaining workflow checks blocking. The [developer checks](../../README.md#developer-checks)
describe how to repeat the coverage comparison. A controlled failure
exercise checked that a genuine loss fails even after both suites repeat.
The final local run passed all 127 tests. Hosted PR coverage rose from
2,694 to 2,698 covered statements out of 3,042. Repository settings
remain unchanged.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [REL-1](https://github.com/jwilliams99/loopwell/pull/28) | ✅ Complete | Review the base image and refresh its digest. Account for the 17 earlier Debian advisories, including unresolved items and coverage gaps. Record jwilliams99’s decision on the candidate. | Compare component inventories and upstream advisories. Run the high and critical image gate and the non-root restart test. A clean Wolfi scan alone is insufficient. |
| [REL-2](https://github.com/jwilliams99/loopwell/pull/29) | ✅ Complete | Resolve formatting, import, lint, type and unused-code findings without changing public behaviour. | Run `make lint format types hygiene` and the complete test suite. Compare results with the initial CI report. |
| [REL-3](https://github.com/jwilliams99/loopwell/pull/30) | ✅ Complete | Reduce oversized and complex functions, starting with the 1,092-line server at the planning baseline. Preserve routing and recording semantics. | Meet [documented budgets](../../README.md#developer-checks). Verify HTTP, permissions, exports, storage and telemetry regressions with no coverage loss. |
| [REL-4](https://github.com/jwilliams99/loopwell/pull/31) | ✅ Complete | Enforce the remaining Python quality, dependency audit, coverage and Semgrep checks in the workflows. Resolve coverage variability and retain the existing duplication, secrets, migration and image gates. | Show that controlled failures fail CI and a clean run passes on both Python versions. Flag skips and confirm a non-negative coverage change. |

## Phase 2 — protect existing installations

**🟢 Complete** · 2026-12-31 17:04 Australia/Sydney. All three units merged
after independent reviews and ten successful hosted jobs per final revision.
The owner approved the [dependency rule](../../AGENTS.md#conventions-keep-these)
and PyCA cryptography. Rechecked the existing Makefile, Python jobs,
image and restart check against `ecb6340`. Keep the application and
offline reader on the same runtime lock.

REL-5 merged after two independent reviews and ten successful jobs.
The 47 pinned packages passed the audit. Clean offline installation and
both local image restarts passed on ARM64 and emulated AMD64. The
[install instructions](../../README.md#python-dependencies) cover both locks.

REL-6 used disposable keys and the original modules from `965b1ef` (v1)
and `785e52a` (v2). The new reader opened both versions, resumed a mixed
chain across a closed segment and preserved the signing key. The prior
v2 reader opened the new entry. The v1-only reader rejected it.
Changing the ciphertext caused verification to fail in each case.
Both local images passed offline key creation, recording and restart.
The [v1 scanner review](../design.md#record-compatibility) expires on
31 March 2027. CI checks the expiry. Both independent reviewers approved
the final change and all ten hosted jobs passed.

REL-7 adds a [recovery checklist](../recovery.md). On 31 December 2026
the ARM64 rehearsal verified fresh install and restart. A separate
root-owned REL-5 fixture held two accounts, one export and a v2 record.
Two copies restored from the read-only original matched file for file.
The candidate and the prior image each continued the chain independently
under UID 65532. Both preserved export ownership. Filling a disposable
2 MiB filesystem stopped recording. HTTP tests covered suspension,
acknowledgement, restart, signing key mismatch and login privacy.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [REL-5](https://github.com/jwilliams99/loopwell/pull/33) | ✅ Complete | Establish reviewed, pinned runtime and developer dependencies, reproducible installs, audit and update checks. Document the maintained cryptography library choice and align contributor guidance. | Rebuild from locked inputs on both architectures. Reject unpinned changes and verify offline operation after installation. |
| [REL-6](https://github.com/jwilliams99/loopwell/pull/35) | ✅ Complete | Move sealing and verification to the reviewed library behind the existing interface. Keep existing keys and historical records usable. | Extend [interoperability](../../tests/test_interop.py) and [telemetry](../../tests/test_telemetry.py) tests. Confirm existing v2 readers can read new records and the new reader can read v1 and v2. Check v1-only readers reject v2. Reject corrupt fixtures and resume a rotated chain after restart. |
| [REL-7](https://github.com/jwilliams99/loopwell/pull/36) | ✅ Complete | Rehearse fresh install, upgrade, recording failure and rollback. Publish a recovery checklist covering manual archival, storage limits and older root-owned volumes. | Test empty and populated SQLite state, role isolation, retained exports, signing identity, disk exhaustion and restored record continuity. Check that synthetic login secrets are absent from decrypted telemetry, SQLite, logs and exports. |

## Phase 3 — prepare a verifiable release

**🟢 Complete** · 2026-12-31 17:30 Australia/Sydney. Both PRs merged after
independent review and ten successful checks on each final revision.
The local suite passed all 145 tests. Rechecked the locked installs, CI workflows, image and
recovery procedure at `0fa6cd1`. Keep candidates private to the
build and review process until the release decision.

The owner approved Apache 2.0 for original Loopwell material on 31 December
2026. The [source and component review](../provenance.md) identifies
separately licensed dependencies and work before distribution. See the
[preview notes](../v0.1.md) for installation and limits. REL-8 merged after two independent reviews and ten successful checks.
The [private candidate workflow](../../release/README.md) uses a reviewed
source commit, dedicated test key and two local archives. Keep the image
local pending the complete base and native component notices, corresponding
source review, SQLite fixes and release approval.

The [local rehearsal](../../release/results.md) records the two image
digests, retained inventories, disposable signature, rejected modification,
restart, memory observations and rollback. The verified images use
`074662a`. No runtime files changed in the workflow PR. The rehearsal
does not approve a release.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [REL-8](https://github.com/jwilliams99/loopwell/pull/37) | ✅ Complete | Review code and asset provenance, licence compatibility and notices. Adopt Apache 2.0 only after owner confirmation. Prepare versioned install notes and known limitations. | Check all distributed files and dependencies against the inventory. Record the licence decision and exclude secrets, local state and test keys. |
| [REL-9](https://github.com/jwilliams99/loopwell/pull/38) | ✅ Complete | Produce signed AMD64 and ARM64 candidates with retained per-build SBOMs, digests and verification instructions. Document support limits. | Rebuild and compare outputs. Rescan each final image and review its SBOM before signing. Verify signatures before use and reject a changed artefact. Smoke-test both platforms offline, measure idle and normal memory on two cores and 2 GB RAM, and rehearse rollback. |

## Phase 4 — verify a local replacement image

**🟢 Complete** · 2027-01-02 14:46 Australia/Sydney. Two independent
reviews and ten hosted checks passed for the merged revision. See the
[local test results](../../release/sqlite-results.md). Rechecked the
[build](../../Dockerfile), [volume test](../../.github/container_check.py),
[release workflow](../../release/README.md) and threat model against
`f829e74`. Keep the pinned Python base and existing scanner gates.
The simulator includes the newer optional counters. The management
application, console, signing keys and compiler stay out of the image.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [REL-10](https://github.com/jwilliams99/loopwell/pull/52) | ✅ Complete | Pin the build-only compiler and verified SQLite source. Remove FTS5 from the simulator image without changing stored data, the host or release permissions. | First reject the old image. Check the active library, unavailable FTS5 and absent compiler. Build and scan both Linux architectures. Repeat the unprivileged offline volume and restart checks. Record the replacement provenance and remaining distribution blockers. |

## Release decision and rollback

**⏸️ On Hold** · Keep the plan open. No tag, release signing or image
distribution has been authorised. Complete the [notice and source review](../provenance.md),
refresh the scanner database, rebuild twice and recheck the exact
candidate including the active SQLite library. Then obtain the owner's
release decision. Revisit the v1 scanner exception by 31 March 2027.

- Require all implementation PRs merged with independent reviews and passing checks on
  their final revisions. Use a branch from current main per unit, include the
  unit ID in its branch and PR, then link the PR in its row. Add failing
  tests before behaviour changes. Run `python3 -B -m unittest discover -s tests -v`,
  `make -k check` and each row's checks. Keep documentation, examples and CI aligned.
- Attach the licence and image decisions, verification evidence, resource
  measurements and recovery results to the candidate. Document any miss
  against the [hardware targets](../PLAN.md#how-we-judge-progress). Withhold
  unsupported claims. The 10× research target does not gate this preview.
- If verification or recovery fails, stop distribution. Stop writes,
  preserve the entire failed state, and restore the prior image and its
  matching backup. Reconcile any later records offline before resuming.
  Never overwrite the only copy or resume a v2 chain with a v1 writer.
- Publish only after the owner accepts the candidate. Record the release
  reference and completion time, then archive this plan. Local v0.2 work
  may start earlier under the approved sequence below.

## Deviations

### 2026-12-31 14:37 Australia/Sydney · REL-1

- Recorded by Codex. The image review found two unresolved SQLite FTS5
  advisories despite a passing scan. Add explicit verification of fixes
  before distribution. The affected dependency is present on both platforms.
- Impact and remedy. Local testing only. Recheck by 14 January 2027 and
  verify fixes before release. No change to application contracts or
  other repositories.
- Requires re-approval. Yes. Re-approved for local testing only by
  jwilliams99 on 2026-12-31 14:37 Australia/Sydney.

### 2026-12-31 16:32 Australia/Sydney · REL-5

- Recorded by Codex. The standard-library restriction prevented the
  planned move to a maintained library. The owner approved PyCA
  cryptography and a separate commit updating the repository rules.
- Impact and remedy. Review, pin and audit the complete Python dependency
  set. Require verified wheels and test offline. No record format change.
- Requires re-approval. Yes. Approved by jwilliams99 on 31 December 2026.

### 2026-12-31 17:42 Australia/Sydney · Proposed v0.2 sequence

- Recorded by Codex. The owner asked to proceed with the next milestone.
  The [operator console draft](complete/loopwell_operator_console.md) is available
  for discussion before v0.1 release and archival.
- Proposed deviation. Allow local v0.2 implementation after approval of
  the detailed units while v0.1 distribution is on hold.
- Reason. All nine preview units have merged. The remaining distribution
  checks can proceed independently of isolated console development.
- Impact. Loopwell milestone order only. Keep the v0.1 candidate separate
  from console work. Preserve every release gate and the 14 January review.
- Remedy. Keep the current sequence until the owner approves the change.
  Do not publish either image or start generation.
- Requires re-approval. Yes. Re-approved by and date pending.

### 2026-12-31 17:58 Australia/Sydney · Approved v0.2 sequence

- Recorded by Codex. Start local [v0.2 work](complete/loopwell_operator_console.md)
  before release and archival because the nine preview units have merged.
- Impact and remedy. Loopwell milestone order only. Keep the candidate
  separate and preserve the image review deadline, component checks and
  release decision. Neither distribution nor generation is authorised.
- Requires re-approval. Yes. Re-approved by jwilliams99 on
  2026-12-31 17:58 Australia/Sydney.

### 2027-01-02 14:29 Australia/Sydney · REL-10

- Recorded by Codex. The refreshed vendor image still enables FTS5.
  Add a pinned compiler stage and verified upstream SQLite source to
  remove the affected feature for local testing.
- Impact and remedy. Review and maintain the replacement separately from
  base package metadata. Compile offline after fetching pinned inputs.
  Recheck the existing threat model, scans and inventory on both platforms.
  Retain the original candidate separately for recovery.
- Requires re-approval. Yes. Approved by jwilliams99 for local build and
  testing only on 2 January 2027. No release or distribution approval.

### 2027-01-02 14:59 Australia/Sydney · Local business generation

- Recorded by Codex. Start local v0.3 after the v0.2 implementation
  while the v0.1 distribution review continues. The original sequence
  required the preview to ship first.
- Reason. Both implementations passed local verification. The outstanding
  source and release checks can proceed separately.
- Impact. Loopwell only. Permit offline generation, isolated simulator
  selection and an administrator preview. Preserve the default runtime,
  operator boundaries and the separate release decision.
- Remedy. Follow the [generation plan](complete/loopwell_business_generation.md), keep candidates private
  and repeat the release checks against any future candidate.
- Requires re-approval. Yes. Re-approved by jwilliams99 on
  2027-01-02 14:59 Australia/Sydney. Wizard brief confirmed on
  2027-01-02 15:00 Australia/Sydney.
