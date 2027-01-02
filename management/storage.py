"""Transactional storage for one operator installation. Never open a simulator database."""

import hashlib
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

LIMIT = 10000
RETENTION = 30 * 86400
EVENTS = {
    "initialised",
    "reconciled",
    "startup",
    "bootstrap",
    "enrol",
    "confirm",
    "recover",
    "login",
    "logout",
    "invite",
    "role",
    "disable",
    "factor",
    "password",
    "revoke",
    "me",
    "sessions",
    "accounts",
    "user_sessions",
    "current",
    "trends",
    "settings",
    "preview",
    "audit",
}

# Schema 1 is the minimum recoverable store. Dropping it would erase audit history.
MIGRATIONS = (
    (
        (
            """CREATE TABLE installation (
        id INTEGER PRIMARY KEY CHECK (id=1), key_id BLOB NOT NULL
    )""",
            """CREATE TABLE audit (
        id INTEGER PRIMARY KEY, at INTEGER NOT NULL, actor INTEGER,
        action TEXT NOT NULL, target INTEGER, allowed INTEGER NOT NULL CHECK(allowed IN (0,1))
    )""",
        ),
        (),
    ),
    (("CREATE INDEX audit_age ON audit(at)",), ("DROP INDEX audit_age",)),
    (
        (
            """CREATE TABLE operators (
                id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, role TEXT NOT NULL,
                password TEXT NOT NULL, seed BLOB NOT NULL, step INTEGER NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))
            )""",
            """CREATE TABLE grants (
                digest BLOB PRIMARY KEY, issuer INTEGER REFERENCES operators(id),
                name TEXT NOT NULL, role TEXT NOT NULL, expires INTEGER NOT NULL
            )""",
            """CREATE TABLE claims (
                digest BLOB PRIMARY KEY, issuer INTEGER REFERENCES operators(id),
                name TEXT UNIQUE NOT NULL, role TEXT NOT NULL, password TEXT NOT NULL,
                seed BLOB NOT NULL, expires INTEGER NOT NULL,
                replacing INTEGER REFERENCES operators(id),
                kind TEXT NOT NULL CHECK(kind IN ('enrol','recover','factor')),
                origin BLOB REFERENCES sessions(digest) ON DELETE CASCADE,
                CHECK((kind='factor') = (origin IS NOT NULL)),
                CHECK((kind='enrol') = (replacing IS NULL))
            )""",
            """CREATE TABLE recovery (
                account INTEGER NOT NULL REFERENCES operators(id), digest BLOB UNIQUE NOT NULL
            )""",
            """CREATE TABLE sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, digest BLOB UNIQUE NOT NULL,
                epoch BLOB NOT NULL,
                account INTEGER NOT NULL REFERENCES operators(id), issued INTEGER NOT NULL, seen INTEGER NOT NULL
            )""",
            "CREATE TABLE failures (at INTEGER NOT NULL)",
        ),
        tuple(
            "DROP TABLE " + name
            for name in (
                "failures",
                "claims",
                "sessions",
                "recovery",
                "grants",
                "operators",
            )
        ),
    ),
)


def _validate(db, version):
    if not 0 <= version <= len(MIGRATIONS):
        raise ValueError("unknown management schema")
    query = "SELECT type,name,sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name"
    with closing(sqlite3.connect(":memory:")) as reference:
        for up, _ in MIGRATIONS[:version]:
            for statement in up:
                reference.execute(statement)
        if reference.execute(query).fetchall() != db.execute(query).fetchall():
            raise ValueError("unexpected management schema")


def _guard_downgrade(db):
    counts = db.execute(
        "SELECT EXISTS(SELECT 1 FROM operators UNION ALL SELECT 1 FROM grants UNION ALL SELECT 1 FROM claims UNION ALL SELECT 1 FROM failures)"
    ).fetchone()
    if counts[0]:
        raise ValueError("restore a matched backup to roll back access data")


def _apply(db, current, target):
    while current != target:
        up = current < target
        step = MIGRATIONS[current if up else current - 1]
        for statement in step[0 if up else 1]:
            db.execute(statement)
        current += 1 if up else -1
        db.execute(f"PRAGMA user_version={current}")


def audit(db, action, actor=None, target=None, allowed=True):
    """Use the surrounding transaction for changes that require an audit record."""
    if action not in EVENTS or type(allowed) is not bool:
        raise ValueError("invalid audit event")
    for value in (actor, target):
        if value is not None and (type(value) is not int or not 0 <= value < 2**63):
            raise ValueError("invalid audit reference")
    stamp = int(time.time())
    db.execute(
        "INSERT INTO audit(at,actor,action,target,allowed) VALUES(?,?,?,?,?)",
        (stamp, actor, action, target, allowed),
    )
    db.execute(
        "DELETE FROM audit WHERE at<? OR id<=(SELECT max(id) FROM audit)-?",
        (stamp - RETENTION, LIMIT),
    )


class Store:
    def __init__(self, path: Path, secret: bytes):
        self.path = path
        self.key_id = hashlib.sha256(secret).digest()

    @contextmanager
    def transaction(self, *, write=False):
        # mode=rw prevents an ordinary restart from recreating missing state.
        with closing(
            sqlite3.connect(
                self.path.as_uri() + "?mode=rw",
                uri=True,
                isolation_level=None,
                timeout=3,
            )
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()

    def initialise(self):
        self.path.touch(mode=0o600, exist_ok=False)
        self.migrate(len(MIGRATIONS), fresh=True)

    def version(self):
        with self.transaction() as db:
            return db.execute("PRAGMA user_version").fetchone()[0]

    def migrate(self, target, *, fresh=False):
        if not 1 <= target <= len(MIGRATIONS):
            raise ValueError("invalid migration target")
        with self.transaction(write=True) as db:
            current = db.execute("PRAGMA user_version").fetchone()[0]
            _validate(db, current)
            if (current == 0) != fresh:
                raise ValueError("restore the original management store")
            if current and db.execute(
                "SELECT key_id FROM installation WHERE id=1"
            ).fetchone() != (self.key_id,):
                raise ValueError("restore the matching secret")
            if current >= 3 and target < 3:
                _guard_downgrade(db)
            _apply(db, current, target)
            if fresh:
                db.execute("INSERT INTO installation VALUES(1,?)", (self.key_id,))
                audit(db, "initialised")
            _validate(db, target)

    def invalidate_restored_access(self):
        with self.transaction(write=True) as db:
            if not db.execute(
                "SELECT 1 FROM operators WHERE enabled=1 AND role='admin'"
            ).fetchone():
                raise ValueError("current administrator required")
            db.execute("DELETE FROM claims")
            db.execute("DELETE FROM grants")
            db.execute("DELETE FROM sessions")
            db.execute("DELETE FROM recovery")
            audit(db, "reconciled")

    def record(self, action, actor=None, target=None, allowed=True):
        with self.transaction(write=True) as db:
            audit(db, action, actor, target, allowed)

    def history(self):
        with self.transaction() as db:
            return db.execute(
                "SELECT at,actor,action,target,allowed FROM audit WHERE at>=? ORDER BY id DESC LIMIT ?",
                (int(time.time()) - RETENTION, LIMIT),
            ).fetchall()
