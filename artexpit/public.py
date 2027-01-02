"""Public Osprey routes. Leave authenticated paths to the session handler."""

import json
import urllib.parse
from pathlib import Path

from . import assets, content, nginx, persona
from .responses import _backup_response, _bytes, _maybe_304, _redirect, _text


def public_response(handler, path, world, cfg):
    html_delay = cfg["drip_ms"]
    if path == "/":
        return _text(content.render_landing(world), drip_ms=html_delay)
    for route in (_app_styles, _static, _service_status, _discovery, _api_docs):
        response = route(handler, path, world, html_delay)
        if response is not None:
            return response
    if path in ("/api/openapi.json", "/openapi.json"):
        return _text(
            assets.render_openapi(world), ctype="application/json", route="json"
        )
    if path == "/backups" or path.startswith("/backups/"):
        return _backups(handler, path, world, cfg)
    if path == "/docs" or path.startswith("/docs/"):
        page = content.render_docs(path, world)
        if page is not None:
            return _text(page, drip_ms=html_delay)
    return None


def _app_styles(handler, path, world, _delay):
    if persona.BUSINESS and path == "/static/css/applications.css":
        css = Path(__file__).with_name("applications.css").read_bytes()
        return _bytes(css, "text/css")
    return None


def _static(handler, path, world, _delay):
    if path == "/health":
        return _text("ok\n", ctype="text/plain", route="fast")
    if path == "/robots.txt":
        return _text(content.render_robots(), ctype="text/plain", route="fast")
    if path == "/sitemap.xml":
        return _text(
            content.render_sitemap(world), ctype="application/xml", route="fast"
        )
    if path == "/favicon.ico":
        data = assets.render_favicon()
        return _maybe_304(handler, path, _bytes(data, "image/x-icon"))
    if path == "/.well-known/security.txt":
        return _text(assets.render_security_txt(), ctype="text/plain", route="fast")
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
            handler, path, _bytes(assets.render_css().encode(), "text/css")
        )
    if path == "/static/js/app.js":
        return _maybe_304(
            handler,
            path,
            _bytes(
                assets.render_app_js(world).encode(),
                "application/javascript",
                route="static",
            ),
        )
    if path == "/static/img/logo.svg":
        return _maybe_304(
            handler, path, _bytes(assets.render_logo_svg().encode(), "image/svg+xml")
        )

    return None


def _service_status(handler, path, _world, _delay):
    if path == "/status":
        return _text(assets.render_status(), ctype="application/json", route="json")
    if path == "/reports":
        return _bytes(
            nginx.error_page(503, "Service Temporarily Unavailable"),
            "text/html",
            503,
            headers=[("Retry-After", "120")],
        )

    # ---- redirect lures -----------------------------------------------------
    if path in ("/console", "/console/", "/old-console"):
        return _redirect(handler, 301, "/old-console/")
    if path == "/old-console/":
        return _redirect(handler, 302, "/admin/")
    if path in ("/sso/", "/sso"):
        return _redirect(handler, 302, "/")

    if path == "/.gitignore":
        return _text(
            ".env\nnode_modules/\n__pycache__/\n*.sqlite3\nexports/\n"
            "static/models/\n# see OS-199\n",
            ctype="text/plain",
            route="fast",
        )
    if path in ("/humans.txt", "/security.txt"):
        return _text(assets.render_security_txt(), ctype="text/plain", route="fast")
    if path == "/.well-known/change-password":
        return _redirect(handler, 302, "/login")
    if path == "/login/":
        return _redirect(handler, 301, "/login")
    return None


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
        f"Bearer tokens from vault.{persona.SLUG}.internal are required.</p>"
    ),
}


def _discovery(handler, path, _world, _delay):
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
        return _bytes(
            b"Unauthorized\n",
            code=401,
            ctype="text/plain",
            headers=[("WWW-Authenticate", 'Basic realm="pprof"')],
            route="fast",
        )
    if path in _DISCOVERY_FORBIDDEN:
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    return None


def _api_docs(handler, path, world, html_delay):
    if path in ("/swagger.json", "/api/swagger.json", "/api/v1/openapi.json"):
        return _text(
            assets.render_openapi(world), ctype="application/json", route="json"
        )
    if path in _DISCOVERY_ALIASES:
        page = content._page("API", _DOC_PAGES[_DISCOVERY_ALIASES[path]], crumb=path)
        return _text(page, drip_ms=html_delay)
    if path == "/graphql":
        if handler.command == "POST":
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
    return None


def _backups(handler, path, world, cfg):
    html_delay = cfg["drip_ms"]
    if path in ("/backups/", "/backups"):
        if path == "/backups":
            return _redirect(handler, 301, "/backups/")
        listing = content.backup_listing(world)
        body = nginx.autoindex("/backups/", listing)
        return _text(body.decode("utf-8", "replace"), route="html", drip_ms=html_delay)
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
                return _text(content.backup_readme(), ctype="text/plain", route="fast")
    return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
