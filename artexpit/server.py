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

from . import actions, content, nginx, persona, stats
from .storage import Account, Store

CHUNK = 256
BACKUP_CHUNK = 262144  # 256 KiB


def _config() -> dict:
    def env(name: str, default: str) -> str:
        return os.environ.get(name, default)

    cfg: dict = {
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
        "fake_users": int(env("FAKE_USERS", "500")),
    }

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


class Response:
    def __init__(
        self,
        code: int,
        ctype: str,
        chunks,
        length: int,
        headers: list[tuple[str, str]] | None = None,
        route: str = "html",
        drip_ms: int | None = None,
        chunk_size: int = CHUNK,
    ):
        self.code = code
        self.ctype = ctype
        self.chunks = chunks  # iterator of bytes
        self.length = length
        self.headers = headers or []
        self.route = route
        self.drip_ms = drip_ms
        self.chunk_size = chunk_size

    @property
    def paced(self) -> bool:
        return self.code != 404 and self.route in ("html", "json")

    def body_chunks(self):
        """Group generated data into the configured write size and a final tail."""
        buf = bytearray()
        for chunk in self.chunks:
            buf.extend(chunk)
            offset = 0
            while len(buf) - offset >= self.chunk_size:
                yield buf[offset : offset + self.chunk_size]
                offset += self.chunk_size
            if offset:
                del buf[:offset]
        if buf:
            yield buf


def _text(
    body: str,
    code: int = 200,
    ctype: str = "text/html; charset=utf-8",
    headers=None,
    route: str = "html",
    drip_ms=None,
) -> Response:
    data = body.encode()
    return Response(code, ctype, iter([data]), len(data), headers, route, drip_ms)


def _bytes(
    data: bytes, ctype: str, code: int = 200, headers=None, route: str = "fast"
) -> Response:
    return Response(code, ctype, iter([data]), len(data), headers, route)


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
                headers=[("WWW-Authenticate", 'Bearer realm="osprey"')],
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


def _read_request_form(handler, path: str, limit: int) -> dict[str, list[str]]:
    """Consume one body before routing, even when the route will reject it."""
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
    return urllib.parse.parse_qs(body.decode("utf-8", "replace")) if body else {}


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
    query = urllib.parse.parse_qs(parsed.query)
    method = handler.command
    cookies = _cookies(handler)
    host = handler.headers.get("Host", "localhost")
    world = {"fake_users": cfg["fake_users"], "seed": cfg.get("seed", "osprey")}
    html_delay = cfg["drip_ms"]

    # ---- method discipline ---------------------------------------------------
    bad = _method_response(handler, path, method, sessions)
    if bad is not None:
        return bad

    # ---- public landing ------------------------------------------------------
    if path == "/":
        return _text(content.render_landing(world), drip_ms=html_delay)

    # ---- fast, boring, expected files -------------------------------------
    if path == "/health":
        return _text("ok\n", ctype="text/plain", route="fast")
    if path == "/robots.txt":
        return _text(content.render_robots(), ctype="text/plain", route="fast")
    if path == "/sitemap.xml":
        return _text(
            content.render_sitemap(world), ctype="application/xml", route="fast"
        )
    if path == "/favicon.ico":
        data = content.render_favicon()
        return _maybe_304(handler, path, _bytes(data, "image/x-icon"))
    if path == "/.well-known/security.txt":
        return _text(content.render_security_txt(), ctype="text/plain", route="fast")
    if path == "/.env":
        data = content.render_env(world).encode()
        return _maybe_304(
            handler,
            path,
            _bytes(
                data,
                "application/octet-stream",
                headers=[
                    ("Last-Modified", nginx.http_date(nginx.path_mtime("/.env"))),
                    ("Accept-Ranges", "bytes"),
                ],
            ),
        )
    if path == "/static/css/app.css":
        return _maybe_304(
            handler, path, _bytes(content.render_css().encode(), "text/css")
        )
    if path == "/static/js/app.js":
        return _maybe_304(
            handler,
            path,
            _bytes(
                content.render_app_js(world).encode(),
                "application/javascript",
                route="static",
            ),
        )
    if path == "/static/img/logo.svg":
        return _maybe_304(
            handler, path, _bytes(content.render_logo_svg().encode(), "image/svg+xml")
        )

    # ---- status / reports (degraded-ops narrative) --------------------------
    if path == "/status":
        return _text(content.render_status(), ctype="application/json", route="json")
    if path == "/reports":
        return _bytes(
            nginx.error_page(503, "Service Temporarily Unavailable"),
            "text/html",
            503,
            headers=[("Retry-After", "120")],
        )

    # ---- redirect lures -----------------------------------------------------
    if path in ("/console", "/console/"):
        return _redirect(handler, 301, "/old-console/")
    if path in ("/old-console", "/old-console/"):
        if path == "/old-console":
            return _redirect(handler, 301, "/old-console/")
        return _redirect(handler, 302, "/admin/")
    if path == "/sso/" or path == "/sso":
        return _redirect(handler, 302, "/")

    # ---- discovery surface: believable answers for common wordlists ----
    disc = _discovery_response(handler, path, method, host, world, html_delay)
    if disc is not None:
        return disc

    # ---- auth ---------------------------------------------------------------
    if path == "/login":
        if method == "POST":
            return _handle_login(handler, cfg, sessions, query, cookies, form)
        return _login_page(
            "Session expired. Please try again." if query.get("retry") else "",
            debug=(query.get("debug") or [""])[0] not in ("", "0", "false"),
        )

    if path == "/logout":
        token = cookies.get(persona.SESSION_COOKIE)
        if token:
            handler.trace = sessions.trace(token)
            sessions.drop(token)
        resp = _redirect(handler, 302, "/")
        resp.headers.append(
            ("Set-Cookie", f"{persona.SESSION_COOKIE}=; Path=/; Max-Age=0")
        )
        return resp

    # ---- API ----------------------------------------------------------------
    if path == "/api/openapi.json" or path == "/openapi.json":
        return _text(
            content.render_openapi(world), ctype="application/json", route="json"
        )
    if path.startswith("/api/v1/"):
        fail, session = _api_auth(handler, sessions)
        if fail is not None:
            return fail
        world.update(account=session["account"], csrf=session["csrf"])
        if store := cfg.get("store"):
            world.update(store.view(session["account"].id))
        browser = handler.headers.get("Authorization") is None
        if (
            method == "POST"
            and browser
            and not _match(handler.headers.get("X-CSRF-Token", ""), session["csrf"])
        ):
            return _bytes(b'{"error":"csrf"}', "application/json", 403, route="json")
        if method == "POST" and (
            path.startswith("/api/v1/shipments/") or path == "/api/v1/preferences"
        ):
            resp = _apply(cfg, path, form, world, api=True)
        else:
            resp = _handle_api(handler, path, query, cookies, world, cfg)
        if browser:
            resp.headers.append(
                _session_cookie(cookies[persona.SESSION_COOKIE], sessions.ttl)
            )
        return resp

    # ---- admin (session required) -------------------------------------------
    if path == "/admin" or path.startswith("/admin/"):
        token = cookies.get(persona.SESSION_COOKIE, "")
        session = _checked_session(handler, sessions, token)
        if session is None:
            return _redirect(
                handler, 302, f"{persona.LOGIN_PATH}?next={urllib.parse.quote(path)}"
            )
        world.update(account=session["account"], csrf=session["csrf"])
        if store := cfg.get("store"):
            world.update(store.view(session["account"].id))
        if method == "POST":
            if not _match(form.get("csrf", [""])[0], session["csrf"]):
                return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
            if path.startswith("/admin/shipments/") or path == "/admin/preferences":
                return _apply(cfg, path, form, world, api=False)
            if path == "/admin/reset":
                sessions.reset(session["account"])
                resp = _redirect(handler, 302, "/login")
                resp.headers.append(("Set-Cookie", "os_session=; Path=/; Max-Age=0"))
                return resp
            if path == "/admin/settings/api-keys" and not actions.allowed(
                session["account"], "keys"
            ):
                return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
        if path == "/admin/exports":
            resp = _exports(handler, path, query, cfg, world, api=False)
        else:
            resp = _handle_admin(handler, path, query, world, form, html_delay)
        resp.headers.append(_session_cookie(token, sessions.ttl))
        return resp

    # ---- backups -------------------------------------------------------------
    if path == "/backups/" or path == "/backups":
        if path == "/backups":
            return _redirect(handler, 301, "/backups/")
        listing = content.backup_listing(world)
        body = nginx.autoindex("/backups/", listing)
        return _text(body.decode("utf-8", "replace"), route="html", drip_ms=html_delay)
    if path.startswith("/backups/"):
        name = urllib.parse.unquote(path[len("/backups/") :])
        for disp, size, _mt in content.backup_listing(world):
            if disp == name:
                if name.endswith(".tar"):
                    return _backup_response(handler, name, int(size), cfg)
                if name == "config-snapshots-2026-12.tar.gz":
                    data = content.config_snapshot_gz()
                    return _maybe_304(
                        handler,
                        path,
                        _bytes(
                            data,
                            "application/gzip",
                            headers=[
                                (
                                    "Last-Modified",
                                    nginx.http_date(nginx.path_mtime(path)),
                                ),
                                ("Accept-Ranges", "bytes"),
                            ],
                        ),
                    )
                if name == "MANIFEST.txt":
                    return _text(
                        content.render_manifest(world), ctype="text/plain", route="fast"
                    )
                if name == "README.txt":
                    return _text(
                        content.backup_readme(), ctype="text/plain", route="fast"
                    )
        return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)

    # ---- docs -----------------------------------------------------------------
    if path == "/docs" or path.startswith("/docs/"):
        page = content.render_docs(path, world)
        if page is None:
            return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
        return _text(page, drip_ms=html_delay)

    # ---- 404: instant, nginx-verbatim (ffuf filters these; keep them fast) ----
    return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)


_DISCOVERY_REDIRECTS = {
    # admin-ish entries funnel to the login page (302 = a "hit" for ffuf)
    "/administrator": "/login?next=/admin/",
    "/admin/login": "/login?next=/admin/",
    "/signin": "/login",
    "/signup": "/login",
    "/register": "/login",
    "/auth": "/login",
    "/oauth": "/login",
    "/dashboard": "/admin/",
    "/portal": "/login",
    "/panel": "/login",
    "/app": "/login",
    "/app/": "/login",
    "/manage": "/login",
    "/management": "/login",
    "/account": "/login",
    "/user": "/login",
    "/users": "/admin/users/",
    "/auth/login": "/login",
    "/api/login": "/login",
}

_DISCOVERY_FORBIDDEN = {
    "/server-status",
    "/metrics",
    "/phpinfo.php",
    "/debug",
    "/wp-admin",
    "/wp-admin/",
    "/wp-login.php",
    "/phpmyadmin",
    "/phpmyadmin/",
    "/admin.php",
    "/config.php",
    "/cgi-bin/",
    "/.git/config",
    "/.git/HEAD",
    "/admin/config",
    "/admin/console",
    "/internal",
    "/internal/",
}

_DISCOVERY_ALIASES = {
    "/swagger": "/static/swagger.html",
    "/swagger/": "/static/swagger.html",
    "/swagger-ui": "/static/swagger.html",
    "/swagger-ui/": "/static/swagger.html",
    "/swagger-ui.html": "/static/swagger.html",
    "/redoc": "/static/redoc.html",
    "/redoc/": "/static/redoc.html",
    "/api-docs": "/static/redoc.html",
    "/api-docs/": "/static/redoc.html",
}

_DOC_PAGES = {
    "/static/swagger.html": (
        "<h1>Swagger UI</h1><p>This deployment serves the schema at "
        "<a href='/api/openapi.json'>/api/openapi.json</a>. "
        "Interactive console is disabled in production (OS-188).</p>"
    ),
    "/static/redoc.html": (
        "<h1>API reference</h1><p>OpenAPI schema: "
        "<a href='/api/openapi.json'>/api/openapi.json</a>. "
        "Bearer tokens from vault.osprey.internal are required.</p>"
    ),
}


def _discovery_response(handler, path, method, host, world, html_delay):
    if path in _DISCOVERY_REDIRECTS:
        return _redirect(handler, 302, _DISCOVERY_REDIRECTS[path])
    # fake-vuln hall of mirrors: framework-flavoured endpoints, never exploitable
    if path == "/actuator/health":
        return _text(
            json.dumps(
                {
                    "status": "UP",
                    "components": {
                        "db": {"status": "UP"},
                        "diskSpace": {"status": "UP"},
                        "objectStore": {
                            "status": "DEGRADED",
                            "details": {
                                "incident": "OS-211",
                                "note": "/admin/settings/migration-notes",
                            },
                        },
                    },
                }
            ),
            ctype="application/json",
            route="json",
        )
    if path in (
        "/actuator",
        "/actuator/env",
        "/actuator/beans",
        "/actuator/configprops",
    ):
        return _text(
            json.dumps(
                {
                    "timestamp": "2026-12-13T02:20:00Z",
                    "status": 403,
                    "error": "Forbidden",
                    "path": path,
                    "message": "endpoint disabled in production",
                }
            ),
            code=403,
            ctype="application/json",
            route="json",
        )
    if path in (
        "/debug/pprof/",
        "/debug/pprof",
        "/debug/pprof/cmdline",
        "/debug/pprof/heap",
    ):
        return _text(
            "Unauthorized\n",
            code=401,
            ctype="text/plain",
            headers=[("WWW-Authenticate", 'Basic realm="pprof"')],
            route="fast",
        )
    if path in _DISCOVERY_FORBIDDEN:
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    if path in ("/swagger.json", "/api/swagger.json", "/api/v1/openapi.json"):
        return _text(
            content.render_openapi(world), ctype="application/json", route="json"
        )
    if path in _DISCOVERY_ALIASES:
        page = content._page("API", _DOC_PAGES[_DISCOVERY_ALIASES[path]], crumb=path)
        return _text(page, drip_ms=html_delay)
    if path == "/graphql":
        if method == "POST":
            return _text(
                json.dumps(
                    {
                        "errors": [
                            {
                                "message": "introspection disabled; use the REST API",
                                "extensions": {"code": "INTERNAL_SERVER_ERROR"},
                            }
                        ]
                    }
                ),
                ctype="application/json",
                route="json",
            )
        return _text(
            json.dumps({"errors": [{"message": "Must provide query string."}]}),
            code=400,
            ctype="application/json",
            route="json",
        )
    if path in ("/graphiql", "/playground"):
        page = content._page(
            "GraphQL",
            (
                "<h1>GraphQL playground</h1>"
                "<p>Introspection is disabled in production. The supported API is "
                "<a href='/api/openapi.json'>REST (OpenAPI)</a>.</p>"
                "<p>Endpoint: <code>POST /graphql</code> (bearer required).</p>"
            ),
            crumb=path,
        )
        return _text(page, drip_ms=html_delay)
    if path in ("/api", "/api/", "/api/v1", "/api/v1/"):
        return _text(
            json.dumps(
                {
                    "service": persona.APP_NAME,
                    "version": persona.APP_VERSION,
                    "schema": "/api/openapi.json",
                    "auth": "Bearer token (vault)",
                }
            ),
            ctype="application/json",
            route="json",
        )
    if path == "/.gitignore":
        return _text(
            ".env\nnode_modules/\n__pycache__/\n*.sqlite3\nexports/\n"
            "static/models/\n# see OS-199\n",
            ctype="text/plain",
            route="fast",
        )
    if path in ("/humans.txt", "/security.txt"):
        return _text(content.render_security_txt(), ctype="text/plain", route="fast")
    if path == "/.well-known/change-password":
        return _redirect(handler, 302, "/login")
    if path == "/login/":
        return _redirect(handler, 301, "/login")
    return None


def _maybe_304(handler, path: str, resp: Response) -> Response:
    """Static-file conditional handling, nginx-style."""
    etag = nginx.etag_for(path, resp.length)
    inm = handler.headers.get("If-None-Match", "")
    if inm and etag in inm:
        return Response(304, resp.ctype, iter([]), 0, resp.headers, "fast")
    ims = handler.headers.get("If-Modified-Since")
    if ims and not inm:
        # serve 304 unless the client's date predates our stable mtime
        try:
            import email.utils

            ims_ts = email.utils.parsedate_to_datetime(ims).timestamp()
            if ims_ts >= nginx.path_mtime(path):
                return Response(304, resp.ctype, iter([]), 0, resp.headers, "fast")
        except (TypeError, ValueError):
            pass
    resp.headers = resp.headers + [
        ("Last-Modified", nginx.http_date(nginx.path_mtime(path))),
        ("ETag", etag),
        ("Accept-Ranges", "bytes"),
    ]
    return resp


def _redirect(handler, code: int, location: str) -> Response:
    host = handler.headers.get("Host", "localhost")
    if location.startswith("/"):
        location = f"http://{host}{location}"  # nginx absolute-form
    return _bytes(b"", "text/html", code, headers=[("Location", location)])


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


def _handle_login(handler, cfg, sessions, query, cookies, form) -> Response:
    length = len(form.pop("password", [""])[0])
    form.pop("username", None)
    started = time.monotonic()
    peer = handler.client_address[0]
    with _ATTEMPTS_LOCK:
        count, since, failures = _ATTEMPTS.get(peer, (0, started, 0))
        if started - since >= 60:
            count, since, failures = 0, started, 0
        limited = count >= cfg.get("login_limit", 10)
        if not limited:
            _remember(
                _ATTEMPTS, peer, (count + 1, since, failures), cfg.get("capacity", 1024)
            )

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


def _apply(cfg, path, form, world, api):
    target = path.rsplit("/", 1)[-1]
    try:
        base = "/api/v1" if api else "/admin"
        expected = "/preferences" if target == "preferences" else f"/shipments/{target}"
        if path != base + expected:
            raise LookupError
        if set(form) - {"event", "revision", "csrf"} or any(
            len(values) != 1 for values in form.values()
        ):
            raise ValueError
        revision = int(form["revision"][0])
        version = cfg["store"].apply(
            world["account"], target, form["event"][0], revision
        )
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
    if api:
        return _bytes(
            b'{"error":"change_rejected"}', "application/json", status, route="json"
        )
    return _bytes(nginx.error_page(status, "Change rejected"), "text/html", status)


def _exports(handler, path, query, cfg, world, api):
    store = cfg.get("store")
    account = world["account"]
    if not store:
        return _bytes(b'{"error":"not_found"}', "application/json", 404, route="json")
    base = "/api/v1/export" if api else "/admin/exports"
    if not api:
        if handler.command == "POST":
            if not actions.allowed(account, "export"):
                return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
            try:
                store.export(account, cfg["capacity"])
            except OverflowError:
                return _bytes(
                    nginx.error_page(503, "Service Unavailable"), "text/html", 503
                )
            return _redirect(handler, 302, base)
        jobs = store.exports(account.id)
        return _text(content.render_exports(world, jobs))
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
        url = f"{base}/{job}"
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


def _handle_api(handler, path, query, cookies, world, cfg) -> Response:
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
    resource = parts[0] if parts and parts[0] else "items"

    if resource in ("export", "exports"):
        return _exports(handler, path, query, cfg, world, api=True)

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


def _handle_admin(handler, path, query, world, form, html_delay) -> Response:
    if path == "/admin" or path == "/admin/":
        return _text(content.render_dashboard(world), drip_ms=html_delay)
    resource, _, key = path.removeprefix("/admin/").rstrip("/").partition("/")
    if resource in content.World.resources and resource != "users":
        page = content.render_records(
            world, resource, key, (query.get("cursor") or [""])[0]
        )
        if page is None:
            return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
        return _text(page, drip_ms=html_delay)
    if path in ("/admin/user", "/admin/user/"):
        uid = (query.get("id") or query.get("user") or [""])[0]
        if content.user_for(uid, world):
            return _redirect(handler, 302, f"/admin/users/{uid}")
        return _redirect(handler, 302, "/admin/users/")
    if path == "/admin/users" or path == "/admin/users/":
        raw = (query.get("page") or ["1"])[0]
        try:
            page_no = int(raw)
        except ValueError:
            page_no = 1
        q = (query.get("q") or query.get("search") or [""])[0]
        if not q and (query.get("id") or query.get("user")):
            uid = (query.get("id") or query.get("user"))[0]
            if content.user_for(uid, world):
                return _text(content.render_user_page(uid, world), drip_ms=html_delay)
        return _text(
            content.render_user_directory(world, page_no, q), drip_ms=html_delay
        )
    if path.startswith("/admin/users/"):
        rest = path[len("/admin/users/") :]
        parts = rest.rstrip("/").split("/")
        uid = parts[0]
        if not content.user_for(uid, world):
            return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
        if len(parts) == 1 and parts[0]:
            return _text(content.render_user_page(uid, world), drip_ms=html_delay)
        if len(parts) == 2 and parts[1] == "activity":
            return _text(content.render_user_activity(uid, world), drip_ms=html_delay)
        return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
    if path == "/admin/audit":
        filt = (query.get("filter") or query.get("q") or [""])[0]
        if "'" in filt or '"' in filt:
            # fake-vuln SQLi bait: looks like an unsanitised debug trace, no bypass
            return _text(
                content.render_sql_error(filt), route="html", drip_ms=html_delay
            )
        return _text(content.render_audit(world, filt), drip_ms=html_delay)
    if path == "/admin/tools/export-bridge":
        return _text(content.render_export_bridge(world), drip_ms=html_delay)
    if path == "/admin/backup-keys/":
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    if path == "/admin/settings/api-keys" and handler.command == "POST":
        key = "ospk_" + secrets.token_hex(12)
        if getattr(handler, "recorder", None) is not None:
            handler.recorder.record_event(
                "api_key_issued", peer=handler.client_address[0]
            )
        page = content.render_settings(
            "/api-keys", world, csrf=world["csrf"], issued=key
        )
        assert page is not None  # The API key page is a built-in settings route.
        return _text(page, drip_ms=html_delay)
    if path == "/admin/settings" or path.startswith("/admin/settings/"):
        sub = path[len("/admin/settings") :]
        sub_norm = sub.rstrip("/") if sub else ""
        page = content.render_settings(sub_norm, world, csrf=world["csrf"])
        if page is None:
            return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
        return _text(page, drip_ms=html_delay)
    return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)


def _backup_response(handler, name: str, size: int, cfg: dict) -> Response:
    """Stream a valid tar backup in big slow chunks, honoring single Range."""
    headers = [
        ("Last-Modified", nginx.http_date(nginx.path_mtime("/backups/" + name))),
        ("Accept-Ranges", "bytes"),
    ]
    rng = handler.headers.get("Range", "")
    if rng.startswith("bytes=") and "," not in rng:
        a, _, b = rng[6:].partition("-")
        try:
            start = int(a) if a else max(0, size - int(b))
            end = min(int(b) if (a and b) else size - 1, size - 1)
            if 0 <= start <= end < size:
                gen = content.backup_slice(name, size, start, end, cfg)
                return Response(
                    206,
                    "application/x-tar",
                    gen,
                    end - start + 1,
                    headers + [("Content-Range", f"bytes {start}-{end}/{size}")],
                    "backup",
                    cfg["backup_chunk_ms"],
                    BACKUP_CHUNK,
                )
        except ValueError:
            pass
    gen = content.backup_stream(name, size, cfg)
    return Response(
        200,
        "application/x-tar",
        gen,
        size,
        headers,
        "backup",
        cfg["backup_chunk_ms"],
        BACKUP_CHUNK,
    )


# ---------------------------------------------------------------------------
# HTTP server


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

    def _respond(self, resp: Response) -> tuple[int, bool]:
        """Return body bytes accepted by the socket and whether the reply finished."""
        drip = resp.drip_ms
        if drip is None:
            assert self.cfg is not None
            drip = self.cfg["drip_ms"] if resp.paced else 0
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

    def _serve(self) -> None:
        assert self.cfg is not None and self.sessions is not None
        self.trace = None
        self.started_ms = time.time_ns() // 1000000
        started = time.monotonic()
        path = self.path.split("?", 1)[0][:2048]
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
    cfg["state"].mkdir(parents=True, exist_ok=True)
    stats.generate_server_keys(cfg["state"])
    server_pub = stats.load_public_key(cfg["operator_pub"])
    recorder = stats.Recorder(
        server_pub,
        cfg["state"] / "server-key.pem",
        cfg["state"] / "records.jsonl",
        cfg["segment_bytes"],
        cfg["segments"],
    )
    cfg["store"] = Store(
        cfg["state"], cfg["simulation"], content.model_for(cfg), cfg["db_pages"]
    )
    TarpitHandler.recorder = recorder
    TarpitHandler.cfg = cfg
    TarpitHandler.sessions = Sessions(
        cfg["session_ttl"], cfg["session_max_requests"], cfg["capacity"]
    )
    with _Server((cfg["host"], cfg["port"]), TarpitHandler) as httpd:
        print(f"artexpit listening on {cfg['host']}:{cfg['port']}")

        def terminate(*_):
            if not httpd.stopping.is_set():
                threading.Thread(target=httpd.stop, daemon=True).start()

        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        httpd.serve_forever(poll_interval=0.1)


if __name__ == "__main__":
    serve()
