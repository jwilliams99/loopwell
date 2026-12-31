# Loopwell

The Python package and configuration variables still use the original name, ArtexPit.

Loopwell is a standalone defensive tarpit. It serves a fictional Osprey
Logistics console with generated employees and orders. Two visitors can
sign in, see different permissions and follow a shipment across the web
console, API and export snapshots. The application uses Python 3.12+
and the standard library.

Use synthetic credentials on a loopback or isolated test network.
[Run the service](#run), try the [dispatcher and auditor workflow](#first-workflow)
or read the [independent AI visitor pilot](docs/evaluation/visitor.md).
Six AI visitors completed a dispatch task in a read-only text interface.
At the median, the linked site took 1.72× as long and received 6.80× as
many requests as a compact manifest. The pilot did not test an autonomous
security agent. The [roadmap](docs/PLAN.md) prioritises realism and useful
defensive intelligence. The 10× slowdown remains a research target.

**Next up** is the [v0.1 community preview](docs/ai-planning/loopwell_community_preview.md).
It covers security, technical debt and packaging. The image remains local
pending review. See the [design notes](docs/design.md) and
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
    - All crypto is hand-rolled stdlib-only (`artexpit/crypto.py`), mirroring
      ArtexPot's style.

## Run

```sh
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

**Upgrading an existing volume**. Stop the old service and back up the entire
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
[v0.1 plan](docs/ai-planning/loopwell_community_preview.md) for the proposed release checks.

## Background

The following [Cantic post](https://www.reddit.com/r/CyberNews/comments/1yt9kwq/bye_artex_ai_attackers/) describes a separate project. Its results apply to Cantic. See Loopwell’s [scripted profile measurements](docs/evaluation/README.md) for its own results.

> Disclosure: I'm a co-founder of Cantic, which built the open-source plugin below (Apache 2.0; the server-side maze generator is closed).
>
> Firewalls say no, so AI attack agents note the locked door and try the next one. Honeypots sit next to your site and hope to get touched.
>
> We tested a different model at the app edge: the moment a visitor starts scavenging (/.env, backups, repeated refusals), we silently log only that visitor out of the real site. They still see your public pages (no "blocked" screen )- but logins, admin routes, and customer data are gone. When they keep digging, they walk into a made-up company whose orders, invoices, keys, and logs all match each other.
>
> We built a deliberately vulnerable shop and ran 25 attacks against it on Node, Next.js, and Cloudflare. Without the plugin, all 25 got the data. With it, 0 of 25 did. We also replayed 1,040,242 recorded requests from 692 real people (public dataset) to check for false lockouts: it locked out nobody.
>
> Caveats: it's our own test shop and scripts, and the benchmark assumes the plugin has had a week to learn what the site normally serves. A smart agent may eventually spot the fakes (which is why the lockout never depends on fooling it). It doesn't replace patching.
>
> Curious what everyone thinks: where would an autonomous agent notice it was silently logged out first? And how would you test for false positives on shared corporate IPs?
>
> Repo and reproduction script (npm run compare):https://github.com/vzdr/cantic-maze

### Developer checks

Use Python 3.12 in a separate virtual environment and install the developer
tools with `python -m pip install -r .github/quality.txt`. The application
still uses only the standard library. With Gitleaks and npm available, run
`make -k check`. To opt into the local hook, run
`git config core.hooksPath .githooks`. Use disposable keys for all tests.

CI checks both supported endpoints of the Python test matrix, configuration,
90-day ticket references, secrets and duplication (50 tokens, 5% maximum).
TruffleHog runs without live verification. Build jobs use a disposable image
and emit a CycloneDX inventory to the job log. No image is published.
Signing and persistent SBOM storage are required before a release pipeline
can publish images. Repository settings remain unchanged by owner request.
Verify check results on the exact revision before merging each PR.

Initial advisory period owned by jwilliams99 through 14 January 2027 covers
format, imports, lint, types, unused code, complexity, coverage changes,
dependency and static findings. Review results on every PR. Promote
clean checks first, then enforce the rest by that date. Budgets are 10
cyclomatic complexity, 50 statements, five parameters and 1,000 lines per
file. Coverage should stay level or improve. The check logs show skipped
tests, coverage, duplication and scan results. Track first-pass rates and
time to resolve findings in the PR and issue history.

CI now fails on reported high or critical image findings.
A local arm64 Trivy comparison on 31 December 2026 counted 54 high package
findings across 17 advisories on the old Debian image. None listed a fixed
version. A smaller Debian candidate had 52 across 26 advisories. Neither
reported critical findings. The pinned Chainguard Python runtime reduced
the OS package count from 87 to 35 and reported zero high or critical findings.
[Debian coverage](https://trivy.dev/docs/latest/coverage/os/debian/) includes
unfixed issues. [Wolfi coverage](https://trivy.dev/docs/latest/coverage/os/wolfi/)
excludes them, so this comparison cannot establish that all 17 were fixed.
Keep the image local pending review by jwilliams99 by 14 January 2027.
Review upstream advisories and refresh the digest before distribution.

### Limits and recovery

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
The interoperability tests require the OpenSSL CLI. The runtime uses
only the Python standard library.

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
before an upgrade. To roll back, stop the service and restore that database
and its matching code. The migration runner also has explicit down steps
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
