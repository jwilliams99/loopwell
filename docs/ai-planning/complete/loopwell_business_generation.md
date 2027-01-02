Created: 2027-01-02 15:01 Australia/Sydney\
Completed: 2027-01-02 15:54 Australia/Sydney\
Approved by: jwilliams99 (local generation, administrator wizard and independently reviewed PRs)\
Approved date: 2027-01-02 15:00 Australia/Sydney\
Mirrors: None

# Loopwell business generation

**Outcome.** An administrator can choose or randomise a fictional
business, preview consistent staff and commercial records, export a
versioned JSON definition and recreate the baseline offline. The
[roadmap](../../PLAN.md) permits this work while distribution remains on
hold. Keep one organisation per simulator process.

## Pre-implementation gates

### Prior-art and reuse check

Checked the API, console, worker threads, CLI, packaging and tests at
`db6a81d`. Recheck the relevant contracts at the start of each phase.

| Existing surface | Reuse and changes |
|---|---|
| [World](../../../artexpit/world.py), [persona](../../../artexpit/persona.py), [content](../../../artexpit/content.py) | Keep stable IDs, resource links, seeded records and templates. The existing seed cannot describe branding, sector or workload. Add one validated definition with a stable fingerprint and fixed catalogues. Use it for both preview and runtime. |
| [Server](../../../artexpit/server.py), [storage](../../../artexpit/storage.py), [actions](../../../artexpit/actions.py) | Preserve default Osprey output, simulated account allocation, role checks, session handling, mutable records, snapshots and sealed telemetry. A separate scope per definition uses the existing identity check. No migration. |
| [Setup](../../../management/setup.py), [API](../../../management/api.py), [policy](../../../management/policy.py) | Share bounded file and duplicate-key checks. Add administrator preview using the existing authenticated JSON interface. No new service, worker, package or network origin. |
| [Workspace](../../../console/src/workspace.tsx), [settings](../../../console/src/settings.tsx), [browser checks](../../../console/tests/browser.mjs) | Extend the current design and permission-based navigation. The console displays server-generated examples and downloads only the validated definition. Keep the five-minute setup separate. |
| [Container](../../../Dockerfile), [offline packaging](../../../release/console.sh) | Allow an optional read-only definition for the simulator. Include only required shared modules in the operator bundle. Test isolated operation on disposable state. |

### Threat model

Apply the validation, least privilege, secret handling and security
test controls in the owner's security rules. Protect operator credentials,
simulation state and recording keys. Treat files, browser input and
visitors as separate untrusted inputs.

- Validate a small closed JSON format before use. Limit sizes, reject
  unknown versions, duplicate keys and invalid choices. Use only curated
  labels and fictional internal domains. Never evaluate input as code,
  markup, SQL, environment assignments, paths or remote URLs.
- Keep simulation access fictional. Store no visitor passwords. Use the
  existing generated roles and account isolation. Preserve existing
  simulation-wide shipment changes. A definition contains no sessions,
  operator information, state, keys or captured traffic.
- Require administrator permission for wizard actions. Allow no browser
  changes to the running simulator, host files or trust settings. Keep
  application code local and previews bounded.
- Exclude real identities, upstream connections, arbitrary scripts,
  model calls, multi-application generation and distribution. Use only
  the existing operations application for freight, wholesale and
  manufacturing examples. Distinct applications remain v0.4 work.

## Phase 1 — offline business and simulator

**🟢 Complete** · Merged 2027-01-02 15:43 Australia/Sydney. Verified CLI, Compose and isolated HTTP restart, 220 Python tests, seven console tests, two reviews and all ten hosted checks.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [GEN-1](https://github.com/jwilliams99/loopwell/pull/55) | ✅ Complete | Define version 1, guided and random CLI generation, deterministic preview, export and startup. Vary company, application, navigation, sector-specific records, employee count and transaction volume. Use generated staff for simulated accounts. Preserve default Osprey and isolate generated state. | Reject malformed and unsafe files. Compare fresh processes, preview, pages, API, role checks, snapshots and restart. Exercise offline CLI, Compose configuration and existing regression gates. |

## Phase 2 — operator wizard

**🟢 Complete** · Merged 2027-01-02 15:54 Australia/Sydney. Rechecked the API, permission model, workspace, packaging and tests at `db78d34`.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [GEN-2](https://github.com/jwilliams99/loopwell/pull/56) | ✅ Complete | Add administrator-only Businesses navigation, guided choices and random generation, sample records, branding and versioned download. Explain separate local activation. Keep all generation logic in Python. | Test denial, validation, retries, keyboard and phone layouts, no stale download after edits and exported definition replay against the CLI. Rehearse the separate operator and simulator archives. |

## Local verification

Both implementation PRs passed two independent reviews and all ten
hosted checks before merge. The final local run passed 221 Python tests
and seven console tests. Python coverage rounded to 93%.

Chrome exercised the administrator wizard at 375 and 1280 pixels.
Checks covered role restrictions, Tab order, retry, clearing a previous
download, randomisation and replay. We verified the separate operator
and simulator archives built from `1e8161a` using a disposable signing
key. Each browser download reproduced its own preview, sample
employees and order in the separate simulator. The guided example used
wholesale, small and busy, with 12 employees and 72 orders.

These checks used synthetic records and temporary state. The wizard
does not apply files to a running process. See the [business guide](../../business.md)
for local use. The trial and release review remain open.

## Verification and rollback

Use a fresh branch per unit, failing tests first, local `make -k check`,
two independent reviews and all hosted checks on the final revision
before each merge. Retain the [preview hold](../loopwell_community_preview.md#release-decision-and-rollback)
and the [deferred human trial](../../../release/operator-trial.md).

Use fresh state for each installation. Reuse the same definition, state
and signing identity on restart. For rollback stop both processes, preserve
the generated installation separately and resume the original software,
settings and matching state. Never replace the only copy of a store.
Reverting the wizard requires no operator data changes.

## Deviations

None recorded
