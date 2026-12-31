"""Exercise HTTP/1.1 dispatch and the sealed recorder over a local socket pair."""

import http.client
import json
import socket
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from artexpit import crypto, server, stats


class TestHTTPDispatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.operator = crypto.generate_rsa_key(1024)
        n, e, d = crypto.generate_rsa_key(1024)
        cls.server_pub = (n, e)
        cls.server_pem = crypto.private_key_pem(n, e, d, *crypto._factor_pair(n, e, d))

    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        key = directory / "server-key.pem"
        key.write_text(self.server_pem)
        self.records = directory / "records.jsonl"
        recorder = stats.Recorder(self.operator[:2], key, self.records)
        self.sessions = server.Sessions(900, 10)
        self.bearer = "Bearer " + self.sessions.create(server.Account(1, "dispatcher"))
        self.enterContext(
            patch.multiple(
                server.TarpitHandler,
                recorder=recorder,
                sessions=self.sessions,
                cfg=dict(
                    server._config(), drip_ms=0, request_delay_ms=0, login_delay_ms=0
                ),
            )
        )
        client, peer = socket.socketpair()
        self.enterContext(peer)
        client.settimeout(5)
        peer.settimeout(5)
        pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.worker = pool.submit(server.TarpitHandler, peer, ("127.0.0.1", 0), None)
        self.conn = http.client.HTTPConnection("localhost")
        self.conn.sock = client
        self.conn.auto_open = False
        self.addCleanup(self.conn.close)
        self.expected = []

    def request(self, method, path, status, body=None, **headers):
        self.conn.request(method, path, body=body, headers=headers)
        response = self.conn.getresponse()
        data = response.read()
        self.assertEqual(response.status, status, (method, path))
        self.expected.append((method, path, status))
        return response, data

    def check_records(self):
        # The handler appends its event after the last response byte.
        self.conn.close()
        self.worker.result(timeout=5)
        n, _, d = self.operator
        observed = []
        for line in self.records.read_text().splitlines():
            event = crypto.unseal(json.loads(line), n, d, self.server_pub)
            if event["event"] == "http-request":
                observed.append((event["method"], event["path"], event["status"]))
        self.assertEqual(observed, self.expected)

    def test_logout_invalidates_only_the_selected_session(self):
        first = "os_session=" + self.sessions.create(server.Account(1, "dispatcher"))
        second = "os_session=" + self.sessions.create(server.Account(1, "dispatcher"))
        self.request("GET", "/admin/", 302)
        self.request("GET", "/admin/", 200, Cookie=first)
        response, data = self.request("GET", "/logout", 302, Cookie=first)
        self.assertEqual(response.getheader("Location"), "http://localhost/")
        self.assertIn(
            "os_session=; Path=/; Max-Age=0", response.getheader("Set-Cookie")
        )
        self.assertEqual(data, b"")
        self.request("GET", "/admin/", 302, Cookie=first)
        self.request("GET", "/admin/", 200, Cookie=second)
        self.request("GET", "/logout", 302)
        self.check_records()

    def test_idle_window_renews_both_session_and_cookie(self):
        with patch("artexpit.server.time.time") as clock:
            clock.return_value = 100
            cookie = "os_session=" + self.sessions.create(
                server.Account(1, "dispatcher")
            )
            for clock.return_value in (999, 1898):
                resp, _ = self.request("GET", "/admin/", 200, Cookie=cookie)
                self.assertIn(cookie + ";", resp.getheader("Set-Cookie", ""))
                self.assertIn("Max-Age=900", resp.getheader("Set-Cookie", ""))
            clock.return_value = 2798
            resp, _ = self.request("GET", "/admin/", 302, Cookie=cookie)
            self.assertIsNone(resp.getheader("Set-Cookie"))
        self.check_records()

    def test_configured_delays_match_the_actual_chunks(self):
        server.TarpitHandler.cfg.update(request_delay_ms=37, drip_ms=9)
        with patch("artexpit.server.time.sleep") as sleep:
            for path in ("/", "/api/v1/users"):
                sleep.reset_mock()
                _, data = self.request("GET", path, 200, Authorization=self.bearer)
                self.assertGreater(len(data), 256)
                self.assertEqual(
                    [c.args[0] for c in sleep.call_args_list],
                    [0.037] + [0.009] * ((len(data) - 1) // 256),
                )
            for path, status in (
                ("/favicon.ico", 200),
                ("/missing", 404),
                ("/api/v1/export/absent", 404),
            ):
                sleep.reset_mock()
                self.request("GET", path, status, Authorization=self.bearer)
                sleep.assert_not_called()
            self.request("GET", "/backups", 301)
            sleep.assert_called_once_with(0.037)
        self.check_records()

    def test_reject_body_before_reading_it(self):
        server.TarpitHandler.cfg["max_body"] = 4
        response, _ = self.request("POST", "/graphql", 413, b"12345")
        self.assertTrue(response.will_close)
        self.check_records()

    def test_session_capacity_and_limits(self):
        sessions = server.Sessions(900, 10, capacity=2)
        first = sessions.create(server.Account(1, "dispatcher"))
        second = sessions.create(server.Account(1, "dispatcher"))
        sessions.create(server.Account(1, "dispatcher"))
        self.assertEqual(sessions.check(first), (None, "missing"))
        self.assertIsNotNone(sessions.check(second)[0])
        with patch.dict("os.environ", MAX_CONNECTIONS="0"):
            with self.assertRaises(ValueError):
                server._config()

    def test_storage_fault_blocks_further_responses(self):
        recorder = server.TarpitHandler.recorder
        recorder.failed = True
        response, _ = self.request("GET", "/health", 503)
        self.assertTrue(response.will_close)
        self.assertFalse(self.records.exists())

    def test_shutdown_during_worker_admission(self):
        listener = server._Server.__new__(server._Server)
        listener.RequestHandlerClass = server.TarpitHandler
        listener.slots = threading.BoundedSemaphore(1)
        listener.lock = threading.Lock()
        listener.stopping = threading.Event()
        listener.clients = set()
        client = Mock()
        client.settimeout.side_effect = lambda _: listener.stopping.set()
        listener.process_request(client, ("127.0.0.1", 1))
        client.close.assert_called_once()
        self.assertTrue(listener.slots.acquire(False))
        self.assertFalse(listener.clients)

    def test_graphql_post_and_following_get(self):
        response, data = self.request("POST", "/graphql", 200, b'{"query":"{}"}')
        self.assertEqual(response.getheader("Content-Type"), "application/json")
        self.assertIn(
            "introspection disabled", json.loads(data)["errors"][0]["message"]
        )
        _, data = self.request("GET", "/graphql", 400)
        self.assertEqual(
            json.loads(data)["errors"][0]["message"], "Must provide query string."
        )
        self.check_records()

    def test_options_and_api_methods_on_one_connection(self):
        path = "/api/v1/users"
        response, data = self.request("OPTIONS", path, 200)
        self.assertEqual(response.getheader("Allow"), "GET, POST, HEAD, OPTIONS")
        self.assertEqual(data, b"")
        for method in ("PUT", "DELETE", "PATCH"):
            response, data = self.request(method, path, 401, b"{}")
            self.assertEqual(
                response.getheader("WWW-Authenticate"), 'Bearer realm="osprey"'
            )
            self.assertEqual(json.loads(data)["error"], "unauthorized")
            response, data = self.request(
                method, path, 405, b"{}", Authorization=self.bearer
            )
            self.assertEqual(response.getheader("Allow"), "GET, POST, HEAD")
            self.assertEqual(json.loads(data)["error"], "method_not_allowed")
        self.request("GET", "/health", 200)
        self.check_records()

    def test_rejected_requests_consume_their_bodies(self):
        self.request("POST", "/api/v1/users", 401, b"{}")
        _, data = self.request("POST", "/backups/", 405, b"unused")
        self.assertIn(b"405 Method Not Allowed", data)
        self.request("DELETE", "/health", 405, b"{}")
        _, data = self.request("GET", "/health", 200)
        self.assertEqual(data, b"ok\n")
        self.check_records()

    def test_ambiguous_body_length_closes_connection(self):
        response, _ = self.request(
            "POST",
            "/graphql",
            400,
            b"{}",
            **{"Content-Length": "2", "Transfer-Encoding": "chunked"},
        )
        self.assertTrue(response.will_close)
        self.check_records()

    def test_repeated_content_length_is_rejected(self):
        self.conn.putrequest("POST", "/login")
        self.conn.putheader("Content-Length", "0")
        self.conn.putheader("Content-Length", "0")
        self.conn.endheaders()
        response = self.conn.getresponse()
        self.assertEqual(response.status, 400)
        self.assertTrue(response.will_close)
        response.read()
        self.expected.append(("POST", "/login", 400))
        self.check_records()

    def test_incomplete_form_cannot_create_a_session(self):
        self.conn.request(
            "POST", "/login", b"password=synthetic", {"Content-Length": "40"}
        )
        self.conn.sock.shutdown(socket.SHUT_WR)
        response = self.conn.getresponse()
        self.assertEqual(response.status, 400)
        self.assertIsNone(response.getheader("Set-Cookie"))
        response.read()
        self.expected.append(("POST", "/login", 400))
        self.check_records()

    def test_client_can_end_a_persistent_connection(self):
        self.request("GET", "/health", 200)
        response, _ = self.request("GET", "/health", 200, Connection="close")
        self.assertTrue(response.will_close)
        self.check_records()
