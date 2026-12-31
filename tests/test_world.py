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
