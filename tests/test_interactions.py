import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_accounts

from artexpit import actions, server


class Interactions(unittest.TestCase):
    setUp = test_accounts.Accounts.setUp

    def test_state_table(self):
        expected = {
            ("staged", "dispatch"): "in_transit",
            ("staged", "cancel"): "cancelled",
            ("in_transit", "deliver"): "delivered",
        }
        for state in ("staged", "in_transit", "delivered", "cancelled"):
            for event in ("dispatch", "cancel", "deliver", "unknown"):
                if (state, event) in expected:
                    self.assertEqual(
                        actions.transition(state, event), expected[state, event]
                    )
                else:
                    with self.assertRaises(ValueError):
                        actions.transition(state, event)

    def test_dispatcher_auditor_restart_and_scope(self):
        self.a.login()
        self.b.login()
        path = "/admin/shipments/SHP-000001"
        form = dict(event="dispatch", revision=0)
        self.assertIn(b"dispatch", self.a.send(path)[1])
        self.assertEqual(self.b.send(path, dict(form, csrf=self.b.csrf))[0], 403)
        self.assertEqual(self.a.send(path, dict(form, csrf=self.a.csrf))[0], 302)
        self.assertEqual(self.a.send(path, dict(form, csrf=self.a.csrf))[0], 409)
        self.assertEqual(
            self.a.send(
                "/admin/preferences",
                dict(csrf=self.a.csrf, event="compact", revision=0),
            )[0],
            302,
        )
        self.assertIn(b"Density: compact", self.a.send("/admin/")[1])
        self.assertNotIn(b"Density: compact", self.b.send("/admin/")[1])
        self.a.send("/logout")
        self.a.sessions = server.Sessions(900, 50)
        world = server.content.model_for(self.cfg)
        self.cfg["store"] = server.Store(self.root, "local", world)
        self.a.login()
        for browser in (self.a, self.b):
            for url in (
                path,
                "/admin/orders/ORD-000001",
                "/api/v1/shipments",
                "/api/v1/orders/ORD-000001",
                "/api/v1/shipments/SHP-000001",
            ):
                self.assertIn(b"in_transit", browser.send(url)[1])
            self.assertEqual(browser.send("/admin/audit")[1].count(b"SHP-000001"), 1)
        self.assertEqual(len(json.loads(self.a.send("/api/v1/history")[1])["items"]), 2)
        self.assertEqual(server.Store(self.root, "other", world).view(1)["revision"], 0)

    def test_atomic_race_and_rollback(self):
        store = self.cfg["store"]
        actor = store.provision("1" * 64)

        def write(_):
            try:
                store.apply(actor, "SHP-000001", "dispatch", 0)
                return True
            except actions.Conflict:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(write, range(2))), 1)
        before = store.view(actor.id)
        self.assertEqual(len(before["history"]), 1)
        with patch.object(store, "_audit", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                store.apply(actor, "SHP-000001", "deliver", 1)
        self.assertEqual(before, store.view(actor.id))

    def test_api_permissions_and_validation(self):
        self.a.login()
        self.b.login()
        path = "/api/v1/shipments/SHP-000001"
        data = dict(event="dispatch", revision=0)
        self.assertEqual(
            self.b.send(path, data, Authorization="Bearer " + self.b.token)[0], 403
        )
        self.assertEqual(self.a.send(path, data)[0], 403)
        headers = {"X-CSRF-Token": self.a.csrf}
        self.assertEqual(
            self.a.send(path, dict(data, role="dispatcher"), **headers)[0], 400
        )
        self.assertEqual(self.a.send(path, data, **headers)[0], 200)
        self.assertEqual(self.a.send(path, data, **headers)[0], 409)

    def test_response_revision_is_reusable(self):
        self.a.login()
        h = {"Authorization": "Bearer " + self.a.token}
        self.a.send("/api/v1/preferences", dict(event="compact", revision=0), **h)
        path = "/api/v1/shipments/SHP-000001"
        _, body = self.a.send(path, dict(event="dispatch", revision=0), **h)
        version = json.loads(body)
        self.assertEqual(version, {"revision": 1, "world_revision": 2})
        code, _ = self.a.send(
            path, dict(event="deliver", revision=version["revision"]), **h
        )
        self.assertEqual(code, 200)

    def test_nested_paths_cannot_write(self):
        self.a.login()
        for prefix in ("/api/v1", "/admin"):
            path = prefix + "/shipments/extra/SHP-000001"
            form = dict(event="dispatch", revision=0, csrf=self.a.csrf)
            code, _ = self.a.send(path, form, **{"X-CSRF-Token": self.a.csrf})
            self.assertEqual(code, 404)
        self.assertEqual(self.cfg["store"].view(1)["revision"], 0)
