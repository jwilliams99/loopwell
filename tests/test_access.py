"""Access policy and multi-factor flows on synthetic local identities."""

import base64
import contextlib
import hashlib
import io
import json
import secrets
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from management import access, runtime


class Access(unittest.TestCase):
    def setUp(self):
        self.home = (
            Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "service"
        )
        runtime.initialise(self.home)
        self.ready = runtime.prepare(self.home)
        self.clock = self.enterContext(
            patch("management.access.now", return_value=1800000000)
        )
        self.service = access.Service(self.ready)
        self.password = secrets.token_urlsafe(18)

    def otp(self, seed):
        return (
            TOTP(base64.b32decode(seed), 6, hashes.SHA256(), 30)
            .generate(self.clock.return_value)
            .decode()
        )

    def call(self, action, token="", **fields):
        return self.service.call(action, fields, token)

    def begin(self, name, code):
        return self.call("enrol", name=name, code=code, password=self.password)

    def finish(self, pending, token=""):
        return self.call(
            "confirm", token, ticket=pending["ticket"], otp=self.otp(pending["seed"])
        )

    def owner(self):
        pending = self.begin("owner", self.service.bootstrap())
        return self.finish(pending), pending["seed"]

    def invite(self, owner, role, name):
        grant = self.call("invite", owner["token"], name=name, role=role)
        pending = self.begin(name, grant["code"])
        return self.finish(pending), pending["seed"]

    def test_default_deny(self):
        for action in (
            "current",
            "trends",
            "accounts",
            "audit",
            "invite",
            "role",
            "disable",
            "me",
            "sessions",
            "revoke",
            "password",
            "factor",
            "logout",
        ):
            with self.subTest(action=action), self.assertRaises(access.Unauthenticated):
                self.call(action, "fictional-cookie")
        with self.assertRaises(access.Invalid):
            self.call("bootstrap")
        with self.assertRaises(access.Invalid):
            self.call(
                "login",
                name="owner",
                password=self.password,
                otp="000000",
                role="admin",
            )
        with self.assertRaises(access.Denied):
            self.begin("owner", "wrong")

    def test_one_claim_then_mfa(self):
        code = self.service.bootstrap()

        def claim(_):
            try:
                return self.begin("owner", code)
            except access.Denied:
                return None

        with ThreadPoolExecutor(3) as pool:
            claims = [r for r in pool.map(claim, range(3)) if r]
        self.assertEqual(len(claims), 1)
        pending = claims[0]
        with self.assertRaises(access.Unauthenticated):
            self.call("current", pending["ticket"])
        with self.assertRaises(access.Denied):
            self.call("confirm", ticket=pending["ticket"], otp="invalid")
        account = self.finish(pending)
        self.assertEqual(self.call("me", account["token"])["role"], "admin")
        with self.assertRaises(access.Denied):
            self.finish(pending)
        with self.assertRaises(access.Denied):
            self.service.bootstrap()
        credentials = dict(
            name="owner", password=self.password, otp=self.otp(pending["seed"])
        )
        with self.assertRaises(access.Denied):
            self.call("login", **credentials)
        self.clock.return_value += 30
        credentials["otp"] = self.otp(pending["seed"])
        session = self.call("login", **credentials)
        self.assertNotEqual(account["token"], session["token"])
        self.assertNotIn("seed", session)
        self.call("logout", session["token"])
        with self.assertRaises(access.Unauthenticated):
            self.call("me", session["token"])

    def test_enrolment_bounds_and_expiry(self):
        first = self.service.bootstrap()
        code = self.service.bootstrap()
        with self.assertRaises(access.Denied):
            self.begin("owner", first)
        for key, value in (
            ("password", "short"),
            ("name", "../../x"),
            ("name", None),
            ("password", "x" * 300),
        ):
            body = dict(name="operator", password=self.password, code=code)
            body[key] = value
            with self.assertRaises(access.Invalid):
                self.service.call("enrol", body, "")
        self.clock.return_value += 601
        with self.assertRaises(access.Denied):
            self.begin("owner", code)
        pending = self.begin("owner", self.service.bootstrap())
        self.clock.return_value += 601
        with self.assertRaises(access.Denied):
            self.finish(pending)

    def test_role_boundaries(self):
        owner, _ = self.owner()
        analyst, _ = self.invite(owner, "analyst", "reader1")
        viewer, _ = self.invite(owner, "viewer", "reader2")
        for session in (owner, analyst, viewer):
            token = session["token"]
            self.assertIn("current", self.call("me", token)["permissions"])
            own = self.call("sessions", token)["sessions"]
            self.assertEqual(len(own), 1)
            self.assertNotIn(token, json.dumps(own))
            self.assertEqual(self.call("current", token), {})
        for session in (owner, analyst):
            self.assertEqual(self.call("trends", session["token"]), {})
        with self.assertRaises(access.Denied):
            self.call("trends", viewer["token"])
        for session in (analyst, viewer):
            for action in ("accounts", "invite", "role", "disable", "audit"):
                with self.assertRaises(access.Denied):
                    self.call(action, session["token"])
        self.assertEqual(len(self.call("accounts", owner["token"])["accounts"]), 3)
        with self.assertRaises(access.Denied):
            self.call(
                "revoke",
                analyst["token"],
                session=self.call("sessions", viewer["token"])["sessions"][0]["id"],
            )
        self.assertTrue(self.call("me", viewer["token"]))

    def test_last_admin_and_concurrent_demotion(self):
        first, _ = self.owner()
        with self.assertRaises(access.Denied):
            self.call("disable", first["token"], account=1)
        second, _ = self.invite(first, "admin", "second")

        def demote(pair):
            try:
                self.call("role", pair[0]["token"], account=pair[1], role="viewer")
                return True
            except access.Denied:
                return False

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(demote, [(first, 1), (second, 2)]))
        self.assertEqual(sum(results), 1)
        for i, session in enumerate([first, second]):
            if results[i]:
                with self.assertRaises(access.Unauthenticated):
                    self.call("me", session["token"])
            else:
                self.assertEqual(self.call("me", session["token"])["role"], "admin")

    def test_invitation_scope_and_disable(self):
        admin, _ = self.owner()
        with self.assertRaises(access.Invalid):
            self.call("invite", admin["token"], name="bob", role="root")
        grant = self.call("invite", admin["token"], name="bob", role="viewer")
        with self.assertRaises(access.Denied):
            self.begin("wrong", grant["code"])
        pending = self.begin("bob", grant["code"])
        bob = self.finish(pending)
        self.call("disable", admin["token"], account=2)
        with self.assertRaises(access.Unauthenticated):
            self.call("me", bob["token"])
        self.clock.return_value += 30
        with self.assertRaises(access.Denied):
            self.call(
                "login",
                name="bob",
                password=self.password,
                otp=self.otp(pending["seed"]),
            )

    def test_recovery_and_replay(self):
        owner, seed = self.owner()
        proof = owner["codes"][0]
        with self.assertRaises(access.Denied):
            self.call("recover", name="owner", password="incorrect", code=proof)
        pending = self.call("recover", name="owner", password=self.password, code=proof)
        with self.assertRaises(access.Unauthenticated):
            self.call("me", owner["token"])
        with self.assertRaises(access.Denied):
            self.call("recover", name="owner", password=self.password, code=proof)
        changed = self.finish(pending)
        self.assertNotEqual(pending["seed"], seed)
        self.assertTrue(set(changed["codes"]).isdisjoint(owner["codes"]))
        with self.assertRaises(access.Denied):
            self.call(
                "recover", name="owner", password=self.password, code=owner["codes"][1]
            )

    def test_monitoring_never_extends_idle_deadline(self):
        account, _ = self.owner()
        token = account["token"]
        self.clock.return_value += 899
        for action in ("current", "trends"):
            self.call(action, token)
        self.clock.return_value += 1
        with self.assertRaises(access.Unauthenticated):
            self.call("me", token)

    def test_sessions_and_restart(self):
        owner, seed = self.owner()
        self.clock.return_value += 301
        with self.assertRaises(access.Denied):
            self.call("invite", owner["token"], name="name", role="admin")
        self.assertTrue(self.call("me", owner["token"]))
        self.clock.return_value += 901
        with self.assertRaises(access.Unauthenticated):
            self.call("me", owner["token"])
        token = self.call(
            "login", name="owner", password=self.password, otp=self.otp(seed)
        )["token"]
        self.service = access.Service(runtime.prepare(self.home))
        with self.assertRaises(access.Unauthenticated):
            self.call("me", token)

    def test_generic_error_throttle_and_unlock(self):
        owner, seed = self.owner()
        for i in range(8):
            with self.assertRaises(access.Denied) as error:
                self.call(
                    "login",
                    name="missing" if i % 2 else "owner",
                    password="wrong",
                    otp="000000",
                )
            self.assertEqual(str(error.exception), "access denied")
        self.clock.return_value += 30
        with self.assertRaises(access.Limited):
            self.call("login", name="owner", password=self.password, otp=self.otp(seed))
        self.clock.return_value += 61
        self.assertIn(
            "token",
            self.call(
                "login", name="owner", password=self.password, otp=self.otp(seed)
            ),
        )

    def test_password_factor_and_session_revocation(self):
        admin, _ = self.owner()
        guest, seed = self.invite(admin, "analyst", "guest")
        session = self.call("sessions", guest["token"])["sessions"][0]["id"]
        self.call("revoke", admin["token"], session=session)
        with self.assertRaises(access.Unauthenticated):
            self.call("me", guest["token"])
        self.clock.return_value += 30
        token = self.call(
            "login", name="guest", password=self.password, otp=self.otp(seed)
        )["token"]
        replacement = secrets.token_urlsafe(18)
        self.call("password", token, password=replacement)
        with self.assertRaises(access.Unauthenticated):
            self.call("me", token)
        self.clock.return_value += 30
        token = self.call(
            "login", name="guest", password=replacement, otp=self.otp(seed)
        )["token"]
        pending = self.call("factor", token)
        self.assertIn("codes", self.finish(pending, token))
        with self.assertRaises(access.Unauthenticated):
            self.call("me", token)

    def test_restore_requires_current_authority_and_keeps_revocations(self):
        owner, old_seed = self.owner()
        disabled, disabled_seed = self.invite(owner, "viewer", "disabled")
        analyst, analyst_seed = self.invite(owner, "analyst", "former")
        historical = self.home.parent / "historical"
        shutil.copytree(self.home, historical)
        token = owner["token"]
        self.call("disable", token, account=2)
        self.call("role", token, account=3, role="viewer")
        change = self.call("factor", token)
        replacement = self.finish(change, token)
        grant = self.call("invite", replacement["token"], name="other", role="viewer")
        current = self.home.parent / "current"
        shutil.copytree(self.home, current)
        digest = hashlib.sha256(
            (self.home / "operator.sqlite3").read_bytes()
        ).hexdigest()
        with self.assertRaises(ValueError):
            runtime.reconcile(historical, digest)
        with self.assertRaises(ValueError):
            runtime.reconcile(current, "")
        sidecar = current / "operator.sqlite3-wal"
        sidecar.touch(mode=0o600)
        with self.assertRaises(ValueError):
            runtime.reconcile(current, digest)
        sidecar.unlink()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            runtime.main(["reconcile", "--directory", str(current)])
        with contextlib.redirect_stdout(io.StringIO()):
            runtime.main(
                ["reconcile", "--directory", str(current), "--current-sha256", digest]
            )
        self.service = access.Service(runtime.prepare(current))
        self.clock.return_value += 60
        for account in (owner, disabled, analyst, replacement):
            with self.assertRaises(access.Unauthenticated):
                self.call("me", account["token"])
        self.assert_reconciled(
            (old_seed, disabled_seed, analyst_seed), change, grant, replacement
        )

    def assert_reconciled(self, seeds, change, grant, replacement):
        old_seed, disabled_seed, analyst_seed = seeds

        def login(name, seed):
            return self.call(
                "login", name=name, password=self.password, otp=self.otp(seed)
            )["token"]

        with self.assertRaises(access.Denied):
            self.begin("other", grant["code"])
        with self.assertRaises(access.Denied):
            self.call(
                "recover",
                name="owner",
                password=self.password,
                code=replacement["codes"][0],
            )
        for name, seed in (("disabled", disabled_seed), ("owner", old_seed)):
            with self.assertRaises(access.Denied):
                login(name, seed)
        viewer = login("former", analyst_seed)
        with self.assertRaises(access.Denied):
            self.call("trends", viewer)
        self.assertEqual(
            self.call("me", login("owner", change["seed"]))["role"], "admin"
        )
        with self.assertRaises(access.Denied):
            self.service.bootstrap()

    def test_restore_never_reopens_an_empty_store(self):
        digest = hashlib.sha256(
            (self.home / "operator.sqlite3").read_bytes()
        ).hexdigest()
        with self.assertRaises(ValueError):
            runtime.reconcile(self.home, digest)

    def test_never_reopen_bootstrap_by_rollback(self):
        self.owner()
        with self.assertRaises(ValueError):
            self.ready.store.migrate(2)

    def test_sessions_absolute_deadline(self):
        owner, _ = self.owner()
        for _ in range(31):
            self.clock.return_value += 899
            self.call("me", owner["token"])
        self.clock.return_value += 899
        self.call("me", owner["token"])
        self.clock.return_value += 33
        with self.assertRaises(access.Unauthenticated):
            self.call("me", owner["token"])

    def test_change_factor_bound_to_live_session(self):
        for action in ("wrong", "logout", "revoked", "restart", "stale"):
            with self.subTest(action=action):
                if action == "wrong":
                    owner, seed = self.owner()
                    member, member_seed = self.invite(owner, "viewer", "guest")
                else:
                    self.clock.return_value += 60
                    member = self.call(
                        "login",
                        name="guest",
                        password=self.password,
                        otp=self.otp(member_seed),
                    )
                token = member["token"]
                pending = self.call("factor", token)
                match action:
                    case "wrong":
                        token = owner["token"]
                    case "logout":
                        self.call("logout", token)
                    case "revoked":
                        sid = self.call("sessions", token)["sessions"][0]["id"]
                        self.call("revoke", owner["token"], session=sid)
                    case "restart":
                        self.service = access.Service(self.ready)
                    case "stale":
                        self.clock.return_value += 301
                with self.assertRaises(access.Denied):
                    self.finish(pending, token)

    def test_admin_session_listing(self):
        owner, _ = self.owner()
        member, _ = self.invite(owner, "viewer", "guest")
        with self.assertRaises(access.Denied):
            self.call("user_sessions", member["token"], account=1)
        self.assertEqual(
            self.call("user_sessions", owner["token"], account=2),
            self.call("sessions", member["token"]),
        )

    def test_revoke_audit_references(self):
        owner, seed = self.owner()
        guest, _ = self.invite(owner, "viewer", "guest")
        sid = self.call("sessions", owner["token"])["sessions"][0]["id"]
        with self.assertRaises(access.Denied):
            self.call("revoke", guest["token"], session=sid)
        self.call("revoke", owner["token"], session=sid)
        history = [row[1:] for row in self.ready.store.history()]
        self.assertIn((2, "revoke", sid, 0), history)
        self.assertIn((1, "revoke", sid, 1), history)
        self.service = access.Service(self.ready)
        self.clock.return_value += 30
        token = self.call(
            "login", name="owner", password=self.password, otp=self.otp(seed)
        )["token"]
        self.assertFalse(self.call("user_sessions", token, account=2)["sessions"])

    def test_local_issuer(self):
        args = ["--directory", str(self.home)]
        with (
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                access.main(args)
            self.assertFalse(out.getvalue())
            with patch.object(out, "isatty", return_value=True):
                access.main(args)
                self.finish(self.begin("owner", out.getvalue().strip()))
                with self.assertRaises(SystemExit):
                    access.main(args)
        self.assertEqual(len(out.getvalue().splitlines()), 1)

    def test_secret_free_history_and_backup(self):
        with (
            contextlib.redirect_stderr(io.StringIO()) as err,
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            owner, seed = self.owner()
            audit = self.call("audit", owner["token"])
        archive = self.home / "backup"
        shutil.copyfile(self.ready.store.path, archive)
        for secret in (self.password, owner["token"], seed, *owner["codes"]):
            self.assertNotIn(secret.encode(), archive.read_bytes())
            self.assertNotIn(
                secret, json.dumps(audit) + out.getvalue() + err.getvalue()
            )
        self.assertNotIn(base64.b32decode(seed), archive.read_bytes())
