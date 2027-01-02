# Loopwell operator console

<!-- impeccable:product-schema 1 -->

## Platform

Web. A local Python API serves packaged React and TypeScript built with Vite.

## Users

Homelab and small-business operators run one fictional organisation.
Administrators set up the installation and control access. Analysts compare
recent activity. Read-only users check the current totals and health.

## Product purpose

Help an operator establish a working local installation, notice activity
and recognise a recording failure. Aim for five minutes from launch to a
visible recorded request, including trust and MFA setup. Verify this
separately from dependency preparation.

## Operating context

An operator uses an isolated computer, an offline operator key pair and
an authenticator. Keep browser traffic on the local HTTPS origin. Offer
keyboard operation and a compact phone layout. Keep CLI and Compose paths.

## Capabilities and constraints

Start with account setup, authenticator enrolment and offline recovery.
After authentication prioritise recording health, freshness and request
counts. Keep access and audit history separate. Show only aggregates.
A missing or stale feed must be distinguishable from a quiet simulation.
Separate real operator access from fictional Osprey sessions.

## Evidence

The [delivery plan](docs/ai-planning/complete/loopwell_operator_console.md) records
the accepted work. [API contracts](docs/management.md) define the data
and role boundaries. Timing and browser support need rehearsal evidence.

## Generated simulator applications

Fictional staff use one local session to follow an order through
Operations, Dispatch and Billing. Dispatchers manage shipment progress.
Other staff can check the same shipment. Billing lets staff reconcile
an invoice against the recorded payment without making a payment.
Use only generated business facts. Keep every route separate from
operator accounts and monitoring. Support keyboard and phone use.
Default Osprey retains its original workflow.
