"""Transactional operator access service. The bootstrap issuer is local only."""

import argparse
import secrets
import sqlite3
import sys
import time
from pathlib import Path

from . import credentials as keys
from . import policy, runtime, storage
from .policy import Denied, Invalid, Limited, Unauthenticated

PUBLIC = policy.PUBLIC
ACTIONS = set(policy.permissions("admin")) | PUBLIC


def now():
    return int(time.time())


def _revoke(db, account):
    db.execute("DELETE FROM sessions WHERE account=?", (account,))
    db.execute("DELETE FROM grants WHERE issuer=?", (account,))
    db.execute("DELETE FROM claims WHERE issuer=? OR replacing=?", (account, account))


def _target(action, fields):
    for field in ("account", "session"):
        if field in policy.FIELDS.get(action, set()) and isinstance(fields, dict):
            value = fields.get(field)
            if type(value) is int and 0 < value < 2**53:
                return value
    return None


def _expire(db, stamp, epoch):
    db.execute("DELETE FROM claims WHERE expires<=?", (stamp,))
    db.execute("DELETE FROM grants WHERE expires<=?", (stamp,))
    db.execute("DELETE FROM failures WHERE at<=?", (stamp - 60,))
    db.execute(
        "DELETE FROM sessions WHERE issued<=? OR seen<=? OR seen>? OR epoch!=?",
        (stamp - 28800, stamp - 900, stamp, epoch),
    )


class Service:
    """One authority per running instance. Session bearer values live only at the client."""

    def __init__(self, ready):
        self.ready = ready
        self.dummy = keys.password_hash(secrets.token_urlsafe(32))
        self.epoch = secrets.token_urlsafe(32)

    def bootstrap(self):
        with self.ready.store.transaction(write=True) as db:
            if db.execute("SELECT 1 FROM operators").fetchone():
                raise Denied()
            db.execute("DELETE FROM grants")
            db.execute("DELETE FROM claims")
            storage.audit(db, "bootstrap")
            return _grant(db, None, "", "admin", now())

    def call(self, action, fields, token=""):
        if action not in ACTIONS:
            raise Invalid("unknown action")
        if not isinstance(token, str) or len(token) > 128 or not token.isascii():
            raise Unauthenticated()
        with self.ready.store.transaction(write=True) as db:
            db.row_factory = sqlite3.Row
            tx = _Access(db, self, now())
            _expire(db, tx.time, keys.digest(self.epoch))
            db.execute("SAVEPOINT request")
            try:
                return tx.perform(action, fields, token)
            except Denied as exc:
                db.execute("ROLLBACK TO request")
                if action in PUBLIC and not isinstance(exc, Limited):
                    db.execute("INSERT INTO failures VALUES(?)", (tx.time,))
                storage.audit(
                    db, action, tx.actor, _target(action, fields), allowed=False
                )
                failure = exc
        raise failure


def _grant(db, issuer, name, role, stamp):
    code = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO grants VALUES(?,?,?,?,?)",
        (keys.digest(code), issuer, name, role, stamp + 600),
    )
    return code


class _Access:
    """Data access and authorisation for a single request in a write transaction."""

    def __init__(self, db, service, stamp):
        self.db = db
        self.service = service
        self.key = service.ready.secret
        self.time = stamp
        self.actor = None

    def perform(self, action, fields, token):
        self.token = token
        if action in PUBLIC:
            if self.db.execute("SELECT COUNT(*) FROM failures").fetchone()[0] >= 8:
                raise Limited()
        else:
            self._authorise(action, token)
        policy.validate(action, fields)
        if action in (
            "current",
            "trends",
            "settings",
            "preview",
            "business_choices",
            "business_preview",
        ):
            return {}
        result = getattr(self, "do_" + action)(**fields)
        if action not in ("me", "sessions"):
            storage.audit(self.db, action, self.actor, _target(action, fields))
        return result or {}

    def _authorise(self, action, token):
        row = self.db.execute(
            """SELECT s.id AS session,s.issued,o.id,o.name,o.role FROM sessions s
            JOIN operators o ON o.id=s.account WHERE s.digest=? AND o.enabled=1""",
            (keys.digest(self.service.epoch + token),),
        ).fetchone()
        if not row:
            raise Unauthenticated()
        self.actor = row["id"]
        self.identity = row
        if action not in policy.permissions(row["role"]):
            raise Denied()
        if action in policy.FRESH and self.time - row["issued"] >= 300:
            raise Denied()
        # The overview polls automatically. Only intentional actions extend idle access.
        if action not in ("current", "trends"):
            self.db.execute(
                "UPDATE sessions SET seen=? WHERE id=?", (self.time, row["session"])
            )

    def do_me(self):
        role = self.identity["role"]
        return dict(
            id=self.actor,
            name=self.identity["name"],
            role=role,
            permissions=policy.permissions(role),
        )

    def do_invite(self, name, role):
        if self.db.execute("SELECT 1 FROM operators WHERE name=?", (name,)).fetchone():
            raise Denied()
        self.db.execute("DELETE FROM grants WHERE name=?", (name,))
        self.db.execute("DELETE FROM claims WHERE name=?", (name,))
        if self.db.execute("SELECT COUNT(*) FROM grants").fetchone()[0] >= 100:
            raise Denied()
        return dict(code=_grant(self.db, self.actor, name, role, self.time))

    def _claim(self, grant, password, kind="enrol"):
        replacing = self.actor if kind != "enrol" else None
        origin = (
            keys.digest(self.service.epoch + self.token) if kind == "factor" else None
        )
        name = grant["name"]
        protected, seed = keys.new_factor(self.key, name)
        ticket = secrets.token_urlsafe(32)
        self.db.execute("DELETE FROM claims WHERE name=?", (name,))
        self.db.execute(
            "INSERT INTO claims VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                keys.digest(ticket),
                grant["issuer"] if replacing is None else replacing,
                name,
                grant["role"],
                password,
                protected,
                self.time + 600,
                replacing,
                kind,
                origin,
            ),
        )
        return dict(ticket=ticket, seed=seed)

    def do_enrol(self, name, password, code):
        grant = self.db.execute(
            "DELETE FROM grants WHERE digest=? RETURNING *", (keys.digest(code),)
        ).fetchone()
        if not grant or (grant["name"] and grant["name"] != name):
            raise Denied()
        return self._claim(dict(grant, name=name), keys.password_hash(password))

    def do_factor(self):
        row = self.db.execute(
            "SELECT * FROM operators WHERE id=?", (self.actor,)
        ).fetchone()
        return self._claim(row, row["password"], "factor")

    def _credentials(self, name, password):
        row = self.db.execute(
            "SELECT * FROM operators WHERE name=? AND enabled=1", (name,)
        ).fetchone()
        if (
            not keys.matches(password, row["password"] if row else self.service.dummy)
            or not row
        ):
            raise Denied()
        self.actor = row["id"]
        return row

    def do_recover(self, name, password, code):
        row = self._credentials(name, password)
        if not self.db.execute(
            "DELETE FROM recovery WHERE account=? AND digest=?",
            (self.actor, keys.digest(code)),
        ).rowcount:
            raise Denied()
        _revoke(self.db, self.actor)
        return self._claim(row, row["password"], "recover")

    def do_confirm(self, ticket, otp):
        claim = self.db.execute(
            "DELETE FROM claims WHERE digest=? RETURNING *", (keys.digest(ticket),)
        ).fetchone()
        if not claim:
            raise Denied()
        if claim["kind"] == "factor":
            self._authorise("factor", self.token)
            if claim["origin"] != keys.digest(self.service.epoch + self.token):
                raise Denied()
        step = keys.step(self.key, claim, otp, self.time)
        if step < 0:
            raise Denied()
        if claim["kind"] == "enrol":
            self.actor = self.db.execute(
                "INSERT INTO operators(name,role,password,seed,step) VALUES(?,?,?,?,?)",
                (claim["name"], claim["role"], claim["password"], claim["seed"], step),
            ).lastrowid
        else:
            self.actor = claim["replacing"]
            _revoke(self.db, self.actor)
            self.db.execute(
                "UPDATE operators SET seed=?,step=? WHERE id=?",
                (claim["seed"], step, self.actor),
            )
        codes = [secrets.token_urlsafe(18) for _ in range(8)]
        self.db.execute("DELETE FROM recovery WHERE account=?", (self.actor,))
        self.db.executemany(
            "INSERT INTO recovery VALUES(?,?)",
            [(self.actor, keys.digest(code)) for code in codes],
        )
        return dict(self._issue(), codes=codes)

    def do_login(self, name, password, otp):
        row = self._credentials(name, password)
        step = keys.step(self.key, row, otp, self.time)
        if step <= row["step"]:
            raise Denied()
        self.db.execute("UPDATE operators SET step=? WHERE id=?", (step, self.actor))
        return self._issue()

    def _issue(self):
        token = secrets.token_urlsafe(32)
        self.db.execute(
            "INSERT INTO sessions(digest,epoch,account,issued,seen) VALUES(?,?,?,?,?)",
            (
                keys.digest(self.service.epoch + token),
                keys.digest(self.service.epoch),
                self.actor,
                self.time,
                self.time,
            ),
        )
        self.db.execute(
            "DELETE FROM sessions WHERE id IN (SELECT id FROM sessions WHERE account=? ORDER BY id DESC LIMIT -1 OFFSET 8)",
            (self.actor,),
        )
        return dict(token=token)

    def do_logout(self):
        self.db.execute("DELETE FROM sessions WHERE id=?", (self.identity["session"],))

    def do_password(self, password):
        self.db.execute(
            "UPDATE operators SET password=? WHERE id=?",
            (keys.password_hash(password), self.actor),
        )
        _revoke(self.db, self.actor)

    def do_sessions(self):
        return self.do_user_sessions(self.actor)

    def do_user_sessions(self, account):
        rows = self.db.execute(
            "SELECT id,issued,seen FROM sessions WHERE account=? ORDER BY id DESC",
            (account,),
        )
        return dict(sessions=[dict(row) for row in rows])

    def do_revoke(self, session):
        if not self.db.execute(
            "DELETE FROM sessions WHERE id=? AND (account=? OR ?='admin')",
            (session, self.actor, self.identity["role"]),
        ).rowcount:
            raise Denied()

    def do_accounts(self):
        rows = self.db.execute("SELECT id,name,role,enabled FROM operators ORDER BY id")
        return dict(accounts=[dict(row) for row in rows])

    def _guard_last(self, account):
        if not self.db.execute(
            "SELECT 1 FROM operators WHERE enabled=1 AND role='admin' AND id!=?",
            (account,),
        ).fetchone():
            raise Denied()

    def do_role(self, account, role):
        if role != "admin":
            self._guard_last(account)
        if not self.db.execute(
            "UPDATE operators SET role=? WHERE id=? AND enabled=1", (role, account)
        ).rowcount:
            raise Denied()
        _revoke(self.db, account)

    def do_disable(self, account):
        self._guard_last(account)
        if not self.db.execute(
            "UPDATE operators SET enabled=0 WHERE id=? AND enabled=1", (account,)
        ).rowcount:
            raise Denied()
        _revoke(self.db, account)

    def do_audit(self):
        return dict(history=self.service.ready.store.history())


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Issue a ten-minute setup code at the operator terminal."
    )
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args(argv)
    if not sys.stdout.isatty():
        parser.error("use a private interactive terminal")
    try:
        print(Service(runtime.prepare(args.directory)).bootstrap())
    except (Denied, OSError, ValueError, sqlite3.Error):
        parser.error("cannot issue a setup code")


if __name__ == "__main__":
    main()
