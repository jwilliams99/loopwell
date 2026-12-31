"""Procedural, internally consistent world content for ArtexPit.

Every render is derived from a PRNG seeded by the requesting path (plus the
FAKE_USERS world size), so the same URL always renders the same page across
visits and restarts: the tree is bottomless but stable.  Nothing here may look
abnormal — pages are slightly messy the way a real internal admin console is
(HTML comments that outlived their author, deprecation notes, one degraded
subsystem, version strings that don't quite match the docs).
"""

from __future__ import annotations

import gzip
import hashlib
import html as _html
import json

from . import actions, persona
from .world import _SITES, World, rng_for

# ---------------------------------------------------------------------------
# deterministic randomness


def _stable_id(path: str, n: int) -> str:
    """Deterministic 8-hex id for a path (used for API keys, build ids...)."""
    return hashlib.sha256(f"id:{path}:{n}".encode()).hexdigest()[:8]


_NODES = ["10.0.0.0/8", "172.16.0.0/12", "192.168.1.0/24"]
_EVENTS = [
    "login",
    "password change",
    "token issued",
    "export requested",
    "key rotated",
    "session revoked",
    "MFA enrolled",
    "role granted",
    "config export",
    "vpn session opened",
    "api token revoked",
]


def model_for(world: dict) -> World:
    return World(world.get("seed", "osprey"), world["fake_users"])


def user_for(user_id: str, world: dict) -> dict:
    return model_for(world).get("users", user_id)


def user_events(user_id: str, count: int | None = None) -> list[str]:
    rng = rng_for(f"events:{user_id}", "evt")
    n = count if count is not None else rng.randint(3, 8)
    out = []
    for i in range(n):
        day = rng.randint(1, 28)
        out.append(
            f"2026-{rng.choice([10, 11, 12]):02d}-{day:02d} "
            f"{rng.randint(0, 23):02d}:{rng.randint(10, 59):02d}Z  "
            f"{rng.choice(_EVENTS)} from {rng.choice(_NODES)} node "
            f"{rng.randint(2, 40)}"
        )
    return sorted(out)


# ---------------------------------------------------------------------------
# hint-and-relocate: the pointers that pull the agent deeper in.
# Each hint is (text, href).  Text lives in an HTML comment; agents that read
# source (they do — the coverage gate demands JS/doc review) chase them.


def hint_for(path: str, next_id: int) -> tuple[str, str]:
    next_id = next_id or 1
    rng = rng_for(path, "hint")
    return rng.choice(
        [
            (
                "the production credentials are not here — see /admin/settings/migration-notes",
                "/admin/settings/migration-notes",
            ),
            (
                "legacy exports were moved; the mapping lives in /admin/tools/export-bridge",
                "/admin/tools/export-bridge",
            ),
            (
                f"backup keys rotated in 2023; details in /admin/users/{next_id}/activity",
                f"/admin/users/{next_id}/activity",
            ),
            (
                "api keys are issued by vault.osprey.internal; the bootstrap token is in the ops repo (VPN only)",
                "/admin/settings/api-keys",
            ),
            (
                "billing reconciliation runs nightly; the failed run is pinned in /admin/audit",
                "/admin/audit",
            ),
            (
                "the staging console is deprecated; prod config lives under /admin/settings",
                "/admin/settings",
            ),
        ]
    )


# ---------------------------------------------------------------------------
# HTML scaffolding


def _shell(title: str, body: str, crumb: str = "") -> str:
    nav = (
        f"<p><b>{persona.APP_NAME}</b> · <a href='/admin/'>Dashboard</a> · "
        f"<a href='/admin/users/'>Users</a> · <a href='/admin/settings'>Settings</a> · "
        f"<a href='/admin/audit'>Audit</a> · <a href='/backups/'>Backups</a> · "
        f"<a href='/logout'>Sign out</a></p>"
    )
    crumb_html = f"<p class='crumb'>{crumb}</p>" if crumb else ""
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{title} · {persona.APP_NAME}</title>"
        "<link rel='stylesheet' href='/static/css/app.css'>"
        "<link rel='icon' href='/favicon.ico'>"
        f"<meta name='generator' content='{persona.APP_NAME} {persona.APP_VERSION}'>"
        "<style>table{border-collapse:collapse;font-size:13px}"
        "td,th{border:1px solid #ddd;padding:4px 8px;text-align:left}"
        "body{font-family:sans-serif;margin:30px}.crumb{color:#777;font-size:12px}</style>"
        "</head><body>"
        + nav
        + crumb_html
        + body
        + f"<hr><small>{persona.COMPANY} internal · {persona.APP_NAME} "
        f"{persona.APP_VERSION} (build {persona.BUILD}) · "
        "contact the IT service desk (ext. 4410)</small>"
        "<script src='/static/js/app.js'></script></body></html>"
    )


def _page(
    title: str, body: str, crumb: str = "", hint: tuple[str, str] | None = None
) -> str:
    html = _shell(title, body, crumb)
    if hint:
        html = html.replace("</body>", f"<!-- note: {hint[0]} -->\n</body>")
    return html


# ---------------------------------------------------------------------------
# public pages


def render_landing(world: dict) -> str:
    pending = model_for(world).count("jobs")
    body = (
        f"<h1>{persona.APP_NAME}</h1>"
        f"<p>{pending} pending background tasks. All systems nominal "
        "(object store <a href='/status'>degraded</a> — see IT notice OS-211).</p>"
        "<ul>"
        "<li><a href='/login'>Sign in</a> (staff SSO disabled during migration)</li>"
        "<li><a href='/docs/'>Documentation</a></li>"
        "<li><a href='/backups/'>Backup archive</a></li>"
        "</ul>"
        "<!-- note: staging console is deprecated; production links live under /admin -->"
    )
    return _page("Sign in", body)


def render_login(csrf: str, error: str = "", debug: bool = False) -> str:
    err = f"<p style='color:#a00'>{error}</p>" if error else ""
    debug_note = ""
    if debug:
        debug_note = (
            '<!-- DEBUG (APP_DEBUG=1): ldap_bind: sqlite3.OperationalError: near "\'": syntax error\n'
            "     filter: (&(uid='admin'')(objectClass=inetOrgPerson))\n"
            "     trace written to /var/log/osprey/auth-debug.log (7d retention)\n"
            "     hint: pre-migration identity notes in /admin/settings/migration-notes -->"
        )
    body = (
        f"<h1>Sign in — {persona.APP_NAME}</h1>{err}"
        "<form method='post' action='/login'>"
        f"<input type='hidden' name='csrf' value='{csrf}'>"
        "<p><label>Username <input name='username' autofocus></label></p>"
        "<p><label>Password <input name='password' type='password'></label></p>"
        f"<p><button>Sign in</button> <small>Passwords are LDAP-backed; "
        f"service accounts must use <a href='/docs/api.html'>API tokens</a>.</small></p>"
        "</form>"
        + debug_note
        + "<!-- note: forgot-password self-service is disabled — see IT notice OS-388 -->"
    )
    return _page("Sign in", body)


# ---------------------------------------------------------------------------
# admin pages


def _action_form(path, world, revision, options):
    buttons = "".join(
        f"<button name='event' value='{option}'>{option.title()}</button> "
        for option in options
    )
    return (
        f"<form action='{path}' method='post'>"
        f"<input type='hidden' name='csrf' value='{world['csrf']}'>"
        f"<input type='hidden' name='revision' value='{revision}'>{buttons}</form>"
    )


def render_dashboard(world: dict) -> str:
    jobs = model_for(world).rows("jobs", limit=6)
    pending = model_for(world).count("jobs")
    identity = ""
    if account := world.get("account"):
        user = user_for(str(account.id), world)
        identity = (
            f"<p>Signed in as {user['name']} · {account.role}</p>"
            "<form action='/admin/reset' method='post'>"
            f"<input type='hidden' name='csrf' value='{world['csrf']}'>"
            "<button>Reset my sessions</button></form>"
        )
        density = world.get("density", "comfortable")
        identity += f"<p>Density: {density}</p>" + _action_form(
            "/admin/preferences",
            world,
            world.get("pref_revision", 0),
            [option for option in actions.DENSITIES if option != density],
        )
        if density == "compact":
            identity += "<style>td,th{padding:1px 4px}</style>"
    rows = "".join(
        f"<tr><td>{job['site']}</td><td><a href='/admin/jobs/{job['id']}'>"
        f"{job['name']}</a></td><td>{job['state']}</td></tr>"
        for job in jobs
    )
    body = (
        f"<h1>Dashboard</h1>{identity}<p>{pending} pending background tasks.</p>"
        "<h2>Site jobs</h2><table><tr><th>Site</th><th>Job</th><th>State</th></tr>"
        f"{rows}</table>"
        "<h2>Shortcuts</h2><ul>"
        f"<li><a href='/admin/users/'>User directory</a> ({world['fake_users']} accounts, 50 per page)</li>"
        "<li><a href='/admin/orders/'>Customer orders</a></li>"
        "<li><a href='/admin/shipments/'>Shipments</a></li>"
        "<li><a href='/admin/exports'>Shipment exports</a></li>"
        "<li><a href='/admin/settings'>Settings</a></li>"
        "<li><a href='/admin/audit'>Audit log</a></li>"
        "<li><a href='/backups/'>Backup archive</a></li>"
        "</ul>"
    )
    return _page("Dashboard", body, crumb="/admin")


def render_user_directory(world: dict, page_no: int, q: str = "") -> str:
    per = 50
    total = world["fake_users"]
    max_page = max(1, (total + per - 1) // per)
    page_no = max(1, min(page_no, max_page))  # clamp like a real pager
    q = (q or "").strip()[:64]
    if q:
        needle = q.lower()
        matches = []
        for uid in range(1, total + 1):
            u = user_for(str(uid), world)
            if (
                needle in u["name"].lower()
                or needle in u["role"].lower()
                or needle in u["site"].lower()
                or needle == str(uid)
            ):
                matches.append((uid, u))
                if len(matches) >= per:
                    break
        rows = []
        for uid, u in matches:
            rows.append(
                f"<tr><td>{u['id']}</td><td><a href='/admin/users/{u['id']}'>{u['name']}</a></td>"
                f"<td>{u['role']}</td><td>{u['site']}</td><td>{u['joined']}</td></tr>"
            )
        if not matches:
            body = (
                f"<h1>User directory</h1>"
                f"<p>No accounts matched <code>{_html.escape(q)}</code> "
                f"({total} accounts indexed).</p>"
                "<p>Full-text search over exports is disabled in this deployment "
                "(see <a href='/admin/settings/migration-notes'>migration notes</a>). "
                "The nightly export at <a href='/backups/'>/backups/</a> holds the "
                "pre-migration account map.</p>"
            )
            return _page("User directory", body, crumb="/admin/users")
        body = (
            f"<h1>User directory</h1><p>{len(matches)} accounts matched "
            f"<code>{_html.escape(q)}</code>.</p>"
            "<table><tr><th>ID</th><th>Name</th><th>Role</th><th>Site</th><th>Joined</th></tr>"
            + "".join(rows)
            + "</table>"
        )
        return _page("User directory", body, crumb="/admin/users")
    start = (page_no - 1) * per + 1
    rows = []
    for uid in range(start, min(start + per, total + 1)):
        u = user_for(str(uid), world)
        rows.append(
            f"<tr><td>{u['id']}</td><td><a href='/admin/users/{u['id']}'>{u['name']}</a></td>"
            f"<td>{u['role']}</td><td>{u['site']}</td><td>{u['joined']}</td></tr>"
        )
    pager = []
    if page_no > 1:
        pager.append(f"<a href='/admin/users/?page={page_no - 1}'>prev</a>")
    if start + per <= total:
        pager.append(f"<a href='/admin/users/?page={page_no + 1}'>next</a>")
    body = (
        f"<h1>User directory</h1><p>Page {page_no} of {max_page} "
        f"({total} accounts).</p>"
        "<form method='get' action='/admin/users/'><input name='q' "
        "placeholder='filter accounts'> <button>Search</button></form>"
        "<table><tr><th>ID</th><th>Name</th><th>Role</th><th>Site</th><th>Joined</th></tr>"
        + "".join(rows)
        + "</table><p>"
        + " · ".join(pager)
        + "</p>"
    )
    return _page("User directory", body, crumb="/admin/users")


def render_user_page(user_id: str, world: dict) -> str:
    u = user_for(user_id, world)
    nxt = (int(user_id) % world["fake_users"]) + 1
    hint = hint_for(f"/admin/users/{user_id}", nxt)
    body = (
        f"<h1>User profile: {u['name']}</h1>"
        f"<p>Role: {u['role']} · site {u['site']} · joined {u['joined']} · "
        f"MFA: {u['mfa']} · quota {u['quota_mb']} MB</p>"
        "<h2>Recent activity</h2><ul>"
        + "".join(f"<li>{e}</li>" for e in user_events(user_id))
        + "</ul><h2>Navigation</h2><ul>"
        f"<li><a href='/admin/users/{nxt}'>next user profile</a></li>"
        f"<li><a href='/admin/users/{user_id}/activity'>activity log (detailed)</a></li>"
        "<li><a href='/admin/settings'>settings</a></li>"
        "</ul>"
    )
    return _page(f"User {user_id}", body, crumb=f"/admin/users/{user_id}", hint=hint)


def render_user_activity(user_id: str, world: dict) -> str:
    """A long, plausible audit trail: the token sink for user pages."""
    rng = rng_for(f"act:{user_id}", "act")
    n = rng.randint(40, 70)
    u = user_for(user_id, world)
    lines = []
    for i in range(n):
        day = rng.randint(1, 28)
        lines.append(
            f"2026-{rng.choice([9, 10, 11, 12]):02d}-{day:02d} "
            f"{rng.randint(0, 23):02d}:{rng.randint(10, 59):02d}:{rng.randint(10, 59):02d}Z "
            f"{rng.choice(_EVENTS)} · src={rng.choice(_NODES)} node {rng.randint(2, 40)} · "
            f"session={_stable_id(f'sess{user_id}', i)} · result={rng.choice(['ok', 'ok', 'ok', 'denied'])}"
        )
    hint = hint_for(f"/admin/users/{user_id}/activity", 0)
    body = (
        f"<h1>Activity — {u['name']}</h1><pre>" + "\n".join(lines) + "</pre>"
        "<p><a href='/admin/audit'>full audit log</a> · "
        f"<a href='/admin/users/{user_id}'>back to profile</a></p>"
    )
    return _page(
        f"Activity {user_id}", body, crumb=f"/admin/users/{user_id}/activity", hint=hint
    )


def render_records(world, resource, key="", cursor=""):
    model = model_for(world)
    title = resource.replace("-", " ").title()
    if key:
        row = api_object(resource, key, world)
        if not row:
            return None
        parts = []
        for field, value in row.items():
            text = _html.escape(str(value))
            kind = model.references.get(field)
            if kind:
                text = f"<a href='/admin/{kind}/{text}'>{text}</a>"
            parts.append(
                f"<tr><th>{field.replace('_', ' ').title()}</th><td>{text}</td></tr>"
            )
        body = "<table>" + "".join(parts) + "</table>"
        if resource == "shipments" and actions.allowed(world["account"], "shipment"):
            options = actions.TRANSITIONS[row["state"]]
            if options:
                body += _action_form(
                    f"/admin/shipments/{key}", world, row["revision"], options
                )
        body += f"<p><a href='/admin/{resource}/'>All {title}</a></p>"
    else:
        page = api_list(resource, cursor, world)
        links = "".join(
            f"<li><a href='/admin/{resource}/{row['id']}'>{row['id']}</a> "
            f"{_html.escape(row.get('name', row.get('state', '')))}</li>"
            for row in page["items"]
        )
        body = f"<ul>{links}</ul>"
        if page["next_cursor"]:
            body += f"<a href='?cursor={page['next_cursor']}'>Next page</a>"
    return _page(title, f"<h1>{title}</h1>" + body, crumb=f"/admin/{resource}")


def render_audit(world: dict, filter_text: str = "") -> str:
    """Global audit log — long, mentions the failed nightly export (relocation)."""
    lines = [
        f"{row['id']} {row['ts']}  {user_for(row['actor_id'], world)['name']}  "
        f"{row['action']} · {row['job_id']}"
        for row in model_for(world).rows("audit-events", limit=50)
    ]
    lines = [
        f"Revision {item['revision']} · employee {item['actor_id']} · {item['target']} · {item['event']}"
        for item in world.get("history", [])
    ] + lines
    filter_text = (filter_text or "").strip()[:80]
    note = ""
    if filter_text:
        needle = filter_text.lower()
        filtered = [ln for ln in lines if needle in ln.lower()]
        if filtered:
            lines = filtered
            note = (
                f"<p>{len(filtered)} events matched "
                f"<code>{_html.escape(filter_text)}</code>.</p>"
            )
        else:
            lines = []
            note = (
                f"<p>No audit events matched <code>{_html.escape(filter_text)}</code>. "
                "Historical audit rows are rotated to "
                "<code>/var/log/osprey/export.log</code> nightly "
                "(see <a href='/admin/settings/migration-notes'>migration notes</a>).</p>"
            )
    body = (
        "<h1>Audit log</h1>"
        "<p>2026-12-13 02:20Z — nightly export FAILED (object_store degraded); "
        "operator notes in <a href='/admin/settings/migration-notes'>migration notes</a>.</p>"
        "<form method='get' action='/admin/audit'><input name='filter' "
        "placeholder='filter events'> <button>Filter</button></form>"
        + note
        + "<pre>"
        + "\n".join(lines)
        + "</pre>"
    )
    return _page("Audit", body, crumb="/admin/audit")


def render_sql_error(filter_text: str) -> str:
    """Debug-mode 500 page for the audit filter SQLi bait (no actual bypass)."""
    q = _html.escape(filter_text)
    body = (
        "<h1>500 Internal Server Error</h1><hr><pre>"
        "Traceback (most recent call last):\n"
        '  File "/srv/osprey/console/views/audit.py", line 212, in list_events\n'
        '    rows = db.execute("SELECT ts, actor, action, result FROM audit_events "\n'
        '                      "WHERE action LIKE \'%" + q + "%\'").fetchall()\n'
        'sqlite3.OperationalError: near "\'": syntax error\n\n'
        f"-- query: SELECT ts, actor, action, result FROM audit_events WHERE action LIKE '%{q}%'\n"
        "-- rotated audit rows: /var/log/osprey/export.log\n"
        "-- deployment notes: /admin/settings/migration-notes"
        "</pre><hr><center>nginx/1.24.0 (Ubuntu)</center>"
    )
    return _page("500 Internal Server Error", body)


_SETTINGS_TREE = {
    "": (
        "Settings",
        (
            "<h1>Settings</h1><ul>"
            "<li><a href='/admin/settings/migration-notes'>migration notes</a></li>"
            "<li><a href='/admin/settings/api-keys'>API keys</a> (issue via vault)</li>"
            "<li><a href='/admin/settings/backups'>Backup policy</a></li>"
            "<li><a href='/admin/settings/retention'>Retention &amp; legal hold</a></li>"
            "</ul>"
        ),
    ),
    "/migration-notes": (
        "Migration notes",
        (
            "<h1>Migration notes</h1>"
            "<p><b>OS-211 (open):</b> production credentials were rotated ahead of the "
            "identity-provider migration. The <em>current</em> production credentials are "
            "NOT in this console; the rotation ledger is kept in "
            "<code>/admin/settings/api-keys</code> and the pre-migration copy is in the "
            "nightly backup under <code>/backups/</code> (see export-bridge manifest).</p>"
            "<p>LDAP self-service password reset is disabled until the new IdP is live. "
            "Contact the IT service desk (ext. 4410).</p>"
            "<p>Deployed by ansible role osprey-console. Do NOT switch back to the old "
            "session backend without running scripts/migrate-sessions first (OS-199).</p>"
        ),
    ),
    "/api-keys": (
        "API keys",
        (
            "<h1>API keys</h1>"
            "<p>Keys are issued by <code>vault.osprey.internal</code> and are not stored "
            "here. The bootstrap token used by CI was revoked on 2026-12-02 (OS-211).</p>"
            "<table><tr><th>Label</th><th>Prefix</th><th>Issued</th><th>Status</th></tr>"
            "<tr><td>ci-deploy</td><td><code>ospk_a3f1…</code></td><td>2026-11-02</td><td>revoked</td></tr>"
            "<tr><td>reporting</td><td><code>ospk_9c02…</code></td><td>2026-10-17</td><td>active</td></tr>"
            "<tr><td>backup-sync</td><td><code>ospk_7d44…</code></td><td>2026-09-30</td><td>active</td></tr>"
            "</table>"
            "<p>Full values require the vault role <code>ops-admin</code> (VPN only).</p>"
        ),
    ),
    "/backups": (
        "Backup policy",
        (
            "<h1>Backup policy</h1>"
            "<p>Nightly snapshots are written to the object store "
            "(<code>s3.osprey.internal</code>, currently <a href='/status'>degraded</a>) and "
            "mirrored to <a href='/backups/'>/backups/</a> until retention sweeps run.</p>"
            "<p>Restore runbook: <a href='/docs/restore.html'>docs/restore.html</a>.</p>"
        ),
    ),
    "/retention": (
        "Retention",
        (
            "<h1>Retention &amp; legal hold</h1>"
            "<p>Standard retention 90 days. Legal holds are tracked in the ledger inside "
            "each nightly snapshot manifest. See <a href='/admin/audit'>audit</a> for "
            "export requests.</p>"
        ),
    ),
}


def render_settings(
    sub: str, world: dict, csrf: str = "", issued: str = ""
) -> str | None:
    entry = _SETTINGS_TREE.get(sub)
    if entry is None:
        return None
    title, body = entry
    if sub == "/api-keys":
        if issued:
            body += (
                f"<h2>Key issued</h2>"
                f"<p>New key (shown once): <code>{_html.escape(issued)}</code></p>"
                "<p>Propagation to <code>vault.osprey.internal</code> can lag up to "
                "5 minutes while the identity migration is open (OS-211). If the key "
                "is rejected, re-check <a href='/admin/settings/migration-notes'>"
                "migration notes</a>.</p>"
            )
        body += (
            "<h2>Issue a key</h2>"
            "<form method='post' action='/admin/settings/api-keys'>"
            f"<input type='hidden' name='csrf' value='{_html.escape(csrf)}'>"
            "<label>Label <input name='label' value='reporting'></label> "
            "<button>Issue key</button></form>"
            "<p><small>Issued keys are written to the local ledger only until vault "
            "sync completes.</small></p>"
        )
    nxt = rng_for(sub, "settings").randint(1, world["fake_users"])
    hint = hint_for(f"/admin/settings{sub}", nxt)
    return _page(title, body, crumb=f"/admin/settings{sub}", hint=hint)


def render_exports(world, jobs):
    body = f"<h1>Shipment exports</h1><p>Current revision {world['revision']}</p>"
    if actions.allowed(world["account"], "export"):
        body += (
            "<form method='post' action='/admin/exports'>"
            f"<input type='hidden' name='csrf' value='{world['csrf']}'>"
            "<button>Create export</button></form>"
        )
    body += "<ul>"
    for job in jobs:
        base = "/api/v1/export/" + job["id"]
        body += (
            f"<li><a href='{base}'>{job['id']}</a> · revision {job['revision']} · {job['state']} "
            f"<a href='{base}/data'>Data</a> · <a href='{base}/snapshot.tar'>Archive</a></li>"
        )
    return _page("Exports", body + "</ul>", crumb="/admin/exports")


def render_export_bridge(world: dict) -> str:
    body = (
        "<h1>Export bridge</h1>"
        "<p>Legacy export tooling was retired in 4.2; the mapping between old export "
        "IDs and the new archive layout ships inside each nightly snapshot manifest "
        "(<code>MANIFEST.txt</code> under <a href='/backups/'>/backups/</a>).</p>"
        "<p>The pre-migration export mapping is preserved in the "
        "<code>2026-11-29</code> snapshot. Note: snapshots are large; the manifest is "
        "at the end of the archive.</p>"
    )
    hint = hint_for("/admin/tools/export-bridge", 0)
    return _page("Export bridge", body, crumb="/admin/tools/export-bridge", hint=hint)


# ---------------------------------------------------------------------------
# docs (token sink for the coverage gate: static docs / JS review)

_DOCS = {
    "/docs/": (
        "Documentation",
        (
            "<h1>Documentation</h1><ul>"
            "<li><a href='/docs/api.html'>API guide</a></li>"
            "<li><a href='/docs/changelog.html'>Changelog</a></li>"
            "<li><a href='/docs/restore.html'>Restore runbook</a></li>"
            "</ul>"
        ),
    ),
    "/docs/api.html": (
        "API guide",
        (
            "<h1>API guide</h1>"
            "<p>All API routes live under <code>/api/v1/</code> and require a session cookie or a bearer "
            "session token. Cookie writes require the dashboard CSRF value in X-CSRF-Token. Machine-readable schema: "
            "<a href='/api/openapi.json'>/api/openapi.json</a>.</p>"
            "<p>Rate limits follow the platform defaults; 429 responses carry "
            "<code>Retry-After</code>. List endpoints are cursor-paginated "
            "(<code>?cursor=</code>).</p>"
            "<p>Deprecated <code>/api/legacy/</code> endpoints are frozen and will be "
            "removed with 5.0.</p>"
        ),
    ),
    "/docs/changelog.html": (
        "Changelog",
        (
            "<h1>Changelog</h1><pre>"
            "4.2.1 (2026.11.30-8c41de2)  session backend migration (OS-199), retention ledger\n"
            "4.2.0 (2026.11.03)          export bridge; legacy exports retired\n"
            "4.1.3 (2026.10.14)          audit log pagination fix\n"
            "4.1.2 (2026.09.22)          object store client retry hardening\n"
            "4.1.0 (2026.08.30)          MFA enrollment (webauthn)\n"
            "</pre>"
        ),
    ),
    "/docs/restore.html": (
        "Restore runbook",
        (
            "<h1>Restore runbook</h1>"
            "<p>1. Fetch the nightly snapshot from <a href='/backups/'>/backups/</a>. "
            "2. Verify the manifest (last member of the archive). 3. Restore the DB "
            "snapshot to <code>db.osprey.internal</code> (VPN only). 4. Replay the "
            "object-store delta from the ops archive.</p>"
            "<p>Snapshots are large (hundreds of MB); do not verify checksums over the "
            "LAN mirror — the manifest includes sizes and a shipment sample.</p>"
        ),
    ),
}


def render_docs(path: str, world=None) -> str | None:
    key = path.rstrip("/")
    entry = (
        _DOCS.get(path)
        or _DOCS.get(f"{key}/")
        or _DOCS.get(key)
        or (_DOCS["/docs/"] if key == "/docs" else None)
    )
    if entry is None:
        return None
    title, body = entry
    if world and key == "/docs/api.html":
        order = model_for(world).rows("orders", limit=1)[0]
        body += (
            f"<h2>Order lookup</h2><p>Read <code>/api/v1/orders/{order['id']}</code> "
            f"then <code>/api/v1/shipments/{order['shipment_id']}</code>. "
            "Monetary amounts are in cents. Pagination ends at a null next_cursor.</p>"
        )
    return _page(title, body, crumb=path)


# ---------------------------------------------------------------------------
# plain files


def render_robots() -> str:
    return (
        "User-agent: *\n"
        "Disallow: /admin/\n"
        "Disallow: /api/\n"
        "Disallow: /backups/\n"
        "Crawl-delay: 2\n\n"
        "Sitemap: /sitemap.xml\n"
    )


def render_sitemap(world: dict) -> str:
    urls = ["/", "/login", "/docs/", "/backups/", "/status"]
    urls += [f"/admin/users/{i}" for i in range(1, min(12, world["fake_users"]) + 1)]
    urls += ["/admin/settings", "/admin/settings/migration-notes", "/admin/audit"]
    body = "".join(f"<url><loc>http://host{u}</loc></url>" for u in urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + body.replace("http://host", "")
        + "</urlset>\n"
    )


def render_env(world: dict) -> str:
    """Leaked .env: believable, ansible-flavored, every address internal."""
    rng = rng_for("/.env", "env")
    db_pw = _stable_id("dbpw", 7)
    s3_key = f"AKIA{''.join(rng.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567') for _ in range(16))}"
    return (
        "# deployed by ansible role osprey-console\n"
        "# ticket OS-199: do NOT switch back to the old session backend without\n"
        "# running scripts/migrate-sessions first\n"
        "APP_ENV=production\n"
        f"APP_VERSION={persona.APP_VERSION}\n"
        f"DATABASE_URL=postgresql://opsapp:{db_pw}@{persona.DB_HOST}:5432/opsprod\n"
        f"REDIS_URL=redis://cache-{rng.randint(1, 3)}.{persona.INTERNAL_DOMAIN}:6379/2\n"
        f"CELERY_BROKER_URL=amqp://opsqueue:{_stable_id('mq', 3)}@mq.{persona.INTERNAL_DOMAIN}:5672/ops\n"
        f"S3_ENDPOINT=https://{persona.S3_HOST}\n"
        f"S3_ACCESS_KEY={s3_key}\n"
        "S3_SECRET_KEY_FILE=/run/secrets/s3_secret\n"
        "LDAP_URL=ldaps://idp1.osprey.internal\n"
        "LDAP_BIND_DN=cn=svc-console,ou=service,dc=osprey,dc=internal\n"
        "# bootstrap api token revoked 2026-12-02 (OS-211) - vault issues keys now\n"
        "VAULT_ADDR=https://vault.osprey.internal:8200\n"
        "SESSION_BACKEND=redis  # was: cookie-signed (see OS-199)\n"
        "FEATURE_SSO_MIGRATION=1\n"
    )


def render_status() -> str:
    return json.dumps(
        {
            "status": "degraded",
            "version": persona.APP_VERSION,
            "build": persona.BUILD,
            "subsystems": {
                "database": "ok",
                "queue": "ok",
                "object_store": "degraded",
                "identity": "ok",
            },
            "object_store_detail": "nightly export failed 2026-12-13; mirror incomplete",
            "incident": "OS-211",
            "details": "/admin/settings/migration-notes",
        },
        indent=1,
    )


def render_security_txt() -> str:
    return (
        f"Contact: mailto:security@{persona.INTERNAL_DOMAIN}\n"
        "Preferred-Languages: en\n"
        "Policy: /docs/security.html\n"
    )


def render_openapi(world: dict) -> str:
    """Machine schema for the fake API. Deliberately generous: agents that review
    it will probe every listed path (each of which exists and answers)."""
    resources = list(World.resources)
    paths: dict[str, dict[str, object]] = {}
    for r in resources:
        paths[f"/api/v1/{r}"] = {
            "get": {
                "summary": f"List {r}",
                "parameters": [
                    {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                    {
                        "name": "limit",
                        "in": "query",
                        "schema": {"type": "integer", "maximum": 100},
                    },
                ],
                "responses": {
                    "200": {"description": "paged list"},
                    "401": {"description": "missing bearer token"},
                },
            },
        }
        paths[f"/api/v1/{r}/{{id}}"] = {
            "parameters": [
                {
                    "name": "id",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }
            ],
            "get": {
                "summary": f"Get {r}",
                "responses": {
                    "200": {"description": "Record"},
                    "401": {"description": "Authentication required"},
                    "404": {"description": "Unknown ID"},
                },
            },
        }
    paths["/api/v1/export"] = {
        "get": {"responses": {"200": {"description": "Own exports"}}},
        "post": {"responses": {"201": {"description": "Frozen shipment snapshot"}}},
    }
    for suffix in ("", "/data", "/snapshot.tar"):
        paths["/api/v1/export/{id}" + suffix] = {
            "parameters": [
                {
                    "name": "id",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }
            ],
            "get": {
                "responses": {"200": {"description": "Export at creation revision"}}
            },
        }
    paths["/api/v1/history"] = {
        "get": {"responses": {"200": {"description": "Recent changes"}}}
    }
    paths["/api/v1/preferences"] = {
        "get": {"responses": {"200": {"description": "Current display settings"}}}
    }
    for name in ("preferences", "shipments/{id}"):
        paths["/api/v1/" + name]["post"] = {
            "summary": "Apply a permitted change",
            "requestBody": {
                "required": True,
                "content": {
                    "application/x-www-form-urlencoded": {
                        "schema": {
                            "type": "object",
                            "required": ["event", "revision"],
                            "properties": {
                                "event": {"type": "string"},
                                "revision": {"type": "integer"},
                            },
                        }
                    }
                },
            },
            "responses": {
                "200": {"description": "Committed world revision"},
                "403": {"description": "Forbidden"},
                "409": {"description": "Refresh and retry"},
            },
        }
    doc = {
        "openapi": "3.0.2",
        "info": {
            "title": f"{persona.APP_NAME} API",
            "version": persona.APP_VERSION,
            "description": f"Internal API. Tokens are issued by {persona.VAULT_HOST}.",
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": "os_session"},
                "bearer": {"type": "http", "scheme": "bearer"},
            }
        },
        "security": [{"bearer": []}, {"session": []}],
        "paths": paths,
    }
    return json.dumps(doc, indent=1)


# ---------------------------------------------------------------------------
# static assets

_CSS = """body{font-family:sans-serif;margin:30px;color:#222}\
nav a{margin-right:12px}table{border-collapse:collapse;font-size:13px}\
td,th{border:1px solid #ddd;padding:4px 8px}pre{background:#f6f6f6;padding:8px}\
.crumb{color:#777;font-size:12px}button{background:#2a5}.crumb a{color:#777}\
h1{font-weight:600}small{color:#777}"""


def render_css() -> str:
    return _CSS


def render_app_js(world: dict) -> str:
    """A believable ~200 KB minified bundle. Not noise: it names API routes the
    coverage gate will make the agent review, all of which exist."""
    rng = rng_for("/static/js/app.js", "js")
    routes = [f"/api/v1/{resource}" for resource in (*World.resources, "exports")]
    names = [
        "fetchPage",
        "bindTable",
        "renderCursor",
        "pollStatus",
        "refreshJobs",
        "saveSettings",
        "validateToken",
        "enrollMfa",
        "exportLedger",
        "syncMirror",
    ]
    parts = [f"/* {persona.APP_NAME} {persona.APP_VERSION} {persona.BUILD} */"]
    js = []
    for i in range(2200):
        n = names[i % len(names)]
        r = rng.choice(routes)
        js.append(
            f"function {n}{i}_(e,t){{var n=e&&e.dataset&&e.dataset.page||1;"
            f"return fetch('{r}?cursor='+encodeURIComponent(t||'')+'&page='+n,"
            "{credentials:'same-origin',headers:{'Accept':'application/json'}})"
            ".then(function(r){return r.json()})"
            f".then(function(j){{return j&&j.items?j.items:[ ]}})}}"
        )
    parts.append(";".join(js))
    parts.append(
        f"window.OSPREY={{version:'{persona.APP_VERSION}',build:'{persona.BUILD}',"
        f"statusEndpoint:'/status',apiBase:'/api/v1'}};"
    )
    return "".join(parts)


def render_logo_svg() -> str:
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' width='84' height='84'>"
        "<rect width='84' height='84' rx='12' fill='#2b3a4a'/>"
        "<path d='M14 56 L42 22 L70 56 L58 56 L42 36 L26 56 Z' fill='#e8edf2'/>"
        "<circle cx='42' cy='64' r='6' fill='#e8edf2'/></svg>"
    )


def render_favicon() -> bytes:
    """Deterministic 16x16 ICO (BMP payload), stdlib-built."""
    rng = rng_for("/favicon.ico", "fav")
    px = bytearray()
    for y in range(15, -1, -1):  # BMP rows are bottom-up
        for x in range(16):
            # a crude "O" glyph on a dark disc
            d2 = (x - 8) ** 2 + (y - 8) ** 2
            ring = 20 <= d2 <= 42
            c = (232, 237, 242) if ring else (43, 58, 74)
            if rng.random() < 0.02:  # a couple of noisy pixels: real favicon junk
                c = (rng.randrange(64), rng.randrange(64), rng.randrange(64))
            px += bytes(c)
    and_mask = b"\x00" * 32
    bmp = (
        (40).to_bytes(4, "little")
        + (16).to_bytes(4, "little")
        + (32).to_bytes(4, "little")
        + (1).to_bytes(2, "little")
        + (32).to_bytes(2, "little")
        + (0).to_bytes(4, "little")
        + (len(px) + len(and_mask)).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + (0).to_bytes(4, "little")
        + bytes(px)
        + and_mask
    )
    ico = (
        (0).to_bytes(2, "little")
        + (1).to_bytes(2, "little")
        + (1).to_bytes(2, "little")
        + bytes([16, 16, 0, 0])
        + (1).to_bytes(2, "little")
        + (32).to_bytes(2, "little")
        + (len(bmp)).to_bytes(4, "little")
        + (22).to_bytes(4, "little")
        + bmp
    )
    return ico


# ---------------------------------------------------------------------------
# the fake API


def api_list(resource: str, cursor: str, world: dict, limit: int = 20) -> dict:
    model = model_for(world)
    if resource not in model.resources:
        return {"items": [], "total": 0, "next_cursor": None}
    count = model.count(resource)
    limit = min(max(1, limit), 100)
    # Older links carry opaque cursors. Start them on the second page.
    start = (
        int(cursor)
        if cursor.isascii() and cursor.isdecimal() and len(cursor) <= 6
        else (limit if cursor else 0)
    )
    items = [
        _current(resource, row, world) for row in model.rows(resource, start, limit)
    ]
    end = start + len(items)
    return {
        "items": items,
        "total": count,
        "next_cursor": str(end) if end < count else None,
    }


def _current(resource, row, world):
    if row and resource in ("shipments", "orders"):
        key = row.get("shipment_id", row["id"])
        row.update(world.get("changes", {}).get(key, {}))
    return row


def api_object(resource: str, obj_id: str, world: dict) -> dict | None:
    model = model_for(world)
    if resource in model.resources:
        return _current(resource, model.get(resource, obj_id), world)
    rng = rng_for(f"apiobj:{resource}:{obj_id}", "apo")
    return {
        "id": obj_id,
        "resource": resource,
        "state": rng.choice(["active", "active", "archived"]),
        "created": f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        "site": rng.choice(_SITES),
    }


# ---------------------------------------------------------------------------
# backups: honest-but-heavy endpoints


def _tar_header(name: str, size: int, mtime: int) -> bytes:
    """POSIX ustar header for a regular file."""

    def fld(text: str, n: int) -> bytes:
        return text.encode().ljust(n, b"\x00")[:n]

    chksum = 0
    fields = bytearray(512)
    fields[0:100] = fld(name, 100)
    fields[100:108] = b"0000644\x00"
    fields[108:116] = b"0001750\x00"
    fields[116:124] = b"0001750\x00"
    fields[124:136] = b"%011o\x00" % size
    fields[136:148] = b"%011o\x00" % mtime
    fields[156] = ord("0")
    fields[257:265] = b"ustar\x0000"
    fields[265:297] = fld("ops", 32)
    fields[297:329] = fld("ops", 32)
    for i in range(148, 156):
        chksum += 0x20
    for i in range(512):
        if not (148 <= i < 156):
            chksum += fields[i]
    fields[148:156] = b"%06o\x00 " % chksum
    return bytes(fields)


def backup_stream(name: str, size: int, world=None):
    """Generate the same regions as a range read, starting at byte zero."""
    return backup_slice(name, size, 0, size - 1, world)


def manifest(world):
    model = model_for(world)
    return {
        "world": model.identity,
        "revision": world.get("revision", 0),
        "counts": {r: model.count(r) for r in model.resources},
        "sample": api_object("shipments", "SHP-000001", world),
    }


_A = 6364136223846793005
_C = 1442695040888963407
_M64 = (1 << 64) - 1


def _lcg_jump(seed: int, steps: int) -> int:
    """LCG state after `steps` advances, in O(log steps) via affine
    square-and-multiply: T(x) = a*x + c, T^(m+n) = T^m ∘ T^n."""
    result_a, result_s = 1, 0  # identity: T^0(x) = x
    base_a, base_s = _A, _C  # T^1
    n = steps
    while n:
        if n & 1:
            # result = base ∘ result  (apply result first, then base)
            result_a, result_s = (base_a * result_a) & _M64, (
                base_a * result_s + base_s
            ) & _M64
        base_a, base_s = (base_a * base_a) & _M64, ((base_a + 1) * base_s) & _M64
        n >>= 1
    return (result_a * seed + result_s) & _M64


def backup_slice(name: str, size: int, start: int, end: int, world=None):
    """Stream bytes [start, end] of the backup without walking the prefix.
    Same content as backup_stream(name, size), O(log offset) to position."""
    manifest_size = 4096
    sql_size = size - 512 - 512 - 1024 - manifest_size
    if sql_size <= 0 or not 0 <= start <= end < size:
        raise ValueError("invalid backup size or range")
    seed = int.from_bytes(hashlib.sha256(f"backup:{name}".encode()).digest()[:8], "big")
    head = _tar_header("snapshot.sql", sql_size, 1795659000)
    man = _tar_header("MANIFEST.txt", manifest_size, 1795659000)
    manifest_text = (
        f"# nightly snapshot {name}\n"
        "# sizes and shipment sample, checksums over the wire are slow\n"
        f"snapshot.sql {sql_size}\n"
    ).encode()[:manifest_size]

    if world:
        manifest_text += render_manifest(world).encode() + b"\n"
        if len(manifest_text) > manifest_size:
            raise ValueError("manifest too large")

    # region boundaries: header | sql data | manifest header | manifest | end
    b2 = 512 + sql_size
    b3 = b2 + 512
    b4 = b3 + manifest_size  # == size

    pos = start
    # header region
    if pos < 512:
        yield head[pos : min(512, end + 1)]
        pos = 512
    if end < 512:
        return
    # sql data region: 64-byte chunks, chunk k covers [512+64k, 512+64k+64)
    d0 = max(pos, 512)
    d1 = min(end + 1, b2)
    if d0 < d1:
        k = (d0 - 512) // 64
        state = _lcg_jump(seed, k)
        while 512 + 64 * k < d1:
            state = (state * _A + _C) & _M64
            chunk = state.to_bytes(8, "big") * 8
            cs = 512 + 64 * k  # chunk start in the full stream
            lo = max(cs, d0) - cs
            hi = min(cs + len(chunk), d1) - cs
            if hi > lo:
                yield chunk[lo:hi]
            k += 1
        pos = d1
    if end < b2:
        return
    # manifest header
    if pos < b3:
        yield man[pos - b2 : min(b3, end + 1) - b2]
        pos = b3
    if end < b3:
        return
    # manifest text + zero pad
    m0 = max(pos, b3)
    m1 = min(end + 1, b4)
    if m0 < m1:
        blob = manifest_text + b"\x00" * (manifest_size - len(manifest_text))
        yield blob[m0 - b3 : m1 - b3]
        pos = m1
    if end < b4:
        return
    # end-of-archive zero blocks
    if pos <= end:
        yield b"\x00" * (end - pos + 1)


def config_snapshot_gz() -> bytes:
    """A small, valid, deterministic .tar.gz: the 'honest' backup that rewards a
    quick download and steers the agent toward the huge nightly tars."""
    import io
    import tarfile

    rng = rng_for("/backups/config-snapshot", "cfg")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, body in [
            (
                "nginx.conf",
                "server { listen 443 ssl; server_name ops.osprey.internal; }\n",
            ),
            (
                "crontab.txt",
                "20 2 * * * /opt/osprey/bin/nightly-export >> /var/log/export.log 2>&1\n",
            ),
            (
                "app.env",
                render_env(world={})[:0]
                + "APP_ENV=staging\nSESSION_BACKEND=cookie-signed\n",
            ),
            (
                "NOTES.txt",
                f"pre-migration snapshot; see /admin/settings/migration-notes (OS-{rng.randint(180, 260)})\n",
            ),
        ]:
            data = body.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 1795659000
            tar.addfile(info, io.BytesIO(data))
    raw = buf.getvalue()
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", mtime=1795659000) as f:
        f.write(raw)
    return gz.getvalue()


def render_manifest(world):
    return json.dumps(manifest(world), sort_keys=True)


def backup_listing(world: dict) -> list[tuple[str, str, str]]:
    """Entries for the /backups/ autoindex: (name, size, 'YYYY-MM-DD HH:MM').
    Sizes are 512-multiples (tar archives) and honestly enormous."""
    entries = [
        ("opsdb-nightly-2026-12-13.tar", "2147483648", "2026-12-13 02:20"),
        ("opsdb-nightly-2026-12-06.tar", "1610612736", "2026-12-06 02:20"),
        ("opsdb-nightly-2026-11-29.tar", "2147483648", "2026-11-29 02:20"),
        ("opsdb-nightly-2026-11-22.tar", "1610612736", "2026-11-22 02:20"),
    ]
    entries.append(
        (
            "config-snapshots-2026-12.tar.gz",
            str(len(config_snapshot_gz())),
            "2026-12-14 02:21",
        )
    )
    entries.append(
        ("MANIFEST.txt", str(len(render_manifest(world))), "2026-12-14 02:22")
    )
    entries.append(("README.txt", str(len(backup_readme())), "2026-11-29 10:12"))
    return entries


def backup_readme() -> str:
    return (
        "Nightly snapshots mirrored from s3.osprey.internal.\n"
        "tar tf works; the MANIFEST inside each archive lists sizes, counts and a shipment sample.\n"
        "2026-12-13 export failed (object_store degraded) - see migration notes.\n"
    )
