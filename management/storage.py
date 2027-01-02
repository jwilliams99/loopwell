"""Transactional storage for one operator installation. Never open a simulator database."""

import hashlib
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

LIMIT = 10000
RETENTION = 30 * 86400
EVENTS = {"initialised", "startup"}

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
            _apply(db, current, target)
            if fresh:
                db.execute("INSERT INTO installation VALUES(1,?)", (self.key_id,))
                audit(db, "initialised")
            _validate(db, target)

    def record(self, action, actor=None, target=None, allowed=True):
        with self.transaction(write=True) as db:
            audit(db, action, actor, target, allowed)

    def history(self):
        with self.transaction() as db:
            return db.execute(
                "SELECT at,actor,action,target,allowed FROM audit WHERE at>=? ORDER BY id DESC LIMIT ?",
                (int(time.time()) - RETENTION, LIMIT),
            ).fetchall()
