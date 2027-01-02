Created: 2027-01-02 16:05 Australia/Sydney\
Completed: 2027-01-02 16:33 Australia/Sydney\
Approved by: jwilliams99 (local v0.4 scope, Dispatch and Billing brief, reviewed PRs)\
Approved date: 2027-01-02 16:04 Australia/Sydney\
Mirrors: None

# Loopwell linked applications

**Outcome.** A fictional employee can move between Operations, Dispatch
and Billing without signing in again. A shipment change is visible in all
three. A payment stays separate from the shipment lifecycle. Preserve the
[local release hold](../loopwell_community_preview.md#release-decision-and-rollback).

## Pre-implementation gates

### Prior-art and reuse check

Reviewed simulator routes, HTTP workers, API, operator service, UI,
packaging and tests at `ca4a558`. The earlier [template candidates](../stateful_osprey.md#templates)
are background. This unit uses one organisation and one process.

| Existing contract | Decision |
|---|---|
| [Generator](../../../artexpit/business.py), [World](../../../artexpit/world.py) and [content](../../../artexpit/content.py) | Keep all three industries, file version, IDs and deterministic references. Join bounded lists and details through the same current records as the API. No second store or version change. |
| [HTTP](../../../artexpit/server.py), [console](../../../artexpit/console.py), [actions](../../../artexpit/actions.py) and [store](../../../artexpit/storage.py) | Use the authenticated admin boundary, existing account, CSRF, revision checks, transaction and audit. Keep the existing API and recorder. Add focused server-rendered views because generic record tables lack workflow navigation and payment reconciliation. |
| [Product](../../../PRODUCT.md), [design](../../../DESIGN.md) and [tests](../../../tests/test_interactions.py) | Extend the signed-in simulator alone. Keep operator React, default Osprey, CLI, worker model, deployment and archive contracts intact. Use the existing browser fixtures and local synthetic data for verification. |

### Threat model

Protect fictional state integrity, real operator separation, session
tokens and recording keys. Browsers can submit arbitrary paths, query
values and forms. Apply the owner's security controls for validation,
least privilege, output encoding, logging and authorisation testing.

- Require a generated business and a current simulator session. Use
  canonical record IDs and bounded pagination. Escape displayed data.
- Dispatch may use only existing shipment transitions. Reject stale,
  unauthorised or malformed writes. Billing only reads simulated records.
- No new credentials, real payments, remote assets, external services,
  operator access, schema changes, packages or network listeners.
  Simulation-wide shipment changes remain shared as in v0.3. Visitor
  isolation changes and distribution are outside this unit.

## Phase 1 — linked workflows

**🟢 Complete** · Gates checked at `ca4a558`.

| Unit | Status | Scope and acceptance | Required validation |
|---|---|---|---|
| [APP-1](https://github.com/jwilliams99/loopwell/pull/58) | ✅ Complete | Link Operations orders, a teal shipment board and a paper-style invoice ledger for generated businesses. Show the same customer, order, goods, shipment state, invoice and settlement across authorised views. Support list navigation, details and dispatcher actions. Keep default Osprey unchanged. | Test all industries, permissions, CSRF, stale revisions, bad IDs, pagination, API agreement and restart. Inspect keyboard, phone and desktop workflows. Run local checks, two independent reviews and all hosted checks before merging. |

## Verification and rollback

See [local results](../../PLAN.md#local-v04-verification) for the tested revision and scope.

Use throwaway loopback state. Compare against the [generation contract](loopwell_business_generation.md).
Stop the simulator and return to the previous revision with the matching
definition and store. Changes already committed to shipments persist.
Keep the [first-time trial](../../../release/operator-trial.md) deferred.

## Deviations

None recorded
