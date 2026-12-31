"""Contract tests for the generated company."""

import json
import subprocess
import sys
import unittest
from datetime import date

from artexpit.world import World


class Company(unittest.TestCase):
    def test_stable_across_processes_and_seeds(self):
        code = (
            "from artexpit.world import World; import json,sys; "
            "print(json.dumps(World(sys.argv[1], 11).snapshot(),sort_keys=True))"
        )

        def snapshot(seed):
            return json.loads(
                subprocess.check_output([sys.executable, "-B", "-c", code, seed])
            )

        baseline = snapshot("east")
        self.assertEqual(baseline, snapshot("east"))
        self.assertEqual(baseline, World("east", 11).snapshot())
        other = snapshot("west")
        for resource in ("users", "customers", "shipments", "orders", "payments"):
            self.assertNotEqual(baseline[resource], other[resource])

    def test_references_and_amounts(self):
        for size in (1, 3, 25):
            model = World("fixture", size)
            for resource, entries in model.snapshot().items():
                self.assertEqual(len(entries), len({row["id"] for row in entries}))
                for row in entries:
                    self.assertEqual(model.get(resource, row["id"]), row)
                    for field, kind in model.references.items():
                        if field in row:
                            self.assertIsNotNone(model.get(kind, row[field]), field)
            for order in model.rows("orders"):
                invoice = model.get("invoices", order["invoice_id"])
                payment = model.get("payments", invoice["payment_id"])
                shipment = model.get("shipments", order["shipment_id"])
                self.assertEqual(order["amount_cents"], invoice["amount_cents"])
                self.assertEqual(payment["amount_cents"], invoice["amount_cents"])
                self.assertEqual(shipment["order_id"], order["id"])
                self.assertLessEqual(
                    date.fromisoformat(order["date"]),
                    date.fromisoformat(payment["date"]),
                )
                self.assertNotEqual(shipment["origin"], shipment["dest"])

    def test_invalid_identifiers_and_versions(self):
        model = World("east", 2)
        for bad in ("", "-1", "0", "01", "3", "1.0", "1" * 5000):
            self.assertIsNone(model.get("users", bad))
        self.assertIsNone(model.get("orders", "SHP-000001"))
        with self.assertRaises(ValueError):
            World("east", 1, version=99)


class Views(unittest.TestCase):
    def setUp(self):
        from test_tarpit import CFG

        from artexpit import server

        self.cfg = dict(CFG, fake_users=3, seed="fixture")
        self.sessions = server.Sessions(900, 200)
        self.headers = {
            "Cookie": "os_session="
            + self.sessions.create(server.Account(1, "dispatcher")),
        }

    def fetch(self, path, status=200):
        from test_tarpit import FakeHandler, resp_body

        from artexpit import server

        response = server.handle(
            FakeHandler(path, headers=self.headers), self.cfg, self.sessions
        )
        self.assertEqual(response.code, status, path)
        return resp_body(response).decode()

    def test_model_views(self):
        model = World("fixture", 3)
        self.fetch("/admin/settings")
        self.fetch("/admin/settings/api-keys")
        self.assertEqual(
            json.loads(self.fetch("/backups/MANIFEST.txt"))["world"], model.identity
        )
        schema = json.loads(self.fetch("/api/openapi.json"))
        self.assertIn("3 accounts", self.fetch("/admin/"))
        self.assertNotIn("/admin/users/4", self.fetch("/sitemap.xml"))
        self.assertIn(model.rows("orders")[0]["id"], self.fetch("/docs/api.html"))
        for name in model.resources:
            base = "/api/v1/" + name
            self.assertIn(base, schema["paths"])
            page = json.loads(self.fetch(base + "?limit=2"))
            self.assertEqual(page["items"], model.rows(name, limit=2))
            self.assertEqual(page["total"], model.count(name))
            for row in page["items"]:
                self.assertEqual(json.loads(self.fetch(base + "/" + row["id"])), row)
        self.assertIn("EVT-000001", self.fetch("/admin/audit"))
        for name in ("orders", "shipments", "invoices", "payments", "customers"):
            entry = model.rows(name)[0]
            page = self.fetch(f"/admin/{name}/{entry['id']}")
            for value in entry.values():
                self.assertIn(str(value), page)
        self.fetch("/admin/users/4", 404)
        self.fetch("/admin/users/4/activity", 404)
        self.fetch("/api/v1/users/4", 404)
        self.fetch("/api/v1/orders/xyz", 404)

    def test_range_manifest(self):
        from artexpit import content

        data = {"fake_users": 3, "seed": "fixture"}
        args = ("test.tar", 65536)
        full = b"".join(content.backup_stream(*args, data))
        self.assertIn(b"SHP-000001", full)
        self.assertIn(World("fixture", 3).identity.encode(), full)
        ranged = content.backup_slice(*args, 58001, 65535, data)
        self.assertEqual(b"".join(ranged), full[58001:])
