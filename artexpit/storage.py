"""Single-simulation SQLite store. No network, credentials or HTTP data."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import actions
from .world import World

# Ordered pairs of upgrade and downgrade statements. Append only.
MIGRATIONS = (
    (
        (
            """CREATE TABLE identity (
            id INTEGER PRIMARY KEY CHECK(id=1), scope TEXT NOT NULL,
            generator INTEGER NOT NULL, fingerprint TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0
        )""",
            """CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            guest TEXT NOT NULL UNIQUE CHECK(length(guest)=64),
            role TEXT NOT NULL
        )""",
        ),
        ("DROP TABLE accounts", "DROP TABLE identity"),
    ),
    (
        (
            """CREATE TABLE preferences (
            account INTEGER PRIMARY KEY REFERENCES accounts(id),
            density TEXT NOT NULL CHECK(density IN ('compact','comfortable')),
            revision INTEGER NOT NULL
        )""",
        ),
        ("DROP TABLE preferences",),
    ),
    (
        (
            """CREATE TABLE changes(shipment TEXT PRIMARY KEY, state TEXT NOT NULL, revision INTEGER NOT NULL)""",
            """CREATE TABLE history(revision INTEGER PRIMARY KEY, actor INTEGER NOT NULL REFERENCES accounts(id), target TEXT NOT NULL, event TEXT NOT NULL)""",
        ),
        (
            "DROP TABLE history",
            "DROP TABLE changes",
        ),
    ),
    (
        (
            """CREATE TABLE snapshots(id TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id), revision INTEGER NOT NULL, delta TEXT NOT NULL)""",
        ),
        ("DROP TABLE snapshots",),
    ),
)


@dataclass(frozen=True)
class Account:
    id: int
    role: str


class Store:
    def __init__(self, root: Path, scope: str, world: World, max_pages=4096):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", scope):
            raise ValueError("invalid simulation identifier")
        self.path = root / f"world-{scope}.sqlite3"
        self.scope = scope
        self.world = world
        self.max_pages = int(max_pages)
        if self.max_pages < 32:
            raise ValueError("database limit must be at least 32 pages")
        self.migrate(len(MIGRATIONS))

    @contextmanager
    def _transaction(self, *, write=False):
        conn = sqlite3.connect(self.path, isolation_level=None, timeout=3)
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            if (
                conn.execute(f"PRAGMA max_page_count={self.max_pages}").fetchone()[0]
                > self.max_pages
            ):
                raise ValueError("database exceeds limit")
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def version(self):
        with self._transaction() as db:
            return db.execute("PRAGMA user_version").fetchone()[0]

    @staticmethod
    def _validate_schema(db, version):
        """Compare with the migration history before changing an existing file."""
        query = "SELECT type, name, sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' ORDER BY type, name"
        reference = sqlite3.connect(":memory:")
        try:
            for up, _ in MIGRATIONS[:version]:
                for statement in up:
                    reference.execute(statement)
            if db.execute(query).fetchall() != reference.execute(query).fetchall():
                raise ValueError("unrecognised or incomplete simulation database")
        finally:
            reference.close()

    def _check_identity(self, db, current, identity):
        if not 0 <= current <= len(MIGRATIONS):
            raise ValueError("incompatible schema")
        self._validate_schema(db, current)
        if current:
            saved = db.execute(
                "SELECT scope,generator,fingerprint FROM identity WHERE id=1"
            ).fetchone()
            if saved != identity:
                raise ValueError("incompatible simulation, generator or seed")

    def migrate(self, target):
        if not 0 <= target <= len(MIGRATIONS):
            raise ValueError("unknown migration")
        with self._transaction(write=True) as db:
            current = db.execute("PRAGMA user_version").fetchone()[0]
            identity = self.scope, self.world.version, self.world.identity
            self._check_identity(db, current, identity)
            while current != target:
                forward = current < target
                index = current if forward else current - 1
                for statement in MIGRATIONS[index][0 if forward else 1]:
                    db.execute(statement)
                current += 1 if forward else -1
                if forward and current == 1:
                    db.execute(
                        "INSERT INTO identity(id,scope,generator,fingerprint) VALUES(1,?,?,?)",
                        identity,
                    )
                db.execute(f"PRAGMA user_version={current}")

    @staticmethod
    def _account(db, guest):
        if not re.fullmatch("[0-9a-f]{64}", guest):
            raise ValueError("expected generated visitor reference")
        row = db.execute(
            "SELECT id,role FROM accounts WHERE guest=?", (guest,)
        ).fetchone()
        return Account(*row) if row else None

    def lookup(self, guest):
        with self._transaction() as db:
            return self._account(db, guest)

    def provision(self, guest):
        with self._transaction(write=True) as db:
            if existing := self._account(db, guest):
                return existing
            index = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM accounts").fetchone()[
                0
            ]
            if index > self.world.size:
                raise OverflowError("account limit")
            role = self.world.get("users", str(index))["role"]
            db.execute("INSERT INTO accounts VALUES(?,?,?)", (index, guest, role))
            return Account(index, role)

    @staticmethod
    def _preference(db, account_id):
        row = db.execute(
            "SELECT density,revision FROM preferences WHERE account=?", (account_id,)
        ).fetchone()
        return row or ("comfortable", 0)

    @staticmethod
    def _changes(db):
        return {
            key: {"state": state, "revision": revision}
            for key, state, revision in db.execute(
                "SELECT shipment,state,revision FROM changes"
            )
        }

    def view(self, account_id):
        with self._transaction() as db:
            density, pref_revision = self._preference(db, account_id)
            history = [
                dict(revision=rev, actor_id=actor, target=target, event=event)
                for rev, actor, target, event in db.execute(
                    """SELECT revision,actor,target,event FROM history
                    WHERE target!='preferences' OR actor=? ORDER BY revision DESC LIMIT 50""",
                    (account_id,),
                )
            ]
            return dict(
                revision=db.execute("SELECT revision FROM identity").fetchone()[0],
                changes=self._changes(db),
                history=history,
                density=density,
                pref_revision=pref_revision,
            )

    @staticmethod
    def _audit(db, account, target, event):
        db.execute("UPDATE identity SET revision=revision+1")
        db.execute(
            "INSERT INTO history SELECT revision,?,?,? FROM identity",
            (account.id, target, event),
        )
        return db.execute("SELECT revision FROM identity").fetchone()[0]

    def _shipment_state(self, db, target):
        baseline = self.world.get("shipments", target)
        if not baseline:
            raise LookupError
        value, revision = db.execute(
            "SELECT state,revision FROM changes WHERE shipment=?", (target,)
        ).fetchone() or (baseline["state"], 0)
        return value, revision

    def apply(self, account, target, event, expected):
        preference = target == "preferences"
        action = "preferences" if preference else "shipment"
        if not actions.allowed(account, action):
            raise PermissionError
        with self._transaction(write=True) as db:
            if not db.execute(
                "SELECT 1 FROM accounts WHERE id=? AND role=?",
                (account.id, account.role),
            ).fetchone():
                raise PermissionError
            if preference:
                value, revision = self._preference(db, account.id)
            else:
                value, revision = self._shipment_state(db, target)
            if expected != revision:
                raise actions.Conflict
            if preference:
                if event not in actions.DENSITIES:
                    raise ValueError
                if event == value:
                    raise actions.Conflict
                db.execute(
                    "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
                    (account.id, event, revision + 1),
                )
            else:
                state = actions.transition(value, event)
                db.execute(
                    "INSERT OR REPLACE INTO changes VALUES(?,?,?)",
                    (target, state, revision + 1),
                )
            return self._audit(db, account, target, event)

    def export(self, account, capacity):
        if not actions.allowed(account, "export"):
            raise PermissionError
        with self._transaction(write=True) as db:
            if db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] >= capacity:
                raise OverflowError
            job_id = "exp-" + secrets.token_hex(12)
            rev = db.execute("SELECT revision FROM identity").fetchone()[0]
            delta = json.dumps(self._changes(db), sort_keys=True)
            db.execute(
                "INSERT INTO snapshots VALUES(?,?,?,?)",
                (job_id, account.id, rev, delta),
            )
            return job_id

    def exports(self, account_id):
        with self._transaction() as db:
            return [
                {"id": name, "revision": revision, "state": "completed"}
                for name, revision in db.execute(
                    "SELECT id,revision FROM snapshots WHERE account=? ORDER BY rowid DESC",
                    (account_id,),
                )
            ]

    def snapshot(self, account_id, job_id):
        with self._transaction() as db:
            row = db.execute(
                "SELECT revision,delta FROM snapshots WHERE account=? AND id=?",
                (account_id, job_id),
            ).fetchone()
            if row is None:
                return None
            return dict(
                seed=self.world.seed,
                fake_users=self.world.size,
                revision=row[0],
                changes=json.loads(row[1]),
            )

    def reset(self):
        """Only for an offline, explicitly selected simulation."""
        with self._transaction(write=True) as db:
            for table in ("snapshots", "history", "changes", "preferences", "accounts"):
                db.execute(f"DELETE FROM {table}")
            db.execute("UPDATE identity SET revision=0")
