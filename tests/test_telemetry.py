"""Measure HTTP events through the real recorder and offline tools."""

import errno
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from artexpit import activity, crypto, nginx, server, stats
from tools import summary, verify

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "/backups/opsdb-nightly-2026-12-13.tar"
PEER = "192.0.2.7"


class Connection:
    """An HTTP connection that can disconnect at an exact body offset."""

    def __init__(self, request, disconnect=None):
        self.request = request
        self.disconnect = disconnect
        self.output = bytearray()

    def makefile(self, _mode, _buffering):
        return io.BytesIO(self.request)

    def send(self, data):
        _, sep, body = self.output.partition(b"\r\n\r\n")
        if self.disconnect is not None and sep:
            remaining = self.disconnect - len(body)
            if remaining <= 0:
                raise BrokenPipeError
            data = data[:remaining]
        self.output.extend(data)
        return len(data)

    def sendall(self, data):
        while data:
            data = data[self.send(data) :]


class TestTelemetry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        for name in ("server", "operator"):
            n, e, d = crypto.generate_rsa_key(1024)
            (folder / name).write_text(
                crypto.private_key_pem(n, e, d, *crypto._factor_pair(n, e, d))
            )
            (folder / (name + "-pub")).write_text(crypto.public_key_pem(n, e))
        cls.keys = folder

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.records = folder / "records.jsonl"
        self.recorder = stats.Recorder(
            stats.load_public_key(self.keys / "operator-pub"),
            self.keys / "server",
            self.records,
        )
        self.sessions = server.Sessions(900, 1)
        self.enterContext(patch.dict(server._ATTEMPTS, clear=True))
        self.enterContext(
            patch.multiple(
                server.TarpitHandler,
                cfg=dict(
                    server._config(),
                    drip_ms=0,
                    backup_chunk_ms=0,
                    request_delay_ms=0,
                    login_delay_ms=0,
                ),
                sessions=self.sessions,
                recorder=self.recorder,
            )
        )

    def request(self, path, method="GET", headers="", body=b"", disconnect=None):
        request = (
            f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n"
            f"Content-Length: {len(body)}\r\n"
            + (headers + "\r\n" if headers else "")
            + "\r\n"
        ).encode() + body
        connection = Connection(request, disconnect)
        server.TarpitHandler(connection, (PEER, 1234), None)
        self.response_headers, _, data = connection.output.partition(b"\r\n\r\n")
        return data

    def test_activity_counts_only_sealed_requests(self):
        from concurrent.futures import ThreadPoolExecutor

        shared = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        counters = activity.Counters()
        server.TarpitHandler.cfg["counters"] = counters
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(self.request, ["/activity.bin", "/health"] * 5))
        events, _ = self.report()
        self.assertEqual(sorted(e["status"] for e in events), [200] * 5 + [404] * 5)
        with (
            patch.object(self.recorder, "_append", side_effect=OSError("full")),
            redirect_stderr(io.StringIO()),
        ):
            self.request("/health")
        counters.publish(shared, self.recorder)
        result = activity.read(shared)
        self.assertFalse(result.recording)
        self.assertEqual(
            tuple(map(sum, zip(*result.rows))),
            (0, 5, 0, 5, 0, sum(e["bytes"] for e in events)),
        )
        raw = (shared / "activity.bin").read_bytes()
        for value in (PEER, "/health", "activity.bin", "http-request"):
            self.assertNotIn(value.encode(), raw)

    def test_enospc_suspends_http_and_resumes_only_after_acknowledgement(self):
        self.request("/health")
        saved = self.records.read_bytes()
        with (
            patch.object(
                self.recorder, "_append", side_effect=OSError(errno.ENOSPC, "full")
            ),
            redirect_stderr(io.StringIO()) as log,
        ):
            self.request("/health")
            self.request("/health")
        self.assertIn(b" 503 ", self.response_headers)
        self.assertIn("Check storage", log.getvalue())
        self.assertEqual(self.records.read_bytes(), saved)
        self.assertTrue(self.recorder.fault.exists())
        args = (self.recorder.operator_pub, self.keys / "server", self.records)
        with self.assertRaisesRegex(OSError, "acknowledge"):
            stats.Recorder(*args)
        self.recorder.fault.rename(self.records.parent / "acknowledged")
        server.TarpitHandler.recorder = stats.Recorder(*args)
        self.request("/health")
        self.assertIn(b" 200 ", self.response_headers)
        self.assertEqual(len(self.report()[0]), 2)

    def test_login_secrets_absent_from_state_exports_logs_and_verified_events(self):
        cfg = server.TarpitHandler.cfg
        store = server.Store(self.records.parent, "test", server.content.model_for(cfg))
        cfg["store"] = store
        sessions = server.TarpitHandler.sessions = server.Sessions(900, 50)
        password = b"test-secret-unique-754"
        with (
            redirect_stderr(io.StringIO()) as err,
            redirect_stdout(io.StringIO()) as out,
        ):
            self.request(
                "/login",
                "POST",
                headers="Cookie: os_csrf=test",
                body=b"csrf=test&username=test-alias-754&password=" + password,
            )
            token = next(iter(sessions.tokens))
            csrf = sessions.tokens[token]["csrf"]
            headers = f"Cookie: os_session={token}\r\nX-CSRF-Token: {csrf}"
            job = self.request("/api/v1/export", "POST", headers=headers)
            links = json.loads(job)
            data = self.request(links["data_url"], headers=headers)
            self.assertIn("items", json.loads(data))
            manifest = self.request(
                links["archive_url"], headers=headers + "\r\nRange: bytes=-5120"
            )
            self.assertIn(b" 206 ", self.response_headers)
            self.assertEqual(len(manifest), 5120)
        events, report = self.report()
        self.assertTrue(any(event["event"] == "auth" for event in events))
        for surface in (
            job,
            data,
            manifest,
            store.path.read_bytes(),
            json.dumps(events).encode(),
            report.encode(),
            out.getvalue().encode(),
            err.getvalue().encode(),
        ):
            for secret in (password, b"test-alias-754", token.encode(), csrf.encode()):
                self.assertFalse(
                    secret in surface, "synthetic sign-in value was retained"
                )

    def test_recovery_refuses_broken_tail(self):
        self.records.write_text('{"seq":1')
        with self.assertRaises(ValueError):
            self.recorder._load_chain_state()

    def test_recovery_rejects_non_record_and_inconsistent_links(self):
        self.recorder.record("first")
        self.recorder.record("second")
        first, second = self.records.read_text().splitlines()
        for label, tail, message in (
            ("array", [], "invalid sealed record"),
            (
                "sequence",
                dict(json.loads(second), seq=3),
                "sequence or previous hash mismatch",
            ),
            (
                "link",
                dict(json.loads(second), prev="bad"),
                "sequence or previous hash mismatch",
            ),
        ):
            with self.subTest(case=label):
                self.records.write_text(first + "\n" + json.dumps(tail) + "\n")
                with self.assertRaisesRegex(ValueError, message):
                    self.recorder._load_chain_state()

    def test_recovery_rejects_misnumbered_segment(self):
        self.recorder.record("first")
        self.records.rename(self.records.with_name(f"{self.records.name}.{2:020d}"))
        with self.assertRaisesRegex(ValueError, "invalid closed segment"):
            self.recorder._load_chain_state()

    def test_server_key_pair_is_stable_and_never_replaced_on_partial_loss(self):
        directory = self.records.parent
        private, public = directory / "server-key.pem", directory / "server-pub.pem"
        with patch.object(
            crypto, "generate_pem_pair", return_value=crypto.generate_pem_pair(2048)
        ) as generate:
            stats.generate_server_keys(directory)
            original = private.read_bytes()
            stats.generate_server_keys(directory)
            self.assertEqual(private.stat().st_mode & 0o777, 0o600)
            self.assertEqual(private.read_bytes(), original)
            self.assertEqual(
                crypto.load_private_key(private.read_text())[:2],
                stats.load_public_key(public),
            )
            public.unlink()
            with self.assertRaisesRegex(ValueError, "restore"):
                stats.generate_server_keys(directory)
            self.assertEqual(private.read_bytes(), original)
            generate.assert_called_once_with()

    def test_startup_rejects_mismatched_keys_before_opening_database(self):
        root = self.records.parent
        private = root / "server-key.pem"
        private.write_bytes((self.keys / "server").read_bytes())
        public = root / "server-pub.pem"
        public.write_bytes((self.keys / "operator-pub").read_bytes())
        cfg = dict(
            server._config(), state=root, operator_pub=self.keys / "operator-pub"
        )
        with (
            patch.object(server, "_config", return_value=cfg),
            patch.object(
                server, "_Server", side_effect=AssertionError("opened socket")
            ),
            self.assertRaisesRegex(ValueError, "signing key pair"),
        ):
            server.serve()
        self.assertFalse(list(root.glob("*.sqlite3")))
        self.assertFalse(self.records.exists())
        self.assertEqual(public.read_bytes(), (self.keys / "operator-pub").read_bytes())

    def test_restart_refuses_damaged_signing_key_before_writing(self):
        self.recorder.record("before")
        original = self.records.read_bytes()
        damaged = self.records.parent / "damaged"
        lines = (self.keys / "server").read_text().splitlines()
        damaged.write_text("\n".join(lines[:-2] + lines[-1:]))
        with self.assertRaises(ValueError):
            stats.Recorder(self.recorder.operator_pub, damaged, self.records)
        self.assertEqual(self.records.read_bytes(), original)

    def test_offline_reader_reports_corruption_without_releasing_failed_payload(self):
        self.recorder.record("ok")
        self.recorder.record("private-fixture")
        first, second = self.records.read_text().splitlines()
        damaged = json.loads(second)
        damaged["sig"]["value"] = "AAAA"
        self.records.write_text(first + "\n" + json.dumps(damaged) + "\n")
        output = self.records.parent / "report"
        args = [
            "verify.py",
            str(self.records),
            "--server-pub",
            str(self.keys / "server-pub"),
            "--operator-key",
            str(self.keys / "operator"),
            "--out",
            str(output),
        ]
        with (
            patch.object(sys, "argv", args),
            redirect_stderr(io.StringIO()) as errors,
            redirect_stdout(io.StringIO()) as console,
            self.assertRaises(SystemExit) as stopped,
        ):
            verify.main()
        self.assertEqual(stopped.exception.code, 1)
        self.assertIn("failed: 1, chain: BROKEN", errors.getvalue())
        self.assertEqual(console.getvalue(), "")
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual(rows[0]["event"], "ok")
        self.assertEqual(rows[1], {"error": "line 2: server signature invalid"})
        self.assertNotIn("private-fixture", output.read_text() + errors.getvalue())

    def test_rotation_restart_and_storage_limit(self):
        def restart():
            return stats.Recorder(
                self.recorder.operator_pub,
                self.keys / "server",
                self.records,
                segment_bytes=1500,
                segments=3,
            )

        recorder = restart()
        for _ in range(3):
            recorder.record("example", data="x" * 300)
            recorder = restart()
        with self.assertRaises(OSError):
            recorder.record("full", data="x" * 300)
        self.assertEqual(len(list(stats.record_files(self.records))), 3)
        self.report()
        with self.assertRaises(OSError):
            restart()
        oldest = next(stats.record_files(self.records))
        archived = oldest.rename(self.records.parent / "archive")
        recorder.fault.unlink()
        resumed = restart()
        self.assertEqual(resumed._seq, 4)
        resumed.record("resumed", data="x" * 300)
        archived.rename(oldest)
        self.assertEqual(len(self.report()[0]), 4)

    def report(self):
        verified = subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "tools/verify.py",
                self.records,
                "--server-pub",
                self.keys / "server-pub",
                "--operator-key",
                self.keys / "operator",
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertIn("failed: 0, chain: ok", verified.stderr)
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["summary.py"]),
            patch.object(sys, "stdin", io.StringIO(verified.stdout)),
            redirect_stdout(output),
            redirect_stderr(io.StringIO()),
        ):
            summary.main()
        return [
            json.loads(line) for line in verified.stdout.splitlines()
        ], output.getvalue()

    def test_body_bytes_exclude_headers_and_unsent_content(self):
        self.request(ARCHIVE, "HEAD")
        self.request(
            "/.env", headers="If-Modified-Since: " + nginx.http_date(nginx.BASE_EPOCH)
        )
        self.request(ARCHIVE, headers="Range: bytes=17-42")
        page = self.request("/")
        events, report = self.report()
        self.assertEqual([e["status"] for e in events], [200, 304, 206, 200])
        self.assertEqual([e["bytes"] for e in events], [0, 0, 26, len(page)])
        self.assertEqual(events[0]["declared_bytes"], 2**31)
        self.assertTrue(all(e["completed"] for e in events))
        self.assertRegex(report, rf"body bytes written\s+{len(page)+26:,}\b")

    def test_disconnect_during_a_chunk(self):
        self.assertEqual(len(self.request("/", disconnect=301)), 301)
        events, report = self.report()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["bytes"], 301)
        self.assertFalse(events[0]["completed"])
        self.assertRegex(report, r"incomplete replies\s+1\b")

    def test_shutdown_during_delay_records_partial_response(self):
        # The live interrupt fixture may stop either side of a write.
        stopping = threading.Event()
        stopping.set()
        server.TarpitHandler.cfg["drip_ms"] = 1
        connection = Connection(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        handler = server.TarpitHandler(
            connection, (PEER, 1234), SimpleNamespace(stopping=stopping)
        )
        self.assertTrue(handler.close_connection)
        events, _ = self.report()
        self.assertEqual(len(events), 1)
        self.assertFalse(events[0]["completed"])
        self.assertEqual(events[0]["bytes"], 256)

    def test_disconnect_before_headers(self):
        with patch.object(Connection, "sendall", side_effect=ConnectionResetError):
            self.request("/health")
        events, _ = self.report()
        self.assertEqual([(e["bytes"], e["completed"]) for e in events], [(0, False)])

    def test_unavailable_store_is_one_failed_login(self):
        import sqlite3

        with patch.object(
            server, "_provision", side_effect=sqlite3.OperationalError("busy")
        ):
            server.TarpitHandler.cfg["store"] = object()
            self.request(
                "/login",
                "POST",
                headers="Cookie: os_csrf=example",
                body=b"csrf=example&username=ops&password=synthetic",
            )
        events, _ = self.report()
        self.assertEqual(
            [e["outcome"] for e in events if e["event"] == "auth"], ["failed"]
        )
        self.assertEqual(events[-1]["status"], 503)

    def test_one_outcome_per_login(self):
        cfg = server.TarpitHandler.cfg
        cfg["store"] = server.Store(
            self.records.parent, "test", server.content.model_for(cfg)
        )
        self.request(
            "/login",
            "POST",
            headers="Cookie: os_csrf=CSRF-SENTINEL",
            body=b"csrf=CSRF-SENTINEL&username=secret-alias&password=synthetic",
        )
        import re

        values = re.findall(
            rb"os_(?:visitor|session)=([a-f0-9]+)", self.response_headers
        )
        self.assertEqual(len(values), 2)
        self.request("/api/v1/users", headers="Authorization: Bearer TOKEN-SENTINEL")
        self.request("/login", "POST", body=b"username=ops&password=x")
        events, report = self.report()
        auth = [e for e in events if e["event"] == "auth"]
        self.assertEqual([e["outcome"] for e in auth], ["created", "failed"])
        self.assertTrue(all(e["duration_ms"] >= 0 for e in auth))
        self.assertNotIn("synthetic", json.dumps(events))
        self.assertNotIn("secret-alias", json.dumps(events))
        for token in [*values, b"TOKEN-SENTINEL", b"CSRF-SENTINEL"]:
            self.assertNotIn(token.decode(), json.dumps(events))
        self.assertRegex(report, r"auth attempts\s+1 ok / 1 failed")
        self.assertRegex(report, r"sessions created\s+1\b")

    def test_expiry_and_limit_are_recorded_only_on_removal(self):
        with patch("artexpit.server.time.time", return_value=100):
            expired = self.sessions.create(server.Account(1, "dispatcher"))
            limited = self.sessions.create(server.Account(1, "dispatcher"))
            self.request("/admin/", headers=f"Cookie: os_session={limited}")
            for _ in range(2):
                self.request("/admin/", headers=f"Cookie: os_session={limited}")
        with patch("artexpit.server.time.time", return_value=1000):
            for _ in range(2):
                self.request("/admin/", headers=f"Cookie: os_session={expired}")
            self.request("/admin/")
        events, report = self.report()
        ends = [e for e in events if e["event"] != "http-request"]
        self.assertEqual(
            [e["event"] for e in ends], ["session_limit", "session_expired"]
        )
        self.assertTrue(all(e["peer"] == PEER for e in ends))
        self.assertNotIn(expired, json.dumps(events))
        self.assertNotIn(limited, json.dumps(events))
        self.assertRegex(report, r"session ends\s+1 expired / 1 limited")

    def test_legacy_counts_stay_separate_after_restart(self):
        self.recorder.record(
            "http-request", peer=PEER, method="HEAD", path=ARCHIVE, bytes=2**31
        )
        for outcome in ("created", "failed", "failure"):
            self.recorder.record("auth", peer=PEER, outcome=outcome)
        server.TarpitHandler.recorder = stats.Recorder(
            self.recorder.operator_pub, self.keys / "server", self.records
        )
        self.request("/health")
        self.request("/login", "POST", body=b"password=x")
        events, report = self.report()
        self.assertRegex(
            report,
            rf"body bytes written\s+{events[4]['bytes'] + events[-1]['bytes']:,}\b",
        )
        self.assertRegex(report, r"legacy declared\s+2,147,483,648")
        self.assertRegex(report, r"legacy auth events\s+1 ok / 2 failed")
        self.assertRegex(report, r"auth attempts\s+0 ok / 1 failed")

    def test_legacy_only_peer_has_no_measured_totals(self):
        self.recorder.record("http-request", peer=PEER, bytes=123)
        self.recorder.record("auth", peer=PEER, outcome="created")
        _, report = self.report()
        self.assertRegex(report, r"legacy declared\s+123 bytes")
        self.assertRegex(report, r"legacy sessions\s+1 created")
        self.assertNotIn("body bytes written", report)
        self.assertNotIn("auth attempts", report)

    def test_unknown_and_incomplete_metrics_do_not_skew_valid_counts(self):
        self.recorder.record("http-request", peer=PEER, bytes=98, metrics_version=999)
        self.recorder.record("http-request", peer=PEER, bytes=99, metrics_version=2)
        self.recorder.record(
            "http-request",
            peer=PEER,
            bytes=10,
            completed=True,
            metrics_version=2,
            duration_ms="1",
        )
        self.request("/health")
        _, report = self.report()
        self.assertRegex(report, r"requests\s+1\b")
        self.assertRegex(report, r"body bytes written\s+3\b")
        self.assertNotIn("legacy declared", report)
