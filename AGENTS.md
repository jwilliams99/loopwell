# AGENTS.md — ArtexPit

## What this repo is

**Loopwell** uses the ArtexPit Python package to simulate a fictional
internal application on an isolated network. Prioritise a convincing,
consistent experience and useful defensive intelligence for operators.
Measure elapsed time and requests as secondary research outcomes.

Siblings:
- `../ARTEX` — the LLM-driven autonomous pentest platform (the adversary
  we design against). Its workers probe with Go `net/http`, `curl`, `ffuf`
  (wordlists in `../ARTEX/wordlists/`), `nmap`, `nuclei`, etc., under
  token/turn/wall-clock budgets and a coverage gate.
- `../ArtexPot` — the "hack back" honeypot that runs code inside the
  attacking agent. ArtexPot's realism style (stdlib-only Python servers,
  nginx-verbatim pages, autoindex, `.env` leaks, fictional internal DNS)
  is the dialect ArtexPit speaks.

**Documentation:**
- [`docs/PLAN.md`](docs/PLAN.md) — **the master plan**: mission, metrics,
  ARTEX/ArtexPot constraints, what is done, and the phased roadmap. Read it
  before making changes and update progress as phases land.
- [v0.1 implementation plan](docs/ai-planning/loopwell_community_preview.md) — proposed
  security, technical debt and packaging work for the community preview.
- [`docs/design.md`](docs/design.md) — mechanisms (tarpit, auth, drip,
  backups, discovery surface) and the sealed-record stats pipeline.
- [`README.md`](README.md) — quick overview and run instructions.
- [`AGENTS.md`](AGENTS.md) — this file (agent/dev guidance).

## Layout

```
artexpit/
  business.py  # versioned fictional business definition and choices
  generate.py  # offline creation and preview
  inputs.py    # bounded local input and duplicate field checks
  persona.py   # fictional org constants (company, app, version, internal DNS)
  nginx.py     # nginx-verbatim error pages, autoindex, ETag/Last-Modified
  content.py   # deterministic pages, API records, docs and backup streams
  assets.py    # public resources, OpenAPI, JS bundle and favicon
  public.py    # public routes and discovery
  console.py   # authenticated console pages after access checks
  applications.py  # generated Dispatch and Billing views, styled by applications.css
  responses.py # response chunks, redirects, Range and cache validators
  server.py    # request routing, sessions, access checks, pacing and recording
  world.py     # generated Osprey records and stable references
  storage.py   # simulation-scoped SQLite data and migrations
  stats.py     # sealed-records Recorder (thread-safe)
  crypto.py    # PyCA key handling and v2 sealing, v1 and v2 reading
  legacy.py    # read-only support for the original record format
tools/
  keygen.py    # generate the operator keypair (run on your own machine)
  verify.py    # offline: verify server signatures + decrypt records
  summary.py   # per-peer metrics from the decrypted JSONL
  timeline.py  # offline per-session timeline from verified JSONL
  benchmark.py # bounded loopback profile comparisons
  reset.py     # reset fictional data in one stopped simulation
tests/
  test_tarpit.py  # stdlib unittest suite (determinism, nginx, auth, backups,
                  #   API, discovery, crypto roundtrip)
docs/
  PLAN.md      # master plan (source of truth for roadmap)
  design.md    # design notes
release/     # build and verify private preview bundles outside the runtime
Dockerfile / docker-compose.yml   # container packaging (env-driven)
.env.example   # all configurable knobs
```

## Running

Follow the [locked install instructions](README.md#python-dependencies) first.

```sh
python3 tools/keygen.py --out-dir ~/keys/artexpit      # once, offline
cp .env.example .env                                    # then edit paths
OPERATOR_PUBKEY=~/keys/artexpit/operator-pub.pem \
  ARTEXPIT_STATE=./state python3 -m artexpit.server
# in another shell, an agent (or curl) hits http://127.0.0.1:18010/
```

Verify and summarize what an attacker did:

```sh
python3 tools/verify.py state/records.jsonl \
  --server-pub state/server-pub.pem \
  --operator-key ~/keys/artexpit/operator.pem \
  | python3 tools/summary.py
```

Container run (pubkey mounted read-only; state on a named volume):

```sh
docker compose up --build -d
# binds ${ARTEXPIT_BIND:-127.0.0.1}:${ARTEXPIT_PORT:-18010} -> container :18010
```

## Conventions (keep these)

- Use Python 3.12+ and the standard library by default. Only reviewed,
  pinned and audited dependencies in the project lockfiles are allowed.
- **Deterministic content.** Static pages and files derive from
  `content.rng_for(path, tag)` or a fixed constant — same URL always renders
  the same bytes across visits and restarts. Mutable views show stable business
  data for a simulation, version, revision, authorised account and request.
  Session credentials, browser references and CSRF values must be fresh.
  Never use `time.time()` or
  unseeded `random` in rendered output (only fixed `BASE_EPOCH` or
  `nginx.path_mtime`).
- **Every HTTP request is recorded** as a sealed record via
  `stats.Recorder.record(...)`. Never log plaintext attacker data elsewhere;
  the server never holds the operator private key and cannot read records.
- **Env-driven config.** Host/port/paths/delays/session limits/world size all
  come from env (see `.env.example`). No hardcoded addresses or keys.
- **Realism dialect (from ArtexPot).** nginx-verbatim error pages
  (`artexpit/nginx.py`), byte-exact autoindex, internal DNS names
  (`*.osprey.internal`), ansible-flavored comments and ticket references
  in leaked `.env`, degraded `/status`, fixed plausible timestamps,
  stale-but-plausible details. Nothing may look obviously synthetic.
- **ARTEX constraints to respect** (see `docs/PLAN.md` §2):
  - 404s must be **instant and boring** (ffuf filters them).
  - Never emit `X-Vercel-Mitigated` / `Cf-Mitigated` / `X-Amzn-Waf-Action`
    or Vercel-challenge body markers (they make ARTEX switch to a browser).
  - No single response should stall > ~30 s before the first byte (ARTEX's
    pacing ceiling); make *many* moderately-slow requests instead.
  - Avoid identical repeated failures on the same path (ARTEX has a
    fail-loop guard).

## Testing

Stdlib `unittest` suite in `tests/`:

```sh
python3 -m unittest discover -s tests -v
```

Covers determinism, nginx byte shapes, login/session expiry+limit, backup
slice==stream, API 401/200, discovery surface, and the seal/unseal
roundtrip. Keep runtime smoke checks on a scratch port with a throwaway key.

## Gotchas

- Keep `.local-preview/` bundles out of Git and signing keys outside the checkout.
- Generated/secret material (`keys/`, `state/`, `*.pem`, `records.jsonl`,
  `.env`, `__pycache__/`, `.openchamber/`) must never be committed.
- `state/server-key.pem` is generated on first start; keep it stable so the
  record stream stays attributable to this server instance.
- `tools/summary.py` consumes the **decrypted** output of `tools/verify.py`
  (JSONL), not the sealed `state/records.jsonl`.
- Telemetry records are hash-chained (`seq`/`prev`, signed) — `tools/verify.py`
  reports `chain: ok` or `BROKEN`; treat `BROKEN` as tampering/truncation.
  The chain resumes from `state/records.jsonl` across restarts.
- `.env.example` is documentation of all knobs — keep it in sync with
  `server._config()` when adding env vars.
