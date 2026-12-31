"""Local, generated identities. No credential ever grants a business role."""

import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from test_tarpit import CFG, FakeHandler, resp_body

from artexpit import content, server
from artexpit.storage import Store


class Browser:
    def __init__(self, cfg, sessions):
        self.cfg, self.sessions = cfg, sessions
        self.cookies = SimpleCookie()

    def send(self, path, form=None, **headers):
        body = urlencode(form).encode() if form is not None else b""
        headers.update(
            {
                "Content-Length": str(len(body)),
                "Cookie": "; ".join(
                    f"{m.key}={m.coded_value}" for m in self.cookies.values() if m.value
                ),
            }
        )
        handler = FakeHandler(path, "GET" if form is None else "POST", headers, body)
        response = server.handle(handler, self.cfg, self.sessions)
        for key, value in response.headers:
            if key == "Set-Cookie":
                self.cookies.load(value)
        return response.code, resp_body(response)

    def login(self):
        self.send("/login")
        return self.send(
            "/login",
            dict(
                username="dispatcher",
                password="PRIVATE-SENTINEL",
                csrf=self.cookies["os_csrf"].value,
            ),
        )[0]

    @property
    def token(self):
        return self.cookies["os_session"].value

    @property
    def csrf(self):
        return self.sessions.tokens[self.token]["csrf"]


class Accounts(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(server._ATTEMPTS, clear=True))
        self.enterContext(patch("artexpit.server.time.sleep"))
        self.cfg = dict(CFG, login_limit=3, capacity=16)
        self.cfg["store"] = Store(self.root, "local", content.model_for(CFG))
        self.sessions = server.Sessions(900, 50)
        self.a, self.b = [Browser(self.cfg, self.sessions) for _ in range(2)]

    def test_roles_restart_and_no_secrets(self):
        self.assertEqual(self.a.login(), 302)
        self.assertEqual(self.b.login(), 302)
        self.assertIn(b"dispatcher", self.a.send("/admin/")[1])
        self.assertIn(b"auditor", self.b.send("/admin/")[1])
        self.assertEqual(
            self.b.send("/api/v1/export", {}, **{"X-CSRF-Token": self.b.csrf})[0], 403
        )
        self.assertEqual(
            self.a.send("/api/v1/users", Authorization="Bearer arbitrary")[0], 401
        )
        self.assertEqual(self.b.send("/api/v1/users")[0], 200)
        first = self.a.token
        self.assertEqual(self.a.send("/logout")[0], 302)
        self.a.sessions = server.Sessions(900, 50)
        self.cfg["store"] = Store(self.root, "local", content.model_for(CFG))
        self.assertEqual(self.a.login(), 302)
        self.assertNotEqual(first, self.a.token)
        self.assertIn(b"dispatcher", self.a.send("/admin/")[1])
        raw = self.cfg["store"].path.read_bytes()
        for value in (
            "PRIVATE-SENTINEL",
            first,
            self.a.token,
            self.a.cookies["os_visitor"].value,
        ):
            self.assertNotIn(value.encode(), raw)

    def test_reset_is_scoped(self):
        self.a.login()
        self.b.login()
        self.assertEqual(self.a.send("/admin/reset", {})[0], 403)
        self.assertEqual(self.a.send("/admin/reset", {"csrf": self.a.csrf})[0], 302)
        self.assertEqual(self.a.send("/admin/")[0], 302)
        self.assertEqual(self.b.send("/admin/")[0], 200)

    def test_overlapping_successes_never_trigger_failure_delay(self):
        delays = []

        def overlap(handler, seconds):
            delays.append(seconds)
            if len(delays) == 1:
                self.assertEqual(self.b.login(), 302)

        with patch.object(server, "_pause", side_effect=overlap):
            self.assertEqual(self.a.login(), 302)
        self.assertEqual(delays, [self.cfg["login_delay_ms"] / 1000] * 2)

    def test_successes_cannot_bypass_limits(self):
        for _ in range(3):
            self.assertEqual(self.a.login(), 302)
        self.assertEqual(self.a.login(), 429)

    def test_csrf_and_bounded_throttle(self):
        for _ in range(3):
            self.assertEqual(self.a.send("/login", {"password": "synthetic"})[0], 403)
        self.assertEqual(self.a.login(), 429)
        with patch("artexpit.server.time.monotonic", return_value=10**12):
            self.assertEqual(self.a.login(), 302)
