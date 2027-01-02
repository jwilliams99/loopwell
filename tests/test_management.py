"""Offline management startup and migration gates."""

import contextlib
import io
import os
import shutil
import socket
import sqlite3
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from management import runtime, storage


class Management(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / "operator"

    def test_never_bootstrap_on_launch(self):
        with self.assertRaises((ValueError, OSError)):
            runtime.prepare(self.home)
        self.assertFalse(self.home.exists())
        self.home.mkdir()
        marker = self.home / "simulation"
        marker.write_text("leave")
        with self.assertRaises((ValueError, OSError)):
            runtime.initialise(self.home)
        self.assertEqual(list(self.home.iterdir()), [marker])
        with self.assertRaises(ValueError):
            runtime.initialise(self.root / "missing" / "../other")

    def test_reject_alias_and_shared_parent(self):
        link = self.root / "alias"
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            runtime.initialise(link / "bad")
        self.root.chmod(0o777)
        with self.assertRaises(ValueError):
            runtime.initialise(self.home)
        self.assertFalse(self.home.exists())

    def test_refuse_host_override_and_secret_disclosure(self):
        with patch.object(
            socket, "socket", side_effect=AssertionError
        ), contextlib.redirect_stderr(io.StringIO()) as err:
            for host in ("0.0.0.0", "localhost", "::", "127.0.0.1.evil"):
                with self.assertRaises(SystemExit):
                    runtime.main(
                        ["init", "--directory", str(self.home), "--host", host]
                    )
            self.assertFalse(self.home.exists())
            with self.assertRaises(SystemExit):
                runtime.main(["launch", "--directory", str(self.home)])
        self.assertNotIn("Traceback", err.getvalue())

    def test_private_files_and_offline_launch(self):
        with patch.object(
            socket, "socket", side_effect=AssertionError
        ), contextlib.redirect_stdout(io.StringIO()) as log:
            for action in ("init", "launch"):
                runtime.main([action, "--directory", str(self.home)])
        self.assertIn("127.0.0.1", log.getvalue())
        self.assertIn("offline", log.getvalue())
        self.assertNotIn("PRIVATE", log.getvalue())
        self.assertEqual(self.home.stat().st_mode & 0o777, 0o700)
        for file in self.home.rglob("*"):
            if file.is_file():
                self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        prepared = runtime.prepare(self.home)
        self.assertEqual(prepared.tls.minimum_version, ssl.TLSVersion.TLSv1_3)
        self.assertNotIn(repr(prepared.secret), repr(prepared))
        self.assertEqual(len(prepared.secret), 32)
        self.assertEqual(
            [row[2] for row in prepared.store.history()], ["startup", "initialised"]
        )
        with self.assertRaises((OSError, ValueError)):
            runtime.initialise(self.home)

    def test_reject_nested_simulator_and_operator_paths(self):
        for marker in (
            "loopwell.json",
            "server-key.pem",
            "activity.bin",
            "operator.sqlite3",
        ):
            path = self.root / marker
            path.touch()
            with self.assertRaises(ValueError):
                runtime.initialise(self.home)
            self.assertFalse(self.home.exists())
            path.unlink()

    def test_deep_or_mixed_installations(self):
        child = self.root / "nested"
        child.mkdir()
        for marker in (
            "operator.sqlite3",
            "loopwell.json",
            "server-key.pem",
            "activity.bin",
            "records.jsonl",
            "world-sample.sqlite3",
        ):
            path = self.root / marker
            path.touch()
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                runtime.initialise(child / "management")
            self.assertFalse((child / "management").exists())
            path.unlink()
        runtime.initialise(self.home)
        (self.home / "server-key.pem").touch()
        with self.assertRaises(ValueError):
            runtime.prepare(self.home)

    def test_reject_database_sidecar_links(self):
        runtime.initialise(self.home)
        before = (self.home / "operator.sqlite3").read_bytes()
        (self.home / "operator.sqlite3-journal").symlink_to(
            self.home / "secrets/seed.key"
        )
        with self.assertRaises(ValueError):
            runtime.prepare(self.home)
        self.assertEqual((self.home / "operator.sqlite3").read_bytes(), before)

    def test_permissions_and_missing_material(self):
        runtime.initialise(self.home)
        for path in [self.home, *self.home.rglob("*")]:
            mode = path.stat().st_mode & 0o777
            path.chmod(mode | 0o040)
            with self.subTest(path=path), self.assertRaises(ValueError):
                runtime.prepare(self.home)
            path.chmod(mode)
        for path in [p for p in self.home.rglob("*") if p.is_file()]:
            moved = path.rename(self.root / path.name)
            with self.assertRaises((ValueError, OSError)):
                runtime.prepare(self.home)
            self.assertFalse(path.exists())
            path.symlink_to(moved)
            with self.assertRaises((ValueError, OSError)):
                runtime.prepare(self.home)
            path.unlink()
            moved.rename(path)

    def test_key_mismatch_and_weak_material(self):
        runtime.initialise(self.home)
        key = self.home / "secrets" / "seed.key"
        for material in (b"placeholder", bytes(32), os.urandom(32)):
            key.write_bytes(material)
            with self.assertRaises(ValueError):
                runtime.prepare(self.home)

    def test_invalid_tls_pair_and_address(self):
        runtime.initialise(self.home)
        other = self.root / "second"
        runtime.initialise(other)
        ready = runtime.prepare(self.home)
        cert = self.home / "secrets" / "local.pem"
        with self.assertRaises(ssl.SSLError):
            runtime.verify_tls(ready.tls, cert, "127.0.0.2")
        shutil.copyfile(other / "secrets" / "local.pem", cert)
        with self.assertRaises((ValueError, ssl.SSLError)):
            runtime.prepare(self.home)

    def test_storage_refuses_empty_foreign_and_future(self):
        runtime.initialise(self.home)
        path = runtime.prepare(self.home).store.path
        path.write_bytes(b"")
        with self.assertRaises(ValueError):
            runtime.prepare(self.home)
        for command in (
            "PRAGMA user_version=555",
            "PRAGMA user_version=1; CREATE TABLE unexpected(x)",
        ):
            with contextlib.closing(sqlite3.connect(path)) as db:
                db.executescript(command)
            with self.assertRaises(ValueError):
                runtime.prepare(self.home)

    def test_audit_retention_and_redaction(self):
        runtime.initialise(self.home)
        db = runtime.prepare(self.home).store
        with patch.object(storage, "LIMIT", 3):
            for n in range(6):
                db.record("startup", actor=n, target=1, allowed=False)
            self.assertEqual([r[1] for r in db.history()], [5, 4, 3])
            with self.assertRaises(ValueError):
                db.record("secret", actor=1)
            with self.assertRaises(ValueError):
                db.record("startup", actor="secret")
        with patch("time.time", return_value=10**10):
            self.assertEqual(db.history(), [])
            db.record("startup")
            self.assertEqual(len(db.history()), 1)

    def test_populated_migration_rollback_failure_and_recovery(self):
        runtime.initialise(self.home)
        store = runtime.prepare(self.home).store
        baseline = store.history()
        store.migrate(1)
        self.assertEqual(store.version(), 1)
        with self.assertRaises(ValueError):
            store.migrate(0)
        with self.assertRaises(ValueError):
            store.migrate(99)
        broken = (("CREATE TABLE partial(x)", "INVALID SQL"), ())
        with patch.object(
            storage, "MIGRATIONS", storage.MIGRATIONS[:1] + (broken,)
        ), self.assertRaises(sqlite3.Error):
            store.migrate(2)
        self.assertEqual(store.version(), 1)
        restored = runtime.prepare(self.home).store
        self.assertEqual(restored.version(), len(storage.MIGRATIONS))
        self.assertEqual(restored.history(), baseline)
        copy = self.root / "restored"
        shutil.copytree(self.home, copy)
        self.assertEqual(runtime.prepare(copy).store.history(), baseline)
        restored.record("startup")
        self.assertEqual(runtime.prepare(copy).store.history(), baseline)
