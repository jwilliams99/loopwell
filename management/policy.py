"""Single operator permission and request policy for local and network clients."""

import re

ROLES = ("admin", "analyst", "viewer")
PUBLIC = {"login", "enrol", "confirm", "recover"}
PERSONAL = {"me", "current", "sessions", "logout", "password", "factor", "revoke"}
ADMIN = {
    "settings",
    "preview",
    "business_choices",
    "business_preview",
    "user_sessions",
    "invite",
    "accounts",
    "role",
    "disable",
    "audit",
}
FRESH = {"invite", "role", "disable", "password", "factor", "revoke"}
FIELDS = {
    "preview": {"config"},
    "business_preview": {"config"},
    "login": {"name", "password", "otp"},
    "enrol": {"name", "password", "code"},
    "confirm": {"ticket", "otp"},
    "recover": {"name", "password", "code"},
    "invite": {"name", "role"},
    "role": {"account", "role"},
    "disable": {"account"},
    "user_sessions": {"account"},
    "password": {"password"},
    "revoke": {"session"},
}


class Denied(Exception):
    def __init__(self):
        super().__init__("access denied")


class Unauthenticated(Denied):
    pass


class Limited(Denied):
    pass


class Invalid(ValueError):
    pass


def permissions(role):
    if role not in ROLES:
        raise Denied()
    result = set(PERSONAL)
    if role in ("analyst", "admin"):
        result.add("trends")
    if role == "admin":
        result.update(ADMIN)
    return sorted(result)


def _valid(key, value):
    if key == "config":
        return isinstance(value, dict)
    if key in ("account", "session"):
        return type(value) is int and 0 < value < 2**53
    if not isinstance(value, str) or not 1 <= len(value) <= 256:
        return False
    if key == "role":
        return value in ROLES
    if key == "name":
        return bool(re.fullmatch("[a-z][a-z0-9_-]{2,47}", value))
    return not any(0xD800 <= ord(c) <= 0xDFFF for c in value)


def validate(action, fields):
    if not isinstance(fields, dict) or fields.keys() != FIELDS.get(action, set()):
        raise Invalid("unexpected fields")
    if not all(_valid(k, v) for k, v in fields.items()):
        raise Invalid("invalid fields")
    if action in ("enrol", "password") and len(fields["password"]) < 15:
        raise Invalid("choose a password of at least 15 characters")
