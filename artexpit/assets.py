"""Deterministic public resources and the API description for Osprey."""

import json

from . import persona
from .world import World, rng_for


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
        f"window.{persona.SLUG.upper()}={{version:'{persona.APP_VERSION}',build:'{persona.BUILD}',"
        f"statusEndpoint:'/status',apiBase:'/api/v1'}};"
    )
    return "".join(parts)


def render_logo_svg() -> str:
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' width='84' height='84'>"
        f"<rect width='84' height='84' rx='12' fill='{persona.COLOUR}'/>"
        "<path d='M14 56 L42 22 L70 56 L58 56 L42 36 L26 56 Z' fill='#e8edf2'/>"
        "<circle cx='42' cy='64' r='6' fill='#e8edf2'/></svg>"
    )


def render_favicon() -> bytes:
    """Deterministic 16x16 ICO (BMP payload), stdlib-built."""
    rng = rng_for("/favicon.ico", "fav")
    background = bytes.fromhex(persona.COLOUR[1:])
    px = bytearray()
    for y in range(15, -1, -1):  # BMP rows are bottom-up
        for x in range(16):
            # a crude "O" glyph on a dark disc
            d2 = (x - 8) ** 2 + (y - 8) ** 2
            ring = 20 <= d2 <= 42
            c = (232, 237, 242) if ring else tuple(background)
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
