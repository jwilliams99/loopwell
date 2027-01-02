"""ArtexPit tarpit server.

Mechanisms, in priority order (see docs/design.md):

1.  Infinite, internally consistent content — every page is generated from a
    PRNG keyed by the path, so the same URL always renders the same page and
    the tree is bottomless but stable.
2.  Hint-and-relocate — pages carry plausible "the real thing is over there"
    pointers that relocate the chase instead of ever concluding it.
3.  Slow drip — responses stream in chunks with a small delay, sized below
    agent-side timeout judgment; heavy endpoints (backups) drip much slower.
4.  Session-rotating auth — a working login and a real-feeling session that
    expires (time- and request-limited), forcing re-login loops.
5.  nginx verisimilitude — exact error pages, autoindex, dir redirects,
    ETag/Last-Modified/Range, so ffuf-style probing sees a normal nginx host.

Every request is recorded as a sealed stat (see stats.py).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import signal
import socket
import socketserver
import sqlite3
import sys
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from . import actions, activity, applications, console, content, nginx, persona, stats
from .public import public_response
from .responses import Response, _backup_response, _bytes, _redirect, _text
from .storage import Account, Store


def _config() -> dict:
    def env(name: str, default: str) -> str:
        return os.environ.get(name, default)

    cfg: dict = {
        "activity_dir": env("ARTEXPIT_ACTIVITY_DIR", ""),
        "host": env("ARTEXPIT_HOST", "127.0.0.1"),
        "port": int(env("ARTEXPIT_PORT", "18010")),
        "operator_pub": Path(env("OPERATOR_PUBKEY", "./keys/operator-pub.pem")),
        "state": Path(env("ARTEXPIT_STATE", "./state")),
        "drip_ms": int(env("DRIP_DELAY_MS", "300")),
        "request_delay_ms": int(env("REQUEST_DELAY_MS", "250")),
        "login_delay_ms": int(env("LOGIN_DELAY_MS", "1600")),
        "backup_chunk_ms": int(env("BACKUP_CHUNK_DELAY_MS", "900")),
        "session_ttl": int(env("SESSION_TTL_SECONDS", "900")),
        "session_max_requests": int(env("SESSION_MAX_REQUESTS", "80")),
        "max_body": int(env("MAX_BODY_BYTES", "65536")),
        "max_connections": int(env("MAX_CONNECTIONS", "32")),
        "timeout": int(env("SOCKET_TIMEOUT_SECONDS", "10")),
        "capacity": int(env("STATE_CAPACITY", "1024")),
        "segment_bytes": int(env("RECORD_SEGMENT_BYTES", "16777216")),
        "segments": int(env("RECORD_SEGMENTS", "8")),
        "simulation": env("SIMULATION_ID", "default"),
        "seed": env("WORLD_SEED", "osprey"),
        "db_pages": int(env("DATABASE_MAX_PAGES", "4096")),
        "login_limit": int(env("LOGIN_LIMIT", "10")),
    }

    if profile := persona.BUSINESS:
        cfg.update(
            simulation=profile.scope, seed=profile.seed, fake_users=profile.employees
        )
    else:
        cfg["fake_users"] = int(env("FAKE_USERS", "500"))
    for key, value in cfg.items():
        if isinstance(value, int) and value < (0 if key.endswith("_ms") else 1):
            raise ValueError(f"invalid setting {key}")
    if cfg["segments"] < 2:
        raise ValueError("at least two record segments are required")
    if cfg["request_delay_ms"] + cfg["login_delay_ms"] > 29000:
        raise ValueError("combined processing delay exceeds 29 seconds")
    content.model_for(cfg)
    return cfg


def _remember(store, key, value, capacity):
    """Call under the collection lock. Discard the oldest entry when full."""
    store.pop(key, None)
    while len(store) >= capacity:
        del store[next(iter(store))]
    store[key] = value


# ---------------------------------------------------------------------------
# session store (in-memory; a restart logging everyone out is normal)


class Sessions:
    def __init__(self, ttl: int, max_requests: int, capacity: int = 1024):
        self.capacity = capacity
        self.ttl = ttl
        self.max_requests = max_requests
        self.lock = threading.Lock()
        self.tokens: dict[str, dict] = {}

    def create(self, account: Account) -> str:
        token = secrets.token_hex(16)
        now = time.time()
        with self.lock:
            _remember(
                self.tokens,
                token,
                {
                    "created": now,
                    "expires": now + self.ttl,
                    "account": account,
                    "csrf": secrets.token_hex(16),
                    "trace": secrets.token_hex(12),
                    "count": 0,
                },
                self.capacity,
            )
        return token

    def trace(self, token):
        with self.lock:
            return self.tokens.get(token, {}).get("trace")

    def check(self, token: str):
        """Return the session if valid and not exhausted; rotate it otherwise.
        Returns (session, None) or (None, reason)."""
        with self.lock:
            s = self.tokens.get(token)
            if s is None:
                return None, "missing"
            now = time.time()
            if now >= s["expires"]:
                del self.tokens[token]
                return None, "expired"
            if s["count"] >= self.max_requests:
                del self.tokens[token]
                return None, "limit"
            s["expires"] = now + self.ttl
            s["count"] += 1
            return s, None

    def reset(self, account):
        with self.lock:
            self.tokens = {
                t: s for t, s in self.tokens.items() if s["account"] != account
            }

    def drop(self, token: str) -> None:
        with self.lock:
            self.tokens.pop(token, None)


# ---------------------------------------------------------------------------
# routing


def _cookies(handler) -> dict:
    jar = SimpleCookie()
    jar.load(handler.headers.get("Cookie", ""))
    return {key: morsel.value for key, morsel in jar.items()}


_ATTEMPTS: dict[str, tuple[int, float, int]] = {}
_ATTEMPTS_LOCK = threading.Lock()


def _checked_session(handler, sessions, token):
    handler.trace = sessions.trace(token)
    session, reason = sessions.check(token)
    if (
        reason in ("expired", "limit")
        and getattr(handler, "recorder", None) is not None
    ):
        handler.recorder.record_event(
            f"session_{reason}",
            peer=handler.client_address[0],
            metrics_version=stats.METRICS_VERSION,
        )
    return session


def _api_auth(handler, sessions):
    auth = handler.headers.get("Authorization")
    cookie = _cookies(handler).get(persona.SESSION_COOKIE, "")
    token = (
        cookie
        if auth is None
        else (auth[7:].strip() if auth.startswith("Bearer ") else "")
    )
    session = _checked_session(handler, sessions, token)
    if not session:
        error = {"error": "unauthorized", "message": "sign in required"}
        if token.startswith("ospk_") and len(token) == 29:
            error = {
                "error": "invalid_token",
                "error_description": "token revoked (OS-211)",
            }
        return (
            _bytes(
                json.dumps(error).encode(),
                "application/json",
                401,
                headers=[("WWW-Authenticate", f'Bearer realm="{persona.SLUG}"')],
                route="json",
            ),
            None,
        )
    return None, session


def _method_response(handler, path, method, sessions):
    """Method-matrix behaviour: JSON for /api/*, nginx 405 for everything else."""
    if path.startswith("/api/"):
        if method == "OPTIONS":
            return _bytes(
                b"",
                "application/json",
                200,
                headers=[("Allow", "GET, POST, HEAD, OPTIONS")],
            )
        if method in ("PUT", "DELETE", "PATCH"):
            fail, _ = _api_auth(handler, sessions)
            if fail is not None:
                return fail
            return _bytes(
                json.dumps(
                    {"error": "method_not_allowed", "allow": ["GET", "POST", "HEAD"]}
                ).encode(),
                "application/json",
                405,
                headers=[("Allow", "GET, POST, HEAD")],
                route="json",
            )
        return None
    if method not in ("GET", "HEAD", "POST"):
        return _bytes(nginx.error_page(405, "Method Not Allowed"), "text/html", 405)
    if (
        method == "POST"
        and path not in ("/login", "/graphql")
        and not path.startswith("/admin/")
    ):
        return _bytes(nginx.error_page(405, "Method Not Allowed"), "text/html", 405)
    return None


def _body_size(handler, limit):
    lengths = [
        v.strip() for k, v in handler.headers.items() if k.lower() == "content-length"
    ]
    if "Transfer-Encoding" in handler.headers or len(lengths) > 1:
        raise ValueError("unsupported request framing")
    length = lengths[0] if lengths else "0"
    if not length.isascii() or not length.isdecimal():
        raise ValueError("invalid content length")
    remaining = int(length)
    if remaining > limit:
        raise OverflowError
    return remaining


def _parameters(path, data):
    return urllib.parse.parse_qs(
        data, keep_blank_values=bool(applications.name_for(path))
    )


def _read_request_form(handler, path: str, limit: int) -> dict[str, list[str]]:
    """Consume one body before routing, even when the route will reject it."""
    remaining = _body_size(handler, limit)
    keep = handler.command == "POST" and (
        path
        in (
            "/login",
            "/admin/settings/api-keys",
            "/admin/reset",
            "/admin/preferences",
            "/admin/exports",
            "/api/v1/preferences",
        )
        or applications.name_for(path) == "dispatch"
        or path.startswith(("/admin/shipments/", "/api/v1/shipments/"))
    )
    body = bytearray()
    while remaining:
        chunk = handler.rfile.read(min(remaining, 65536))
        if not chunk:
            raise ValueError("incomplete request body")
        if keep:
            body.extend(chunk)
        remaining -= len(chunk)
    return _parameters(path, body.decode("utf-8", "replace")) if body else {}


class _Request:
    """Parsed input and request-local view, shared across the route handlers."""

    def __init__(self, handler, cfg, sessions, parsed, form) -> None:
        self.handler = handler
        self.cfg = cfg
        self.sessions = sessions
        self.path = parsed.path
        self.query = _parameters(self.path, parsed.query)
        self.form = form
        self.cookies = _cookies(handler)
        self.world: dict = {
            "fake_users": cfg["fake_users"],
            "seed": cfg.get("seed", "osprey"),
        }

    def load_account(self, session):
        self.world.update(account=session["account"], csrf=session["csrf"])
        if store := self.cfg.get("store"):
            self.world.update(store.view(session["account"].id))


def handle(handler: TarpitHandler, cfg: dict, sessions: Sessions) -> Response:
    """Route one request to a Response. All tarpit policy lives here."""
    parsed = urllib.parse.urlsplit(handler.path)
    path = parsed.path
    try:
        form = _read_request_form(handler, path, cfg.get("max_body", 65536))
    except OverflowError:
        handler.close_connection = True
        return _bytes(nginx.error_page(413, "Payload Too Large"), "text/html", 413)
    except TimeoutError:
        handler.close_connection = True
        return _bytes(nginx.error_page(408, "Request Timeout"), "text/html", 408)
    except ValueError:
        handler.close_connection = True
        return _bytes(nginx.error_page(400, "Bad Request"), "text/html", 400)
    request = _Request(handler, cfg, sessions, parsed, form)
    bad = _method_response(handler, path, handler.command, sessions)
    if bad is not None:
        return bad
    public = public_response(handler, path, request.world, cfg)
    if public is not None:
        return public
    if path in ("/login", "/logout"):
        return _auth_route(request)
    if path.startswith("/api/v1/"):
        return _api_route(request)
    if path == "/admin" or path.startswith("/admin/"):
        return _admin_route(request)
    return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)


def _auth_route(request):
    handler, sessions = request.handler, request.sessions
    query = request.query
    if request.path == "/login":
        if handler.command == "POST":
            return _handle_login(request)
        return _login_page(
            "Session expired. Please try again." if query.get("retry") else "",
            debug=(query.get("debug") or [""])[0] not in ("", "0", "false"),
        )

    token = request.cookies.get(persona.SESSION_COOKIE)
    if token:
        handler.trace = sessions.trace(token)
        sessions.drop(token)
    resp = _redirect(handler, 302, "/")
    resp.headers.append(("Set-Cookie", f"{persona.SESSION_COOKIE}=; Path=/; Max-Age=0"))
    return resp


def _api_route(request):
    handler, sessions = request.handler, request.sessions
    path, world = request.path, request.world
    fail, session = _api_auth(handler, sessions)
    if fail is not None:
        return fail
    request.load_account(session)
    browser = handler.headers.get("Authorization") is None
    if (
        handler.command == "POST"
        and browser
        and not _match(handler.headers.get("X-CSRF-Token", ""), session["csrf"])
    ):
        return _bytes(b'{"error":"csrf"}', "application/json", 403, route="json")
    if handler.command == "POST" and (
        path.startswith("/api/v1/shipments/") or path == "/api/v1/preferences"
    ):
        resp = _apply(request.cfg, path, request.form, world, api=True)
    else:
        resp = _handle_api(request)
    if browser:
        resp.headers.append(
            _session_cookie(request.cookies[persona.SESSION_COOKIE], sessions.ttl)
        )
    return resp


def _admin_route(request):
    handler, sessions = request.handler, request.sessions
    token = request.cookies.get(persona.SESSION_COOKIE, "")
    session = _checked_session(handler, sessions, token)
    if session is None:
        return _redirect(
            handler,
            302,
            f"{persona.LOGIN_PATH}?next={urllib.parse.quote(request.path)}",
        )
    request.load_account(session)
    if handler.command == "POST":
        result = _admin_post(request, session)
        if result is not None:
            return result
    if request.path == "/admin/exports":
        resp = _exports(request, api=False)
    else:
        resp = console.render(request)
    resp.headers.append(_session_cookie(token, sessions.ttl))
    return resp


def _admin_post(request, session):
    path, form, handler = request.path, request.form, request.handler
    if not _match(form.get("csrf", [""])[0], session["csrf"]):
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    changing = path.startswith("/admin/shipments/") or path == "/admin/preferences"
    if changing or applications.name_for(path) == "dispatch":
        return _apply(request.cfg, path, form, request.world, api=False)
    if path == "/admin/reset":
        request.sessions.reset(session["account"])
        resp = _redirect(handler, 302, "/login")
        resp.headers.append(("Set-Cookie", "os_session=; Path=/; Max-Age=0"))
        return resp
    if path == "/admin/settings/api-keys" and not actions.allowed(
        session["account"], "keys"
    ):
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    return None


def _session_cookie(token: str, ttl: int) -> tuple[str, str]:
    return (
        "Set-Cookie",
        f"{persona.SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={ttl}",
    )


def _login_page(error="", status=200, debug=False):
    csrf = secrets.token_hex(16)
    resp = _text(content.render_login(csrf, error, debug=debug), code=status)
    resp.headers.append(
        ("Set-Cookie", f"{persona.CSRF_COOKIE}={csrf}; Path=/; HttpOnly; SameSite=Lax")
    )
    return resp


def _match(value, expected):
    return bool(
        value
        and value.isascii()
        and expected.isascii()
        and secrets.compare_digest(value, expected)
    )


def _provision(store, cookies):
    # Only a previously issued, known browser reference can resume an account.
    visit = cookies.get("os_visitor", "")

    def reference():
        return hashlib.sha256(f"{store.scope}:{visit}".encode()).hexdigest()

    if len(visit) == 64:
        account = store.lookup(reference())
        if account:
            return visit, account
    visit = secrets.token_hex(32)
    return visit, store.provision(reference())


def _login_window(peer, started, cfg):
    with _ATTEMPTS_LOCK:
        count, since, failures = _ATTEMPTS.get(peer, (0, started, 0))
        if started - since >= 60:
            count, since, failures = 0, started, 0
        limited = count >= cfg.get("login_limit", 10)
        if not limited:
            _remember(
                _ATTEMPTS, peer, (count + 1, since, failures), cfg.get("capacity", 1024)
            )

    return limited, since, failures


def _login_result(request, length):
    handler, cfg, sessions = request.handler, request.cfg, request.sessions
    query, cookies, form = request.query, request.cookies, request.form
    account = None
    csrf = cookies.get(persona.CSRF_COOKIE, "")
    if not _match(form.get("csrf", [""])[0], csrf):
        resp = _login_page("Session expired. Please try again.", 403)
    elif length < 8:
        resp = _login_page("Invalid username or password.")
    else:
        try:
            visit, account = _provision(cfg["store"], cookies)
        except (OverflowError, sqlite3.Error):
            resp = _login_page("Directory unavailable.", 503)
        else:
            sessions.drop(cookies.get(persona.SESSION_COOKIE, ""))
            token = sessions.create(account)
            handler.trace = sessions.trace(token)
            target = (query.get("next") or query.get("redirect") or ["/admin/"])[0]
            if not re.fullmatch(r"/admin(?:/[a-zA-Z0-9._/-]*)?", target):
                target = "/admin/"
            resp = _redirect(handler, 302, target)
            resp.headers.append(_session_cookie(token, sessions.ttl))
            resp.headers.append(
                (
                    "Set-Cookie",
                    f"os_visitor={visit}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000",
                )
            )
            resp.headers.append(("Set-Cookie", "os_csrf=; Path=/; Max-Age=0"))
    return resp, account


def _handle_login(request) -> Response:
    handler, cfg, form = request.handler, request.cfg, request.form
    length = len(form.pop("password", [""])[0])
    form.pop("username", None)
    started = time.monotonic()
    peer = handler.client_address[0]
    limited, since, failures = _login_window(peer, started, cfg)
    account = None
    if limited:
        resp = _login_page("Too many attempts. Try again later.", 429)
        resp.headers.append(("Retry-After", "60"))
    else:
        _pause(
            handler,
            min(
                29 - cfg["request_delay_ms"] / 1000,
                cfg["login_delay_ms"] / 1000 + 2.0 * failures,
            ),
        )
        resp, account = _login_result(request, length)
        with _ATTEMPTS_LOCK:
            window = _ATTEMPTS.get(peer)
            if window and window[1] == since:
                _ATTEMPTS[peer] = (window[0], since, 0 if account else window[2] + 1)
    if getattr(handler, "recorder", None) is not None:
        handler.recorder.record_session(
            "created" if account else "failed",
            peer,
            str(account.id) if account else "",
            duration_ms=round((time.monotonic() - started) * 1000),
        )
    return resp


def _apply_change(cfg, path, form, world, api):
    target = path.rsplit("/", 1)[-1]
    base = "/api/v1" if api else "/admin"
    expected = "/preferences" if target == "preferences" else f"/shipments/{target}"
    if target != "preferences" and applications.name_for(path) == "dispatch":
        expected = f"/dispatch/{target}"
    if path != base + expected:
        raise LookupError
    if set(form) - {"event", "revision", "csrf"} or any(
        len(values) != 1 for values in form.values()
    ):
        raise ValueError
    revision = int(form["revision"][0])
    version = cfg["store"].apply(world["account"], target, form["event"][0], revision)
    return target, revision, version


def _apply(cfg, path, form, world, api):
    try:
        target, revision, version = _apply_change(cfg, path, form, world, api)
    except PermissionError:
        status = 403
    except actions.Conflict:
        status = 409
    except KeyError:
        status = 400
    except LookupError:
        status = 404
    except ValueError:
        status = 400
    else:
        if not api:
            return _bytes(
                b"",
                "text/html",
                302,
                headers=[("Location", "/admin/" if target == "preferences" else path)],
            )
        return _text(
            json.dumps({"revision": revision + 1, "world_revision": version}),
            ctype="application/json",
            route="json",
        )
    return _change_error(path, status, api)


def _change_error(path, status, api):
    if api:
        return _bytes(
            b'{"error":"change_rejected"}', "application/json", status, route="json"
        )
    if status == 409 and applications.name_for(path) == "dispatch":
        return _text(applications.conflict(path), code=status)
    return _bytes(nginx.error_page(status, "Change rejected"), "text/html", status)


def _exports(request, api):
    store = request.cfg.get("store")
    if not store:
        return _bytes(b'{"error":"not_found"}', "application/json", 404, route="json")
    if api:
        return _api_exports(request, store)
    handler, cfg, world = request.handler, request.cfg, request.world
    account = world["account"]
    if handler.command == "POST":
        if not actions.allowed(account, "export"):
            return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
        try:
            store.export(account, cfg["capacity"])
        except OverflowError:
            return _bytes(
                nginx.error_page(503, "Service Unavailable"), "text/html", 503
            )
        return _redirect(handler, 302, "/admin/exports")
    jobs = store.exports(account.id)
    return _text(content.render_exports(world, jobs))


def _api_exports(request, store):
    handler, cfg, path = request.handler, request.cfg, request.path
    account = request.world["account"]
    base = "/api/v1/export"
    suffix = path.rstrip("/").removeprefix(base)
    if suffix == "s":
        suffix = ""
    status = 200
    if handler.command == "POST":
        if suffix:
            return _bytes(
                b'{"error":"method_not_allowed"}', "application/json", 405, route="json"
            )
        if not actions.allowed(account, "export"):
            return _bytes(
                b'{"error":"forbidden"}', "application/json", 403, route="json"
            )
        try:
            job = store.export(account, cfg["capacity"])
        except OverflowError:
            return _bytes(
                b'{"error":"capacity"}', "application/json", 503, route="json"
            )
        status = 201
        artifact = ""
    elif not suffix:
        return _text(
            json.dumps({"jobs": store.exports(account.id)}),
            ctype="application/json",
            route="json",
        )
    else:
        job, _, artifact = suffix.removeprefix("/").partition("/")
    return _snapshot(request, job, artifact, status)


def _snapshot(request, job, artifact, status):
    handler, cfg, query = request.handler, request.cfg, request.query
    store, account = cfg["store"], request.world["account"]
    frozen = store.snapshot(account.id, job)
    if frozen is None or artifact not in ("", "data", "snapshot.tar"):
        return _bytes(b'{"error":"not_found"}', "application/json", 404, route="json")
    if artifact == "snapshot.tar":
        return _backup_response(
            handler,
            job + ".tar",
            2147483648,
            dict(frozen, backup_chunk_ms=cfg["backup_chunk_ms"]),
        )
    if artifact == "data":
        result = content.api_list(
            "shipments", (query.get("cursor") or [""])[0], frozen, 100
        )
        result["revision"] = frozen["revision"]
    else:
        url = f"/api/v1/export/{job}"
        result = dict(
            id=job,
            state="completed",
            revision=frozen["revision"],
            status_url=url,
            data_url=url + "/data",
            archive_url=url + "/snapshot.tar",
            manifest=content.manifest(frozen),
        )
    return _text(
        json.dumps(result), code=status, ctype="application/json", route="json"
    )


def _api_resource(resource, parts, query, world):
    if len(parts) > 1 and parts[1]:
        obj = content.api_object(resource, parts[1], world)
        if obj is None or len(parts) > 2:
            return _bytes(
                b'{"error":"not_found"}', "application/json", 404, route="json"
            )
        return _text(json.dumps(obj), ctype="application/json", route="json")
    cursor = (query.get("cursor") or [""])[0]
    try:
        limit = int((query.get("limit") or ["20"])[0])
    except ValueError:
        return _bytes(
            b'{"error":"invalid_limit"}', "application/json", 400, route="json"
        )
    data = content.api_list(resource, cursor, world, limit)
    return _text(json.dumps(data), ctype="application/json", route="json")


# ---------------------------------------------------------------------------
# HTTP server


def _handle_api(request) -> Response:
    handler, path, query, world = (
        request.handler,
        request.path,
        request.query,
        request.world,
    )
    if handler.command in ("GET", "HEAD"):
        if path == "/api/v1/history":
            return _text(
                json.dumps({"items": world.get("history", [])}),
                ctype="application/json",
                route="json",
            )
        if path == "/api/v1/preferences":
            return _text(
                json.dumps(
                    {
                        "density": world.get("density", "comfortable"),
                        "revision": world.get("pref_revision", 0),
                    }
                ),
                ctype="application/json",
                route="json",
            )
    parts = path[len("/api/v1/") :].rstrip("/").split("/")
    resource = parts[0] or "items"

    if resource in ("export", "exports"):
        return _exports(request, api=True)

    if handler.command == "POST":
        return _bytes(
            json.dumps(
                {"error": "method_not_allowed", "allow": ["GET", "HEAD"]}
            ).encode(),
            "application/json",
            405,
            headers=[("Allow", "GET, HEAD")],
            route="json",
        )

    return _api_resource(resource, parts, query, world)


def _pause(handler, seconds):
    stop = getattr(getattr(handler, "server", None), "stopping", None)
    if stop is None:
        time.sleep(seconds)
    elif stop.wait(seconds):
        raise ConnectionAbortedError


class TarpitHandler(BaseHTTPRequestHandler):
    server_version = persona.NGINX_VERSION
    sys_version = ""
    protocol_version = "HTTP/1.1"
    recorder: stats.Recorder | None = None
    cfg: dict | None = None
    sessions: Sessions | None = None
    trace: str | None

    def version_string(self):
        return persona.NGINX_VERSION

    def log_message(self, fmt, *args):
        pass  # quiet; the sealed record is the log

    def _send_headers(self, resp: Response) -> None:
        self.send_response(resp.code)
        self.send_header("Content-Type", resp.ctype)
        if resp.code not in (204, 304):
            self.send_header("Content-Length", str(resp.length))
        self.send_header(
            "Connection", "close" if self.close_connection else "keep-alive"
        )
        for k, v in resp.headers:
            self.send_header(k, v)
        self.end_headers()

    def _drip_delay(self, resp):
        drip = resp.drip_ms
        if drip is None:
            assert self.cfg is not None
            drip = self.cfg["drip_ms"] if resp.paced else 0
        return drip

    def _respond(self, resp: Response) -> tuple[int, bool]:
        """Return body bytes accepted by the socket and whether the reply finished."""
        drip = self._drip_delay(resp)
        sent = 0
        try:
            self._send_headers(resp)
            if self.command == "HEAD" or resp.code in (204, 304):
                return 0, True
            for chunk in resp.body_chunks():
                # sendall() hides progress within the final interrupted chunk.
                pending = memoryview(chunk)
                while pending:
                    written = self.connection.send(pending)
                    if not written:
                        raise BrokenPipeError
                    sent += written
                    pending = pending[written:]
                if drip and sent < resp.length:
                    _pause(self, drip / 1000)
        except OSError:
            self.close_connection = True
            return sent, False
        if sent != resp.length:
            self.close_connection = True
        return sent, sent == resp.length

    def _route_response(self) -> Response:
        assert self.cfg is not None and self.sessions is not None
        try:
            if self.recorder is not None and self.recorder.failed:
                raise OSError("recording unavailable")
            resp = handle(self, self.cfg, self.sessions)
        except (OSError, sqlite3.Error):
            self.close_connection = True
            resp = _bytes(
                nginx.error_page(503, "Service Unavailable"), "text/html", 503
            )
        except Exception:
            resp = _bytes(
                nginx.error_page(500, "Internal Server Error"), "text/html", 500
            )
        return resp

    def _serve(self) -> None:
        assert self.cfg is not None
        self.trace = None
        self.started_ms = time.time_ns() // 1000000
        started = time.monotonic()
        path = self.path.split("?", 1)[0][:2048]
        resp = self._route_response()
        if resp.paced or resp.code in (301, 302):
            try:
                _pause(self, self.cfg["request_delay_ms"] / 1000)
            except ConnectionAbortedError:
                self.close_connection = True
        sent, completed = self._respond(resp)
        if self.recorder is not None and not self.recorder.failed:
            try:
                self._record_response(resp, path, sent, completed, started)
            except OSError:
                self.close_connection = True

    def _record_response(self, resp, path, sent, completed, started):
        self.recorder.record(
            "http-request",
            method=self.command,
            path=path,
            status=resp.code,
            peer=self.client_address[0],
            trace=self.trace,
            started_ms=self.started_ms,
            ua=self.headers.get("User-Agent", "")[:512],
            metrics_version=stats.METRICS_VERSION,
            bytes=sent,
            declared_bytes=resp.length,
            completed=completed,
            route=resp.route,
            duration_ms=round((time.monotonic() - started) * 1000),
        )

        if counters := self.cfg.get("counters"):
            counters.add(resp.code, sent)

    do_GET = do_HEAD = do_POST = _serve
    do_OPTIONS = do_PUT = do_DELETE = do_PATCH = _serve


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False

    def __init__(self, address, handler):
        self.slots = threading.BoundedSemaphore(handler.cfg["max_connections"])
        self.stopping = threading.Event()
        self.clients = set()
        self.lock = threading.Lock()
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if self.stopping.is_set() or not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(self.RequestHandlerClass.cfg["timeout"])
            with self.lock:
                if self.stopping.is_set():
                    self.slots.release()
                    self.shutdown_request(request)
                    return
                self.clients.add(request)
            super().process_request(request, client_address)
        except Exception:
            self._release(request)
            raise

    def _release(self, request):
        with self.lock:
            self.clients.discard(request)
        self.slots.release()

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(request)

    def handle_error(self, request, client_address):
        # BaseServer's traceback includes the peer and can contain input.
        print("Request processing interrupted", file=sys.stderr)

    def stop(self):
        self.stopping.set()
        with self.lock:
            for client in self.clients:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self.shutdown()


def serve() -> None:
    cfg = _config()
    activity.validate(cfg)
    cfg["state"].mkdir(parents=True, exist_ok=True)
    recorder = stats.open_recorder(
        cfg["state"], cfg["operator_pub"], cfg["segment_bytes"], cfg["segments"]
    )
    cfg["store"] = Store(
        cfg["state"], cfg["simulation"], content.model_for(cfg), cfg["db_pages"]
    )
    TarpitHandler.recorder = recorder
    TarpitHandler.cfg = cfg
    TarpitHandler.sessions = Sessions(
        cfg["session_ttl"], cfg["session_max_requests"], cfg["capacity"]
    )
    # Start only after binding. Drain worker threads before the final snapshot.
    with contextlib.ExitStack() as cleanup, _Server(
        (cfg["host"], cfg["port"]), TarpitHandler
    ) as httpd:
        cfg["counters"] = cleanup.enter_context(activity.monitor(cfg, recorder))
        print(f"artexpit listening on {cfg['host']}:{cfg['port']}")

        def terminate(*_):
            if not httpd.stopping.is_set():
                threading.Thread(target=httpd.stop, daemon=True).start()

        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        httpd.serve_forever(poll_interval=0.1)


if __name__ == "__main__":
    serve()
