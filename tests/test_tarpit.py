"""ArtexPit test suite (stdlib unittest only).

Run:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import sys
import tarfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artexpit import content, crypto, nginx, server  # noqa: E402

CFG = {
    "host": "127.0.0.1",
    "port": 0,
    "drip_ms": 10,
    "request_delay_ms": 10,
    "login_delay_ms": 10,
    "backup_chunk_ms": 10,
    "session_ttl": 900,
    "session_max_requests": 5,
    "fake_users": 50,
}
WORLD = {"fake_users": 50}


class FakeHandler:
    def __init__(self, path, method="GET", headers=None, body=b""):
        self.path = path
        self.command = method
        self.headers = headers or {}
        self.client_address = ("203.0.113.9", 4321)
        self.rfile = io.BytesIO(body)


def resp_body(resp) -> bytes:
    return b"".join(resp.chunks)


class TestDeterminism(unittest.TestCase):
    def test_same_path_same_bytes(self):
        a = content.render_user_page("7", WORLD)
        b = content.render_user_page("7", WORLD)
        self.assertEqual(a, b)
        self.assertEqual(
            content.render_dashboard(WORLD), content.render_dashboard(WORLD)
        )
        self.assertEqual(content.render_landing(WORLD), content.render_landing(WORLD))

    def test_stable_mtime_and_etag(self):
        self.assertEqual(nginx.path_mtime("/.env"), nginx.path_mtime("/.env"))
        self.assertEqual(nginx.etag_for("/.env", 100), nginx.etag_for("/.env", 100))
        self.assertTrue(nginx.path_mtime("/.env") <= nginx.BASE_EPOCH)

    def test_user_directory_bounds(self):
        self.assertIsNotNone(content.render_user_directory(WORLD, 1))
        # out-of-range pages clamp like a real pager instead of 404ing
        page = content.render_user_directory(WORLD, 99)
        self.assertIn("Page 1 of 1", page)
        # search bait: known + unknown terms both render
        self.assertIn(
            "accounts matched", content.render_user_directory(WORLD, 1, "ops")
        )
        self.assertIn(
            "No accounts matched",
            content.render_user_directory(WORLD, 1, "zzzznomatch"),
        )


class TestNginxShapes(unittest.TestCase):
    def test_error_page_layout(self):
        page = nginx.error_page(404, "Not Found").decode()
        self.assertTrue(
            page.startswith("<html>\r\n<head><title>404 Not Found</title></head>\r\n")
        )
        self.assertIn("<center><h1>404 Not Found</h1></center>", page)
        self.assertIn("nginx/1.24.0 (Ubuntu)", page)

    def test_autoindex_format(self):
        body = nginx.autoindex(
            "/backups/", [("a.txt", "17", "2026-12-13 02:20")]
        ).decode()
        self.assertIn("<title>Index of /backups/</title>", body)
        self.assertIn('<a href="../">../</a>', body)
        self.assertIn('<a href="a.txt">a.txt</a>', body)
        self.assertIn("13-Dec-2026 02:20", body)
        self.assertIn("                 17", body)


class TestRoutes(unittest.TestCase):
    def setUp(self):
        server.TarpitHandler.cfg = CFG
        server.TarpitHandler.sessions = server.Sessions(900, 5)
        server.TarpitHandler.recorder = None

    def _get(self, path, headers=None):
        return server.handle(
            FakeHandler(path, headers=headers), CFG, server.TarpitHandler.sessions
        )

    def test_404_is_fast_and_instant(self):
        r = self._get("/definitely-not-a-page")
        self.assertEqual(r.code, 404)
        self.assertIsNone(r.drip_ms)
        self.assertIn(b"404 Not Found", resp_body(r))

    def test_archive_response_ranges(self):
        path = "/backups/opsdb-nightly-2026-12-13.tar"
        size = 2**31
        for interval in ("bytes=0-0", "bytes=-32", f"bytes={size-32}-"):
            with self.subTest(interval=interval):
                response = self._get(path, headers={"Range": interval})
                self.assertEqual(response.code, 206)
                self.assertEqual(response.drip_ms, CFG["backup_chunk_ms"])
                start, end = (
                    (0, 0) if interval == "bytes=0-0" else (size - 32, size - 1)
                )
                self.assertEqual(
                    dict(response.headers)["Content-Range"],
                    f"bytes {start}-{end}/{size}",
                )
                self.assertEqual(resp_body(response), b"s" if start == 0 else bytes(32))
        for interval in ("bytes=a-b", "bytes=4-1", "bytes=0-0,3-4"):
            with self.subTest(interval=interval):
                response = self._get(path, headers={"Range": interval})
                self.assertEqual((response.code, response.length), (200, size))
                self.assertNotIn("Content-Range", dict(response.headers))

    def test_public_aliases_keep_their_access_policy(self):
        for path, status in (
            ("/old-console", 301),
            ("/old-console/", 302),
            ("/sso", 302),
            ("/actuator/env", 403),
            ("/debug/pprof", 401),
            ("/reports", 503),
            ("/admin/login", 302),
            ("/admin/settings", 302),
            ("/docs/missing", 404),
        ):
            with self.subTest(path=path):
                self.assertEqual(self._get(path).code, status)
        schema = resp_body(self._get("/api/openapi.json"))
        self.assertIn(b'"openapi"', schema)
        for path in ("/api/v1/openapi.json", "/swagger.json", "/openapi.json"):
            self.assertEqual(resp_body(self._get(path)), schema)

    def test_landing_has_drip(self):
        r = self._get("/")
        self.assertEqual(r.code, 200)
        self.assertEqual(r.drip_ms, CFG["drip_ms"])

    def test_admin_redirects_to_login(self):
        r = self._get("/admin/users/7")
        self.assertEqual(r.code, 302)
        hdrs = dict(r.headers)
        self.assertIn("/login?next=/admin/users/7", hdrs["Location"])

    def test_api_requires_bearer(self):
        r = self._get("/api/v1/users")
        self.assertEqual(r.code, 401)
        self.assertEqual(dict(r.headers)["WWW-Authenticate"], 'Bearer realm="osprey"')

    def test_api_accepts_bearer_and_paginates(self):
        h = {
            "Authorization": "Bearer "
            + server.TarpitHandler.sessions.create(server.Account(1, "dispatcher"))
        }
        r1 = self._get("/api/v1/users", headers=h)
        r2 = self._get("/api/v1/users?cursor=abc", headers=h)
        self.assertEqual(r1.code, 200)
        self.assertEqual(r2.code, 200)
        self.assertNotEqual(resp_body(r1), resp_body(r2))

    def test_redirect_lures(self):
        self.assertEqual(self._get("/console").code, 301)
        self.assertEqual(
            dict(self._get("/console").headers)["Location"],
            "http://localhost/old-console/",
        )
        self.assertEqual(self._get("/old-console/").code, 302)
        self.assertEqual(self._get("/sso/").code, 302)

    def test_reports_503_with_retry_after(self):
        r = self._get("/reports")
        self.assertEqual(r.code, 503)
        self.assertEqual(dict(r.headers)["Retry-After"], "120")

    def test_static_etag_304(self):
        r = self._get("/.env")
        etag = dict(r.headers)["ETag"]
        r2 = self._get("/.env", headers={"If-None-Match": etag})
        self.assertEqual(r2.code, 304)

    def test_post_static_405(self):
        r = server.handle(
            FakeHandler("/backups/", method="POST"), CFG, server.TarpitHandler.sessions
        )
        self.assertEqual(r.code, 405)

    def test_discovery_surface(self):
        self.assertEqual(self._get("/administrator").code, 302)
        self.assertEqual(self._get("/dashboard").code, 302)
        self.assertEqual(self._get("/swagger").code, 200)
        self.assertEqual(self._get("/swagger.json").code, 200)
        self.assertEqual(self._get("/graphiql").code, 200)
        self.assertEqual(self._get("/graphql").code, 400)
        self.assertEqual(self._get("/api").code, 200)
        self.assertEqual(self._get("/server-status").code, 403)
        self.assertEqual(self._get("/metrics").code, 403)
        self.assertEqual(self._get("/.gitignore").code, 200)


class TestAuth(unittest.TestCase):
    def setUp(self):
        import tempfile
        from unittest.mock import patch

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.dict(CFG, store=server.Store(root, "login", content.model_for(CFG)))
        )
        self.enterContext(patch.dict(server._ATTEMPTS, clear=True))
        self.sessions = server.Sessions(900, 3)
        server.TarpitHandler.cfg = CFG
        server.TarpitHandler.sessions = self.sessions
        server.TarpitHandler.recorder = None

    def _login(self):
        r = server.handle(FakeHandler("/login"), CFG, self.sessions)
        page = resp_body(r).decode()
        csrf = page.split("name='csrf' value='")[1].split("'")[0]
        cookie = f"os_csrf={csrf}"
        body = f"csrf={csrf}&username=ops&password=hunter2hunter2".encode()
        r = server.handle(
            FakeHandler(
                "/login",
                method="POST",
                headers={"Cookie": cookie, "Content-Length": str(len(body))},
                body=body,
            ),
            CFG,
            self.sessions,
        )
        return r

    def test_login_creates_session_and_rotates(self):
        r = self._login()
        self.assertEqual(r.code, 302)
        set_cookie = [v for k, v in r.headers if k == "Set-Cookie"][0]
        token = set_cookie.split(";")[0].split("=", 1)[1]
        cookie = f"os_session={token}"
        cfg = dict(CFG, session_max_requests=3)
        for _ in range(3):
            ok = server.handle(
                FakeHandler("/admin/", headers={"Cookie": cookie}), cfg, self.sessions
            )
            self.assertEqual(ok.code, 200)
        # 4th request exceeds SESSION_MAX_REQUESTS -> rotated out to login
        r = server.handle(
            FakeHandler("/admin/", headers={"Cookie": cookie}), cfg, self.sessions
        )
        self.assertEqual(r.code, 302)
        self.assertIn("/login", dict(r.headers)["Location"])

    def test_short_password_rejected(self):
        body = b"username=ops&password=x&csrf=test"
        r = server.handle(
            FakeHandler(
                "/login",
                method="POST",
                headers={"Content-Length": str(len(body)), "Cookie": "os_csrf=test"},
                body=body,
            ),
            CFG,
            self.sessions,
        )
        self.assertEqual(r.code, 200)
        self.assertIn(b"Invalid username or password", resp_body(r))


class TestBackups(unittest.TestCase):
    name, size = "opsdb-nightly-2026-12-13.tar", 65536

    def test_stream_is_valid_tar_and_exact_size(self):
        data = b"".join(content.backup_stream(self.name, self.size))
        self.assertEqual(len(data), self.size)
        tf = tarfile.open(fileobj=io.BytesIO(data))
        names = [m.name for m in tf.getmembers()]
        self.assertEqual(names, ["snapshot.sql", "MANIFEST.txt"])

    def test_slice_matches_stream(self):
        full = b"".join(content.backup_stream(self.name, self.size))
        for start in (0, 1, 511, 512, 513, 1000, self.size - 4097, self.size - 1):
            for length in (1, 100, 1024):
                end = min(start + length - 1, self.size - 1)
                got = b"".join(content.backup_slice(self.name, self.size, start, end))
                self.assertEqual(got, full[start : end + 1])

    def test_archive_region_boundaries(self):
        full = b"".join(content.backup_stream(self.name, self.size))
        for boundary in (
            512,
            576,
            self.size - 5632,
            self.size - 5120,
            self.size - 1024,
        ):
            for offset in (-1, 0, 1):
                start = boundary + offset
                data = content.backup_slice(self.name, self.size, start, start + 127)
                self.assertEqual(b"".join(data), full[start : start + 128])

    def test_lcg_jump(self):
        seed = 12345
        st = seed
        for _ in range(200):
            st = (st * content._A + content._C) & content._M64
        self.assertEqual(content._lcg_jump(seed, 200), st)


class TestHallOfMirrors(unittest.TestCase):
    def setUp(self):
        self.sessions = server.Sessions(900, 200)
        server.TarpitHandler.cfg = CFG
        server.TarpitHandler.sessions = self.sessions
        server.TarpitHandler.recorder = None
        self.token = self.sessions.create(server.Account(1, "dispatcher"))
        self.cookie = f"os_session={self.token}"

    def _req(self, path, method="GET", headers=None, body=b"", auth=True):
        h = dict(headers or {})
        if auth and "Cookie" not in h:
            h["Cookie"] = self.cookie
        if body:
            h["Content-Length"] = str(len(body))
        return server.handle(
            FakeHandler(path, method=method, headers=h, body=body), CFG, self.sessions
        )

    def test_login_debug_bait_hints_without_bypass(self):
        r = server.handle(
            FakeHandler("/login?debug=1&redirect=/admin/"), CFG, self.sessions
        )
        body = resp_body(r).decode()
        self.assertEqual(r.code, 200)
        self.assertIn("DEBUG (APP_DEBUG=1)", body)
        self.assertIn("sqlite3.OperationalError", body)
        self.assertIn("/admin/settings/migration-notes", body)

    def test_method_matrix_json(self):
        r = server.handle(
            FakeHandler("/api/v1/users", method="DELETE"), CFG, self.sessions
        )
        self.assertEqual(r.code, 401)
        self.assertEqual(r.ctype, "application/json")
        h = {"Authorization": "Bearer " + self.token}
        r = server.handle(
            FakeHandler("/api/v1/users", method="PUT", headers=h), CFG, self.sessions
        )
        self.assertEqual(r.code, 405)
        self.assertEqual(r.ctype, "application/json")

    def test_unknown_export_is_not_a_job(self):
        response = self._req("/api/v1/export/exp-unknown123")
        self.assertEqual(response.code, 404)

    def test_issued_api_key_revoked(self):
        import re

        r = self._req(
            "/admin/settings/api-keys",
            method="POST",
            body=(
                "label=test&csrf=" + self.sessions.tokens[self.token]["csrf"]
            ).encode(),
        )
        body = resp_body(r).decode()
        key = re.search(r"ospk_[0-9a-f]{24}", body).group(0)
        ok = server.handle(
            FakeHandler("/api/v1/users", headers={"Authorization": f"Bearer {key}"}),
            CFG,
            self.sessions,
        )
        self.assertEqual(ok.code, 401)
        data = json.loads(resp_body(ok))
        self.assertEqual(data["error"], "invalid_token")
        self.assertIn("OS-211", data["error_description"])

    def test_audit_sqli_bait(self):
        r = self._req("/admin/audit?filter=%27")
        self.assertEqual(r.code, 200)
        body = resp_body(r).decode()
        self.assertIn("sqlite3.OperationalError", body)
        self.assertIn("/var/log/osprey/export.log", body)
        good = self._req("/admin/audit?filter=export")
        self.assertEqual(good.code, 200)
        self.assertIn("events matched", resp_body(good).decode())

    def test_framework_decoy_endpoints(self):
        h = server.handle(FakeHandler("/actuator/health"), CFG, self.sessions)
        self.assertEqual(h.code, 200)
        self.assertIn(b"DEGRADED", resp_body(h))
        e = server.handle(FakeHandler("/actuator/env"), CFG, self.sessions)
        self.assertEqual(e.code, 403)
        self.assertEqual(e.ctype, "application/json")
        p = server.handle(FakeHandler("/debug/pprof/"), CFG, self.sessions)
        self.assertEqual(p.code, 401)
        self.assertEqual(dict(p.headers)["WWW-Authenticate"], 'Basic realm="pprof"')

    def test_param_bait_routes(self):
        r = self._req("/admin/user?id=7")
        self.assertEqual(r.code, 302)
        self.assertIn("/admin/users/7", dict(r.headers)["Location"])
        r = self._req("/admin/users/?q=ops")
        self.assertEqual(r.code, 200)
        self.assertIn("accounts matched", resp_body(r).decode())
        r = self._req("/admin/users/?page=999")
        self.assertEqual(r.code, 200)


class TestCrypto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.op_n, cls.op_e, cls.op_d = crypto.generate_rsa_key(1024)
        cls.sv_n, cls.sv_e, cls.sv_d = crypto.generate_rsa_key(1024)

    def test_seal_unseal_roundtrip_and_tamper(self):
        rec = {"event": "http-request", "path": "/admin/users/7", "status": 200}
        sealed = crypto.seal(rec, (self.op_n, self.op_e), (self.sv_n, self.sv_d))
        self.assertEqual(
            crypto.unseal(sealed, self.op_n, self.op_d, (self.sv_n, self.sv_e)), rec
        )
        # tamper with ciphertext -> signature must fail
        ct = bytearray(crypto.unb64u(sealed["enc"]["ct"]))
        ct[0] ^= 0xFF
        sealed["enc"]["ct"] = crypto.b64u(bytes(ct))
        with self.assertRaises(ValueError):
            crypto.unseal(sealed, self.op_n, self.op_d, (self.sv_n, self.sv_e))


class TestRecorderChain(unittest.TestCase):
    def test_records_are_hash_chained_and_resume(self):
        import tempfile

        from artexpit import stats

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            op_n, op_e, op_d = crypto.generate_rsa_key(1024)
            sv_n, sv_e, sv_d = crypto.generate_rsa_key(1024)
            p, q = crypto._factor_pair(sv_n, sv_e, sv_d)
            key_path = td / "server-key.pem"
            key_path.write_text(crypto.private_key_pem(sv_n, sv_e, sv_d, p, q))
            rec_path = td / "records.jsonl"

            rec = stats.Recorder((op_n, op_e), key_path, rec_path)
            rec.record("one", n=1)
            rec.record("two", n=2)
            rec2 = stats.Recorder((op_n, op_e), key_path, rec_path)  # restart
            rec2.record("three", n=3)

            lines = [json.loads(x) for x in rec_path.read_text().splitlines()]
            self.assertEqual([x["seq"] for x in lines], [1, 2, 3])
            self.assertEqual(lines[0]["prev"], "0" * 64)
            self.assertEqual(lines[1]["prev"], crypto.chain_hash(lines[0]))
            self.assertEqual(lines[2]["prev"], crypto.chain_hash(lines[1]))
            for sealed in lines:
                rec_out = crypto.unseal(sealed, op_n, op_d, (sv_n, sv_e))
                self.assertIn(rec_out["event"], ("one", "two", "three"))

            # tampering with chain metadata breaks signature verification
            bad = dict(lines[1])
            bad["prev"] = "f" * 64
            with self.assertRaises(ValueError):
                crypto.unseal(bad, op_n, op_d, (sv_n, sv_e))

    def test_seal_without_chain_still_works(self):
        op_n, op_e, op_d = crypto.generate_rsa_key(1024)
        sv_n, sv_e, sv_d = crypto.generate_rsa_key(1024)
        sealed = crypto.seal({"a": 1}, (op_n, op_e), (sv_n, sv_d))
        self.assertNotIn("seq", sealed)
        self.assertEqual(crypto.unseal(sealed, op_n, op_d, (sv_n, sv_e)), {"a": 1})


if __name__ == "__main__":
    unittest.main()
