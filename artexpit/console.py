"""Render authenticated console pages after access and form checks."""

import secrets

from . import applications, content, nginx, persona
from .responses import Response, _bytes, _redirect, _text


def render(request) -> Response:
    handler, path, query, world = (
        request.handler,
        request.path,
        request.query,
        request.world,
    )
    html_delay = request.cfg["drip_ms"]
    if path in ("/admin", "/admin/"):
        return _text(content.render_dashboard(world), drip_ms=html_delay)
    resource = path.removeprefix("/admin/").partition("/")[0]
    if resource in ("users", "user"):
        return _users(request)
    if resource in content.World.resources or resource in applications.APPS:
        return _records(request, resource)
    if path == "/admin/audit":
        return _audit(query, world, html_delay)
    if path == "/admin/tools/export-bridge":
        return _text(content.render_export_bridge(world), drip_ms=html_delay)
    if path == "/admin/backup-keys/":
        return _bytes(nginx.error_page(403, "Forbidden"), "text/html", 403)
    return _settings(handler, path, world, html_delay)


def _records(request, resource):
    key = request.path.removeprefix("/admin/").partition("/")[2]
    if resource in applications.APPS:
        page = (
            applications.render(resource, key, request.query, request.world)
            if persona.BUSINESS
            else None
        )
    else:
        page = content.render_records(
            request.world,
            resource,
            key.rstrip("/"),
            (request.query.get("cursor") or [""])[0],
        )
    if page is None:
        return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)
    response = _text(page, drip_ms=request.cfg["drip_ms"])
    if resource in applications.APPS:
        response.headers.append(("Cache-Control", "no-store"))
    return response


def _user_detail(path, world, html_delay):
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


def _users(request):
    handler, path, query, world = (
        request.handler,
        request.path,
        request.query,
        request.world,
    )
    html_delay = request.cfg["drip_ms"]
    if path in ("/admin/user", "/admin/user/"):
        uid = (query.get("id") or query.get("user") or [""])[0]
        if content.user_for(uid, world):
            return _redirect(handler, 302, f"/admin/users/{uid}")
        return _redirect(handler, 302, "/admin/users/")
    if path in ("/admin/users", "/admin/users/"):
        return _directory(query, world, html_delay)
    if path.startswith("/admin/users/"):
        return _user_detail(path, world, html_delay)
    return _bytes(nginx.error_page(404, "Not Found"), "text/html", 404)


def _directory(query, world, html_delay):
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
    return _text(content.render_user_directory(world, page_no, q), drip_ms=html_delay)


def _audit(query, world, html_delay):
    filt = (query.get("filter") or query.get("q") or [""])[0]
    if "'" in filt or '"' in filt:
        # fake-vuln SQLi bait: looks like an unsanitised debug trace, no bypass
        return _text(content.render_sql_error(filt), route="html", drip_ms=html_delay)
    return _text(content.render_audit(world, filt), drip_ms=html_delay)


def _settings(handler, path, world, html_delay):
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
