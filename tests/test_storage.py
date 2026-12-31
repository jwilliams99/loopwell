"""SQLite lifecycle and physical isolation for fictional data."""

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from artexpit.storage import Store
from artexpit.world import World


class Storage(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.world = World("example", 5)

    def open(self, scope="east"):
        return Store(self.root, scope, self.world)

    def test_bootstrap_restart_scope_and_drift(self):
        first = self.open()
        account = first.provision("a" * 64)
        self.assertEqual(self.open().lookup("a" * 64), account)
        self.assertIsNone(self.open("west").lookup("a" * 64))
        self.assertNotEqual(first.path, self.open("west").path)
        for world in (World("new", 5), World("example", 6)):
            with self.assertRaises(ValueError):
                Store(self.root, "east", world)
        with self.assertRaises(ValueError):
            self.open("../other")
        self.assertEqual(self.open().lookup("a" * 64), account)

    def test_migrate_populated_rollback_and_forward(self):
        store = self.open()
        one = store.provision("1" * 64)
        store.migrate(1)
        self.assertEqual(store.version(), 1)
        self.assertEqual(self.open().lookup("1" * 64), one)
        with self.assertRaises(ValueError):
            store.migrate(100)
        empty = self.open("scratch")
        empty.migrate(0)
        self.assertEqual(empty.version(), 0)
        self.assertGreaterEqual(self.open("scratch").version(), 2)

    def test_foreign_and_incomplete_files_are_untouched(self):
        path = self.root / "world-east.sqlite3"
        for statement in (
            "CREATE TABLE sqliteXitems (item INTEGER)",
            "DROP TABLE accounts",
        ):
            with self.subTest(statement=statement):
                if statement.startswith("DROP"):
                    self.open()
                db = sqlite3.connect(path)
                db.execute(statement)
                db.commit()
                db.close()
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    self.open()
                self.assertEqual(path.read_bytes(), before)
                path.unlink()

    def test_serialised_provision_and_account_limit(self):
        store = self.open()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(store.provision, ["a" * 64] * 4))
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(results[0].role, "dispatcher")
        self.assertEqual(store.provision("b" * 64).role, "auditor")
        for char in "cde":
            store.provision(char * 64)
        with self.assertRaises(OverflowError):
            store.provision("f" * 64)
        with self.assertRaises(ValueError):
            store.provision("raw-input")
