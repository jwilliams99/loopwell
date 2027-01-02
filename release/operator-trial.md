# First-time operator trial

Use this worksheet in a later, private session. No human runs have been
recorded. The [automated rehearsal](operator-results.md) is a separate
baseline. Keep completed sheets outside Git.

## Facilitator preparation

Recruit three people who have never set up Loopwell. Use one new isolated
environment per person. Explain the timing and anonymous notes, ask for
consent and allow anyone to stop. Record no names, screenshots, terminal
output, recordings, keys, passwords or codes. Turn off sync and screen
sharing. Give the operator privacy for every credential step.

Before each run, follow [offline installation](operator.md#verify-and-install-offline)
through extraction and dependency installation only. Supply the same
reviewed revision, two separate unprivileged accounts, empty private
locations, read-only applications, free loopback ports and a way to pass
only public settings, the public key and read-only counters between accounts.
Supply a fresh RSA-4096 public key and an independently obtained SHA-256
fingerprint. Keep its private key offline with the verifier.

Provide a fresh browser profile capable of trusting just the verified local
leaf, a synchronised authenticator supporting SHA-256, six digits and
30 seconds, and private offline storage for recovery codes. Check capability
without installing trust or pairing a factor. Keep all installation,
trust, account and service setup steps below inside the timer. Record
preparation time separately.

## Operator task

Starting with the supplied software and public key, use the
[installation steps](operator.md#verify-and-install-offline) to bring up
your own local console and show one recorded request. Work at your normal
pace. Ask for help or stop whenever you need to.

1. Launch the [settings preview](../README.md#preview-local-settings),
   compare the fingerprint, then apply. Set up the separate runtime
   directories and the [counter feed](../README.md#optional-local-activity-counters).
2. [Initialise management](../docs/management.md#first-run), verify the TLS
   fingerprint in the trusted terminal and establish trust only in your
   dedicated profile. Start the local API and open its exact HTTPS address.
3. Issue the [setup code](../docs/management.md#operator-access) in a
   private terminal. Enrol the administrator with a new test password
   and your authenticator. Save all eight recovery codes privately
   offline. Confirm the ports in Settings.
4. Start the simulator. Send one GET to its loopback `/health` endpoint.
   Open **Overview** and say when you see healthy recording, a fresh
   update and one request. The first report may already show it.

Stop on a fingerprint mismatch, a certificate warning, an unexpected
network address, shared private storage or possible secret exposure.
Never bypass verification or use real credentials.

## Timing and evidence

Start the stopwatch at launch of the first setup preview. Keep it running
through reading, retries, help and refresh delays. Record cumulative
seconds at each milestone. Stop at the first correct Overview report
or when the participant stops. Five minutes is a target, never a cut-off.
Record assistance by step and any failure without sensitive details.

After timing, sign out and stop both services. In private, use the
[offline verification procedure](../README.md#tooling) with the trusted
server public key. Require zero failures, an intact chain and the single
`/health` request in the verified summary.
Counters alone cannot prove that a sealed record exists. Mark the run
incomplete if verification fails. Retire the trial factor, recovery
material, profile trust and disposable environment using the agreed
local disposal procedure. Never change a live installation.

## Blank results sheet

Record the reviewed revision, OS, browser and authenticator versions,
trust method and preparation time for each run. Use anonymous run numbers.

| Cumulative seconds or observation | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Preparation minutes (outside timer) | | | |
| Settings applied | | | |
| Browser trust verified | | | |
| MFA confirmed and codes saved | | | |
| Health response received | | | |
| First visible request or stop time | | | |
| Healthy, fresh and one request | | | |
| Offline verification passed | | | |
| Assistance, retries or stop reason | | | |
| Cleanup confirmed | | | |

Report every attempt. With three completed, verified first-time runs,
sort the three visible-request times and report the middle value against
the target of **300 seconds or less**. Disclose any assistance alongside
the result. If a run is incomplete, report the gap and leave the target
unverified. Keep repeat runs and automated timings separate.
