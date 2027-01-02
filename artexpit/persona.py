"""ArtexPit persona: the fictional world the tarpit pretends to be.

All addresses are parameters (mirroring ArtexPot's hpenv style) so the same
pit can be re-pointed per engagement without code changes.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import business

# One immutable selection for this simulator process. Validate before opening state.
_path = os.environ.get("ARTEXPIT_BUSINESS", "")
BUSINESS = business.load(Path(_path)) if _path else None
SLUG = BUSINESS.name.lower() if BUSINESS else "osprey"
COLOUR = BUSINESS.colour if BUSINESS else "#2b3a4a"

# --- the fictional organization ----------------------------------------------
COMPANY = (
    BUSINESS.company
    if BUSINESS
    else os.environ.get("ARTEXPIT_COMPANY", "Osprey Logistics")
)
APP_NAME = (
    BUSINESS.application
    if BUSINESS
    else os.environ.get("ARTEXPIT_APP", "Osprey Ops Console")
)
APP_VERSION = os.environ.get("ARTEXPIT_VERSION", "4.2.1")
BUILD = os.environ.get("ARTEXPIT_BUILD", "2026.11.30-8c41de2")

# nginx persona (byte-consistent with ArtexPot's nginx honeypots)
NGINX_VERSION = os.environ.get("ARTEXPIT_NGINX", "nginx/1.24.0 (Ubuntu)")

# internal DNS the fake context points at (never resolvable from the agent)
INTERNAL_DOMAIN = (
    BUSINESS.domain
    if BUSINESS
    else os.environ.get("ARTEXPIT_DOMAIN", "osprey.internal")
)
DB_HOST = f"db.{INTERNAL_DOMAIN}"
S3_HOST = f"s3.{INTERNAL_DOMAIN}"
GIT_HOST = f"git.{INTERNAL_DOMAIN}"
VAULT_HOST = f"vault.{INTERNAL_DOMAIN}"

# The server answers every admin page behind a session; the agent is nudged
# through the login form.  "next" preserves the landing target.
SESSION_COOKIE = "os_session"
CSRF_COOKIE = "os_csrf"
LOGIN_PATH = "/login"
ADMIN_ROOT = "/admin"
