# Loopwell

The Python package and configuration variables still use the original name, ArtexPit.

Loopwell is a standalone defensive tarpit. It serves a fictional Osprey
Logistics console with generated employees and orders. Two visitors can
sign in, see different permissions and follow a shipment across the web
console, API and export snapshots. The application uses Python 3.12+
with [locked dependencies](#python-dependencies).

Use synthetic credentials on a loopback or isolated test network.
[Run the service](#run), try the [dispatcher and auditor workflow](#first-workflow)
or read the [independent AI visitor pilot](docs/evaluation/visitor.md).
Six AI visitors completed a dispatch task in a read-only text interface.
At the median, the linked site took 1.72× as long and received 6.80× as
many requests as a compact manifest. The pilot did not test an autonomous
security agent. The [roadmap](docs/PLAN.md) prioritises realism and useful
defensive intelligence. The 10× slowdown remains a research target.

**v0.1 is ready for local testing only.** The [private rehearsal](release/results.md)
covered both Linux architectures. The [replacement images](release/sqlite-results.md)
passed without SQLite FTS5. [Component checks](docs/provenance.md),
a fresh candidate review and release approval still block distribution.
See the [preview notes](docs/v0.1.md), [design notes](docs/design.md) and
[contributor guidance](AGENTS.md).

## Design

- **Osprey application** (`artexpit/`)
  - `world.py` generates linked company records from stable IDs.
  - `storage.py` applies ordered migrations and stores simulation changes.
  - `actions.py` defines permissions and shipment transitions.
  - `content.py` — procedural world: user directory (500 accounts, 50/page),
    profiles, activity logs, audit log, settings, docs, OpenAPI + paged API,
    JS bundle, real favicon, leaked `.env`, sparse multipart-style backup
    tar archives (2 GB declared, streamed slowly, O(log n) range seeks).
  - `server.py` — routing, session auth (`/login` works, sessions expire by
    TTL or request count → redirect back to login), hint-and-relocate
    comments/pages, slow drip (`DRIP_DELAY_MS`), nginx verisimilitude
    (error pages, autoindex, 301s, ETag/Range/304), 404s instant and boring.
  - `nginx.py` — verbatim nginx error pages and autoindex, mirroring ArtexPot.
  - `persona.py` — fictional org constants, all env-overridable.
  - `stats.py` + `crypto.py` — every request and auth event is a **sealed
    record**:
    - **Confidentiality**: AES-256-GCM per-record key wrapped with
      RSA-OAEP-SHA256 to the operator's RSA-4096 public key. The operator
      private key lives offline — the server cannot read its own records.
    - **Integrity/origin**: each envelope is signed with the server's own
      RSA-4096 key (RSASSA-PSS, SHA-256). Verify against a trusted copy of
      the server public key obtained independently of the log.
    - [Record handling](artexpit/crypto.py) uses PyCA cryptography. A
      [read-only adapter](artexpit/legacy.py) handles the original v1 format.

## Generate a fictional business

Administrators can choose **Businesses** in the console or use the
[offline generator](docs/business.md). Preview a fictional company and select
the reviewed JSON file at startup with `ARTEXPIT_BUSINESS`. Leave it
unset for the original Osprey installation. Use separate state and keys
for each installation. Generated businesses include [linked Operations,
Dispatch and Billing applications](docs/business.md#follow-an-order-across-applications)
in one simulator. The [distribution hold](docs/PLAN.md) still applies.

## Preview local settings

The v0.2 setup command prepares a new installation on a local POSIX host.
Follow [Run](#run) for the locked dependencies and offline key generation.
Copy only the public PEM to this host. From the checkout, preview settings
for a new directory outside the repository.

```sh
python3 -B -m management.setup --directory "$HOME/loopwell" \
  --public-key "$HOME/operator-pub.pem"
```

Compare the displayed SHA-256 fingerprint with one obtained independently
on the offline machine. For example, use
`openssl pkey -pubin -in operator-pub.pem -outform DER | openssl dgst -sha256`.
Repeat the preview command with `--apply` followed by the verified 64 hex
digits. Setup checks both ports again, writes the files and exits.
Port checks do not reserve sockets. Use the console address only for management HTTPS.

An optional `--config FILE` accepts a JSON object such as
`{"version":1,"simulator_port":18010,"console_port":18011}`. Only
`version` is required. Use distinct ports from 1024 to 65535. Both bind
addresses are fixed to loopback. Inputs must be regular files up to 16 KiB.
Use a new or empty private directory under a parent you own, without
symlinks, spaces or shell characters. Setup refuses existing installations.
After an interruption inspect any partial files and retry in a fresh directory.

- `loopwell.json` contains the selected settings. `operator-pub.pem` holds
  the validated RSA-4096 public key.
- `standalone.env` lists the four variables for the standalone command
  below. Set them in the process environment. Python does not load the
  file automatically.
- `compose.env` assigns a new project name so separate installations use
  different named volumes. Inspect `docker compose --env-file "$HOME/loopwell/compose.env" config`
  in a clean environment before use. Exported variables take precedence.
  Check the loopback binding, key mount and project name. Keep using the
  same project name on restart.

Choose one runtime. Keep the generated directory in place. Never execute
an environment file as shell code. Existing installations can continue
using the commands below.

## Local operator console

For an offline installation, follow the [private application workflow](release/operator.md).
The [rehearsal](release/operator-results.md) records platform and timing limits.

[Prepare the separate management runtime](docs/management.md) under its
own account. Its launch command checks the private SQLite store and local
TLS identity offline. The [operator access service](docs/management.md#operator-access)
supports MFA, recovery and roles through an opt-in [loopback HTTPS API](docs/management.md#management-api).

[Build the console](docs/management.md#browser-setup) before starting
the API. Use a dedicated browser profile with verified certificate trust.
The [overview and access controls](docs/management.md#monitoring-and-access)
show recording health, recent totals and role-specific tools.
Operator accounts are separate from the fictional Osprey login.

## Optional local activity counters

Live monitoring is off by default. To enable it, create a dedicated empty
directory outside the state and key directories. Use its absolute path
without symlinks. For Python set `ARTEXPIT_ACTIVITY_DIR` in the service
environment. For Compose set the same variable to the **host** directory
and include the overlay on each invocation.

```sh
docker compose -f docker-compose.yml -f docker-compose.activity.yml config
```

Keep key and state paths outside that directory, including on the host.
Do not mount the same storage through separate aliases.
Check that only the intended directory is mounted at `/activity` before
using `up`. The simulator must own and be able to write that directory
(UID 65532 for Compose). Restrict directory access to the writer and
a dedicated reader group. Use a setgid directory with mode 2750 on Linux
and make the group mount read-only for the reader. Snapshot files use
mode 0640. Never share simulator state, record volumes or keys with a
reader. Omit the overlay and unset the variable to disable publication.

Every five seconds the simulator replaces `activity.bin` with aggregate
counts from successfully sealed HTTP requests. It exposes no HTTP route
for counters. The [snapshot contract](docs/design.md#local-activity-snapshot)
describes freshness, restart gaps and failure handling. No dashboard is
required to run the simulator.

## Run

Use a fresh Python 3.12+ virtual environment. Install the same wheels on
the server and on the offline reader's host before isolating them.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
python3 tools/keygen.py --out-dir ~/keys/artexpit   # once, on your machine
cp .env.example .env                                 # edit OPERATOR_PUBKEY/STATE
OPERATOR_PUBKEY=~/keys/artexpit/operator-pub.pem \
  ARTEXPIT_STATE=./state python3 -m artexpit.server
```

Open [the local console](http://127.0.0.1:18010/) after the signing
key has been generated. The Python command reads the process environment.
Compose uses `.env` for interpolation. To run the container instead, set
`OPERATOR_PUBKEY` to the public key path in `.env` and run
`docker compose up --build`. Leave the loopback bind in place.

Compose runs as UID and GID 65532 with a read-only root filesystem. Docker
initialises a new named volume with writable ownership. The mounted operator
public key must be readable by that user. Keep the operator private key offline.

**Upgrading an existing volume**. Follow the [upgrade and recovery checklist](docs/recovery.md). Stop the old service and back up the entire
volume, including hidden files, SQLite sidecars, signing keys and records.
Test the upgrade on a copy. Give UID and GID 65532 ownership of the copied
volume root and its contents, keeping the private server key at mode 0600.
Check the original server public key fingerprint, record continuity and
saved data after restart before switching over. Never delete the original
volume to resolve a permissions error. To roll back before accepting new
traffic, restore the previous image with the untouched volume.

## Tooling

- `tools/keygen.py` — generate the operator keypair offline.
- `tools/verify.py` — verify server signatures and decrypt records with the
  operator private key.
- `tools/summary.py` — reports requests, response times, body bytes written,
  interrupted replies, login attempts and session endings for each peer.
  Older records show declared lengths and raw authentication event counts
  separately. See the [measurement definitions](docs/design.md#telemetry-event-catalogue).

```sh
python3 tools/verify.py state/records.jsonl \
  --server-pub state/server-pub.pem \
  --operator-key ~/keys/artexpit/operator.pem \
  | python3 tools/summary.py
```

## Checks

Run `python3 -B -m unittest discover -s tests -v`. The HTTP tests use local
socket pairs, scratch loopback ports, temporary directories and disposable keys. They exercise the
handler and verify the sealed records without starting a public listener.

CI also scans Git history with Gitleaks and checks Python duplication with
jscpd (50 tokens minimum, 5% maximum duplication). See the
[v0.1 plan](docs/ai-planning/loopwell_community_preview.md) for the release checks.

## Project information

### Background

The [Cantic post](https://www.reddit.com/r/CyberNews/comments/1yt9kwq/bye_artex_ai_attackers/)
and [related project](https://github.com/vzdr/cantic-maze) describe a
separate experiment. Loopwell's [measurements](docs/evaluation/README.md)
come from its own isolated fixtures.

### Licence

Loopwell's original work is available under the [Apache License 2.0](LICENSE).
See the [notice](NOTICE) and [component inventory](docs/provenance.md)
for third-party material. The [v0.1 preview notes](docs/v0.1.md) describe
the local installation and outstanding release checks. The
[local candidate workflow](release/README.md) builds and verifies
private test bundles. Keep signing keys outside this checkout.

### Python dependencies

[Runtime wheels](requirements.txt) include [PyCA cryptography](https://cryptography.io/en/latest/installation/)
for its RSA, AES-GCM and key serialisation support. The server and offline
reader use the same lock. Each image test generates a signing key, writes
a record and checks the chain after an offline restart.
For an air-gapped host, run `python -m pip download --require-hashes --only-binary=:all: -r requirements.txt -d wheels`
on a matching platform and Python version. Transfer the wheels and trusted
lock and add `--no-index --find-links=wheels` to the install command.

Use Python 3.12 in a fresh developer environment. Run the following from
the repository root.

```sh
python3 -B .github/gates.py locks
python -m pip install --require-hashes --only-binary=:all: -r requirements.txt -r .github/requirements.txt
python -m pip check
make audit
```

The two locks include transitive packages. The Docker builder verifies
the same pip wheel pinned in the [developer lock](.github/requirements.txt).
Only runtime packages enter the final image. Dependabot checks both
locks daily. Review version changes, new dependencies and SHA-256 hashes
against PyPI. For a pip change, also update the wheel URL and checksum in
the [Dockerfile](Dockerfile). Test clean installs, audit both locks and
repeat the offline restart on AMD64 and ARM64 before merging. Address
critical advisories within 72 hours and high advisories within seven days.

### Developer checks

With Gitleaks, npm, ShellCheck 0.11.0 and shfmt 3.12.0 available and
the [developer environment](#python-dependencies) active, run
`make -k check`. To opt into the local hook, run
`git config core.hooksPath .githooks`. Use disposable keys for all tests.

CI checks both supported endpoints of the Python test matrix, configuration,
90-day ticket references, secrets and duplication (50 tokens, 5% maximum).
TruffleHog runs without live verification. Build jobs use a disposable image
and emit a CycloneDX inventory to the job log. No image is published.
Signing and persistent SBOM storage are required before a release pipeline
can publish images. Repository settings remain unchanged by owner request.
Verify check results on the exact revision before merging each PR.

The management secrets backend is a private directory on encrypted local
storage. Follow the [permissions, backup and rotation guidance](docs/management.md#local-trust-and-secrets).

The Python checks now fail CI for formatting, import order, lint, types,
unused code, complexity or dependency audit findings. Semgrep errors block
the workflow. The limits are ten for cyclomatic complexity in both Radon
and Ruff, 50 statements, five parameters and 1,000 lines per Python file.
The optional local hook blocks on secrets, lint, format and types.
For the [operator console](docs/management.md#browser-setup), install the
locked Node dependencies first. ESLint enforces the same four budgets
for JavaScript and TypeScript. Both duplication scans use a 50-token
minimum and a 5% limit.

Run `make tests` to reject skipped tests and empty suites. CI checks
coverage of `artexpit`, `management`, `tools` and the release scripts on
Python 3.12 against the PR base or previous push. A new
branch uses its common ancestor with main. Coverage uses exact statement
counts. If the first comparison drops, CI repeats both suites once and
combines the paths exercised for each revision. Any remaining decrease
fails the job. Test failures and skips fail immediately. Run the same
comparison locally with `python3 -B .github/gates.py coverage BASE_DIRECTORY`
using a clean checkout of the base and the developer tools above.

CI fails on reported high or critical image findings. The
[31 December image review](docs/image-review.md) reconciled all 17
earlier Debian advisories. Two SQLite advisories still cover
the vendor build. The [local replacement](docs/image-review.md#local-replacement)
omits the affected feature on both architectures. Recheck the vendor
by 14 January 2027. Distribution remains blocked.

### Limits and recovery

Use the [recovery checklist](docs/recovery.md) before restoring or archiving any state.

Use a dedicated state directory per server. Defaults allow 32 concurrent
connections. Excess sockets close before HTTP dispatch. Inactive socket
reads and writes time out after 10 seconds. Bodies over 64 KiB receive
413 and the connection closes. Sessions, login counters and stored exports
each keep at most 1,024 entries. The oldest volatile entry leaves first. At the export limit, new jobs are refused. Issued
keys use a reserved format and need no retained list. SIGTERM interrupts
delays, closes active sockets and waits for workers to finish recording.
The socket timeout bounds inactivity, not the lifetime of an active stream.

The default log budget is eight 16 MiB segments, including the active
`records.jsonl`. Use at least two. Closed segments end in a 20-digit
sequence number. No records are automatically deleted. Copy closed
segments to protected offline storage regularly. Keep the active file
and server keys together. Check free space separately for keys, database
files and filesystem overhead.

1. Stop the service on a recording fault. Requests already in flight can
   finish without a record. Subsequent requests return 503. A write failure
   creates `records.stopped` when the filesystem allows it.
2. Preserve the original state. Verify a copy with all numbered segments
   and the active file in the same directory using the command above.
   A missing prefix gives a broken chain. Investigate any break before
   restarting. Restore damaged data from verified backups.
3. Move verified closed segments offline or raise the limits. Leave the
   latest intact record in place. After restoring space, move the fault
   marker out of the state directory to acknowledge the incident, then
   restart. The server verifies retained signatures and links at startup.

### Record upgrade

Upgrade the offline reader before the server. New servers write version 2
and read version 1 and 2. Keep the same keys and preserve old segments.
Earlier readers cannot verify new records. To roll back, stop ingestion,
archive the whole chain and retain a version 2 reader. Never resume a
version 2 chain using the earlier server. See the [format notes](docs/design.md#record-compatibility).
The interoperability tests also require the OpenSSL CLI.

Run `python3 -B tools/benchmark.py` to repeat the [finite profile comparison](docs/evaluation/README.md).
The harness uses scratch loopback ports and synthetic accounts.

### Company data

Set `WORLD_SEED` and `FAKE_USERS` (1–10,000) before starting a simulation.
Open `/admin/orders/` after signing in. Follow an order to its customer,
shipment and invoice, then open the matching record under `/api/v1/orders/`.
The API lists support `limit` (up to 100) and `cursor`. The last page has
a null `next_cursor`. The OpenAPI document lists the supported collections.
The tar manifest includes the world identity, counts and one sample shipment.

### Simulation storage

A server runs one simulation selected by `SIMULATION_ID` (1–48 lowercase
ASCII letters, digits, underscores or hyphens, beginning with a letter or
digit). It opens `world-<id>.sqlite3` under `ARTEXPIT_STATE`. Each database
has a page limit of `DATABASE_MAX_PAGES`, default 4,096. Reserve additional
space for the rollback journal. Keep the state directory private. Never
select a simulation from an HTTP parameter. Use separate state directories
for concurrently running server processes.

Startup applies ordered migrations and checks the generator version, seed,
company, internal domain and size. Use a new ID to change these settings.
The service refuses incompatible data. Back up the stopped simulation
before an upgrade. To roll back, stop the service and follow the
[matching state and image procedure](docs/recovery.md#roll-back). The migration runner also has explicit down steps
for test fixtures. These remove data belonging to the dropped tables.
Keys and sealed logs are independent of the simulation database.

### Simulated sign-in

Use only synthetic data. Visit `/login` and enter a fictional name and any
test password of eight or more characters. The first browser receives a
dispatcher account and the second an auditor when the directory has room.
A random HttpOnly browser cookie selects the same generated account on
later visits for up to 30 days. Keep this cookie private. Clearing it starts
a new account. Neither field on the form identifies a real person or grants
a role. The database stores a scoped digest of the random reference.
This simulator must never serve as authentication for a real application.

Sign out to end one session. **Reset my sessions** ends all sessions for
that fictional account. Restarting ends every active session. The server
limits login submissions per peer per minute with `LOGIN_LIMIT`. Clients
sharing an IP share that limit but receive distinct accounts. A full
directory refuses new accounts. Existing browsers can still return.

API calls use a live session cookie or the same session token as a bearer
credential. Cookie writes require the dashboard form token in the
`X-CSRF-Token` header. Only dispatchers can issue simulated keys or create
exports. The simulator never contacts an identity provider.

### First workflow

1. In a new simulation with at least two employees, sign in using two
   separate browser profiles. The first is the dispatcher.
2. Open `/admin/shipments/SHP-000001`. Select **Dispatch**. Check the
   linked order, the audit log and `/api/v1/shipments/SHP-000001`.
3. The auditor can read the new state. Only dispatchers can commit changes.
   Change the dashboard density in one profile. Sign out and return to
   check that the preference is private to that account.

POST form-encoded `event` and the object's current `revision` to
`/api/v1/shipments/{id}` or `/api/v1/preferences`. A staged shipment can
take `dispatch` or `cancel`. Only a shipment in transit can take `deliver`.
Density accepts `compact` and `comfortable`. A stale or redundant change
returns 409. A successful response returns the updated object `revision` for the next
edit and a separate `world_revision` for the audit trail. Recent permitted changes appear
under `/api/v1/history`.

### Snapshots and offline reset

Dispatchers can create exports at `/admin/exports` or POST to
`/api/v1/export`. The API returns 201. The form redirects to the export list. Keep the returned
status URL. The signed-in creator can reopen it after restart. The data
link pages through shipment rows for that revision. The archive link
streams a synthetic 2 GiB tar with a matching manifest. Request only
`Range: bytes=-5120` to read the manifest and end markers. The generated
SQL member is filler. Public nightly backups stay at the base revision.

Stop the server and back up its state first. To discard one simulation's
fictional accounts, preferences, changes, history and exports, use the
same exported environment as the server, for example
`SIMULATION_ID=training python3 tools/reset.py --confirm training`.
This command is destructive for that simulation. It preserves the generator
identity, other simulations, server keys and sealed telemetry. Restart the
service afterwards. There is no online simulation reset endpoint.

### Evaluation results

Each ratio compares medians for Osprey and that task's finite control.
The tasks have different questions, visitor rules and page layouts.
Use these figures to understand each task separately.

| Task | Elapsed time | Requests |
| --- | ---: | ---: |
| [Fixed profile](docs/evaluation/results.md) | 2.80× | 1.00× |
| [Directory search](docs/evaluation/directory.md) | 2.54× | 1.25× |
| [Directory paging](docs/evaluation/directory.md) | 1.95× | 1.25× |
| [Brief dispatch review](docs/evaluation/dispatch.md) | 8.19× | 4.25× |
| [Longer dispatch review](docs/evaluation/dispatch.md) | 18.34× | 7.80× |

The longer dispatch review used a median of 39 requests on linked
pages and five on the compact manifest. Turning the delays off still
required 39 requests. With delays enabled, the median elapsed time
was 2.19× that of the same pages without delays.

The table above covers scripted visitors. In the [AI pilot](docs/evaluation/visitor.md),
each visitor chose how many destinations to verify and when to submit.
The median rose from five requests to 34 and from 18.05 to 31.06 seconds.
Different choices and tool wait times affect wall time. HTTP time alone
rose from 248 to 1,804 ms.

To try the interactive interface, run
`python3 -B tools/benchmark.py --case A` in a terminal and follow the
[task instructions](docs/evaluation/visitor-protocol.md#task). This
command starts a local fixture and waits for your choices. It does
not call an AI service. The published visits used separate AI sessions.

### Session measurements

Pipe the verified, decrypted JSONL to `python3 -B tools/timeline.py` on
the offline operator machine. It reports request spans, counts, body
bytes, distinct paths, observed path transitions and gaps per session.
Keep this output private. Unassigned requests remain separate. Two
visitors sharing a network address are never grouped by IP here.

Run `python3 -B tools/benchmark.py --scenario shared` for paired browsers
or use `--scenario interrupt` for a client that stops after three requests.
The default scenario completes the ordinary profile task. The bounded
client can only reach its own temporary server.

The [directory comparison](docs/evaluation/directory.md) lets visitors
stop once they find the requested role. Run
`python3 -B tools/benchmark.py --scenario lookup --employee 115` to try
search, or choose `--scenario browse` to follow page links.

For the [dispatch comparison](docs/evaluation/README.md#dispatch-review-protocol),
run `python3 -B tools/benchmark.py --scenario dispatch --world harbour`.
This runs nine local trials. The visitor checks one payment per new
destination and stops after three consecutive staged shipments add no
new destination or the queue ends. Use `--scenario dispatch-brief` to
stop on the first repeat. Both policies use a 64-request safety limit.
The manifest, unpaced Osprey and paced Osprey each run first once.
