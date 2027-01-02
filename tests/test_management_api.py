"""Real TLS requests against an isolated management port."""

import base64
import contextlib
import http.client
import io
import json
import secrets
import socket
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from artexpit import activity, business, generate
from management import api, runtime


class ManagementAPI(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "operator"
        self.feed = root / "feed"
        self.feed.mkdir()
        self.static = root / "assets"
        self.static.mkdir()
        self.enterContext(patch.object(api, "ASSETS", self.static))
        self.clock = self.enterContext(
            patch("management.access.now", return_value=1800000000)
        )
        runtime.initialise(self.home)
        self.ready = runtime.prepare(self.home)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_verify_locations(cafile=str(self.home / "secrets/local.pem"))
        self.httpd = self.enterContext(api.Server(self.ready, 0, self.feed))
        thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}
        )
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_port
        self.origin = f"https://127.0.0.1:{self.port}"
        self.secret = secrets.token_urlsafe(20)

    def request(self, path, body=b"{}", method="POST", headers=None):
        conn = http.client.HTTPSConnection(
            "127.0.0.1", self.port, context=self.context, timeout=3
        )
        with contextlib.closing(conn):
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            self.headers = response.headers
            data = response.read()
            self.assertEqual(self.headers["Cache-Control"], "no-store")
            self.assertNotIn("Access-Control-Allow-Origin", self.headers)
            self.assertNotIn("Set-Cookie", self.headers)
            self.assertIn(
                "frame-ancestors 'none'", self.headers["Content-Security-Policy"]
            )
            return response.status, data

    def post(self, action, token="", status=200, **fields):
        headers = self.base()
        if token:
            headers["Authorization"] = "Bearer " + token
        code, raw = self.request(
            "/api/v1/" + action, json.dumps(fields).encode(), headers=headers
        )
        self.assertEqual(code, status, action)
        return json.loads(raw)

    def base(self):
        return {
            "Origin": self.origin,
            "X-Loopwell": "1",
            "Content-Type": "application/json",
        }

    def enrol(self, name, code):
        pending = self.post("enrol", name=name, password=self.secret, code=code)
        return self.post("confirm", ticket=pending["ticket"], otp=self.otp(pending))

    def otp(self, pending):
        return (
            TOTP(base64.b32decode(pending["seed"]), 6, hashes.SHA256(), 30)
            .generate(self.clock.return_value)
            .decode()
        )

    def owner(self):
        return self.enrol("owner", self.httpd.service.bootstrap())["token"]

    def test_unauthenticated_denial_for_every_protected_action(self):
        for action in api.access.ACTIONS - api.access.PUBLIC:
            with self.subTest(action=action):
                self.post(action, status=401)

    def test_personal_endpoints_for_every_role(self):
        owner = self.owner()
        for role in ("viewer", "analyst", "admin"):
            with self.subTest(role=role):
                code = self.post("invite", owner, name=role, role=role)["code"]
                session = self.enrol(role, code)
                token = session["token"]
                self.post("trends", token, status=403 if role == "viewer" else 200)
                self.post("current", token)
                self.post("me", token)
                pending = self.post("factor", token)
                changed = self.post(
                    "confirm", token, ticket=pending["ticket"], otp=self.otp(pending)
                )
                new = secrets.token_urlsafe(18)
                self.post("password", changed["token"], password=new)
                self.clock.return_value += 30
                signed = self.post(
                    "login", name=role, password=new, otp=self.otp(pending)
                )
                sid = self.post("sessions", signed["token"])["sessions"][0]["id"]
                self.post("revoke", signed["token"], session=sid)
                self.post("me", signed["token"], status=401)
                claim = self.post(
                    "recover", name=role, password=new, code=changed["codes"][0]
                )
                restored = self.post(
                    "confirm", ticket=claim["ticket"], otp=self.otp(claim)
                )
                self.post("logout", restored["token"])

    def test_untrusted_tls_and_plaintext(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with self.assertRaises(ssl.SSLError):
            self.post("me", status=401)
        with socket.create_connection(self.httpd.server_address, timeout=2) as client:
            client.sendall(b"GET / HTTP/1.1\r\n\r\n")
            with contextlib.suppress(ConnectionResetError):
                self.assertFalse(client.recv(20).startswith(b"HTTP"))

    def test_headers_and_framing(self):
        path = "/api/v1/me"
        for key, value in (
            ("Host", "host.invalid"),
            ("Origin", "null"),
            ("Origin", "http://127.0.0.1:18010"),
            ("Sec-Fetch-Site", "cross-site"),
            ("Cookie", "os_session=simulated"),
            ("X-Loopwell", ""),
            ("Content-Type", "text/plain"),
            ("Transfer-Encoding", "chunked"),
            ("Content-Length", "-1"),
            ("Content-Length", "65536"),
        ):
            with self.subTest(key=key):
                code, _ = self.request(path, headers={**self.base(), key: value})
                self.assertIn(code, (400, 403, 413, 415))
        for body in (b"[]", b"{}", b'{"x":1,"x":2}', b"NaN", b"{", b"[" * 1400):
            status, _ = self.request(path, body, headers=self.base())
            self.assertEqual(status, 401 if body == b"{}" else 400)
        for method in ("OPTIONS", "PUT", "DELETE", "HEAD"):
            self.assertEqual(self.request(path, method=method)[0], 405)
        self.assertEqual(self.request(path, method="GET")[0], 404)
        self.post("bootstrap", status=404)
        self.post("me", "osprey-token", status=401)

    def test_all_role_gates_and_aggregate_separation(self):
        owner = self.owner()
        counters = activity.Counters()
        counters.add(200, 32)
        counters.add(404, 0)
        counters.publish(self.feed, SimpleNamespace(failed=False))
        for role in ("analyst", "viewer"):
            code = self.post("invite", owner, name=role, role=role)["code"]
            token = self.enrol(role, code)["token"]
            self.assertEqual(self.post("me", token)["role"], role)
            self.assertEqual(len(self.post("sessions", token)["sessions"]), 1)
            current = self.post("current", token)
            self.assertEqual(current["requests"], 2)
            self.assertEqual(current["bytes"], 32)
            self.assertNotIn("rows", current)
            for action in (
                "accounts",
                "user_sessions",
                "audit",
                "role",
                "disable",
                "invite",
                "settings",
                "preview",
                "business_choices",
                "business_preview",
            ):
                self.post(action, token, status=403)
            if role == "viewer":
                self.post("trends", token, status=403)
            else:
                self.assertEqual(
                    sum(row[3] for row in self.post("trends", token)["rows"]), 1
                )
        self.assertEqual(len(self.post("accounts", owner)["accounts"]), 3)
        session = self.post("user_sessions", owner, account=3)["sessions"][0]["id"]
        self.post("revoke", owner, session=session)
        self.post("me", token, status=401)
        self.post("role", owner, account=2, role="viewer")
        self.post("disable", owner, account=3)
        self.assertTrue(self.post("audit", owner)["history"])
        self.post("logout", owner)
        self.post("me", owner, status=401)

    def test_business_preview_matches_offline_generator(self):
        owner = self.owner()
        catalog = self.post("business_choices", owner)
        for key, values in business.choices().items():
            self.assertEqual(set(catalog[key]), set(values))
        self.assertIn("12", catalog["size"]["small"])
        self.assertIn("6", catalog["complexity"]["busy"])
        for config in (
            {},
            {"industry": "wholesale", "size": "small", "complexity": "busy"},
        ):
            result = self.post("business_preview", owner, config=config)
            definition = business.validate(result["definition"])
            self.assertEqual(result, generate.preview(definition))
            for key, value in config.items():
                self.assertEqual(value, result["definition"][key])
        for invalid in (
            {"path": "/tmp"},
            {"industry": ["freight"]},
            {"version": 1},
            {"size": "unknown"},
            {"complexity": 4},
            [],
            None,
        ):
            self.post("business_preview", owner, status=400, config=invalid)
        self.post("business_preview", owner, status=400)
        self.post("business_choices", owner, status=400, config={})

    def test_data_states_and_configuration(self):
        owner = self.owner()
        self.assertEqual(self.post("current", owner), {"state": "missing"})
        self.assertEqual(self.post("settings", owner)["console_port"], self.port)
        self.assertEqual(
            self.post("preview", owner, config={"version": 1})["simulator_port"], 18010
        )
        self.post("preview", owner, status=400, config={"version": 1, "path": "/tmp"})
        (self.feed / "activity.bin").write_bytes(b"spoof")
        self.assertEqual(self.post("current", owner), {"state": "invalid"})
        counters = activity.Counters()
        counters.publish(self.feed, SimpleNamespace(failed=True))
        self.assertEqual(self.post("current", owner)["state"], "failed")
        with patch("artexpit.activity.now", return_value=activity.now() + 35):
            self.assertEqual(self.post("current", owner)["state"], "stale")

    def test_mfa_rotation_and_recovery(self):
        owner = self.owner()
        pending = self.post("factor", owner)
        changed = self.post(
            "confirm", owner, otp=self.otp(pending), ticket=pending["ticket"]
        )
        self.post("me", owner, status=401)
        other = secrets.token_urlsafe(18)
        self.post("password", changed["token"], password=other)
        self.clock.return_value += 30
        authenticated = self.post(
            "login", name="owner", password=other, otp=self.otp(pending)
        )
        claim = self.post(
            "recover", name="owner", password=other, code=changed["codes"][0]
        )
        self.post("me", authenticated["token"], status=401)
        token = self.post("confirm", otp=self.otp(claim), ticket=claim["ticket"])[
            "token"
        ]
        self.clock.return_value += 901
        self.post("me", token, status=401)

    def test_no_credential_logging_and_limits(self):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            for _ in range(8):
                result = self.post(
                    "login",
                    status=403,
                    name="visitor",
                    password=self.secret,
                    otp="012345",
                )
                self.assertNotIn(self.secret, json.dumps(result))
            self.post(
                "login", status=429, name="visitor", password=self.secret, otp="012345"
            )
        self.assertNotIn(self.secret, errors.getvalue())
        with patch.object(api, "MAX_REQUESTS", 1):
            self.post("me", status=429)

    def test_launch_from_validated_config(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        path = self.home.parent / "console-settings.json"
        path.write_text(json.dumps(dict(version=1, console_port=port)))
        args = ["--directory", str(self.home), "--config", str(path)]
        with patch.object(
            api.Server, "serve_forever", side_effect=KeyboardInterrupt
        ), contextlib.redirect_stdout(io.StringIO()) as out:
            api.main(args)
        self.assertIn(f"https://127.0.0.1:{port}", out.getvalue())
        path.write_text('{"version":9}')
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            api.main(args)

    def test_unavailable_and_expired_limits(self):
        self.httpd.feed = None
        owner = self.owner()
        self.assertEqual(self.post("current", owner), {"state": "missing"})
        with patch.object(
            self.httpd.service, "call", side_effect=OSError("private path")
        ):
            self.assertNotIn("private", str(self.post("me", owner, status=503)))
        self.httpd.window.appendleft(-100)
        self.assertIn("role", self.post("me", owner))
        self.assertNotIn(-100, self.httpd.window)
        code, _ = self.request(
            "/api/v1/me", headers={**self.base(), "Authorization": "Basic wrong"}
        )
        self.assertEqual(code, 401)

    def test_deadline_preserves_worker_tls_state(self):
        class Transport(socket.socket):
            def shutdown(self, _how):
                raise AssertionError("only the TLS worker may change wrapper state")

        with Transport() as sock:
            api._expire(sock)

    def test_deadline_and_capacity(self):
        with contextlib.ExitStack() as exits:
            a, b = socket.socketpair()
            exits.callback(a.close)
            exits.callback(b.close)
            api._expire(a)
            self.assertEqual(b.recv(1), b"")
            a.close()
            api._expire(a)
        with patch.object(
            self.httpd.slots, "acquire", return_value=False
        ), patch.object(self.httpd, "shutdown_request") as shut:
            self.httpd.process_request(None, None)
            shut.assert_called_once_with(None)

    def test_static_allowlist(self):
        (self.static / "index.html").write_bytes(b"fixture")
        (self.static / "assets").mkdir()
        (self.static / "assets/test.js").write_bytes(b"asset")
        (self.static / "assets/other.js").symlink_to(self.home / "secrets/seed.key")
        for path in (
            "/../operator/secrets/seed.key",
            "/secrets/seed.key",
            "/assets/other.js",
            "/assets/../index.html",
            "/assets/test.js?x=1",
        ):
            self.assertEqual(self.request(path, method="GET")[0], 404)
        self.assertEqual(self.request("/", method="GET"), (200, b"fixture"))
        self.assertEqual(self.request("/assets/test.js", method="GET"), (200, b"asset"))
