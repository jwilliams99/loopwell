"""Generated businesses share authenticated workflows and a single revision."""

import json
import unittest
from unittest.mock import patch

import test_accounts

from artexpit import business, content, persona, server
from artexpit.storage import Store

BOARD = "/admin/dispatch/"
LEDGER = "/admin/billing/"
SHIPMENT = BOARD + "SHP-000001"
INVOICE = LEDGER + "INV-000001"
ORDER = "/admin/orders/ORD-000001"


class LinkedApplications(unittest.TestCase):
    def setUp(self):
        test_accounts.Accounts.setUp(self)
        self.business = business.generate(
            dict(industry="wholesale", size="small", complexity="busy", seed="a" * 16)
        )
        self.enterContext(patch.object(persona, "BUSINESS", self.business))
        self.restart()

    def restart(self):
        self.cfg["store"] = Store(
            self.root, self.business.scope, content.model_for(self.cfg)
        )
        self.a.sessions = self.b.sessions = server.Sessions(900, 100)

    def page(self, path, client=None):
        status, body = (client or self.a).send(path)
        self.assertEqual(status, 200, path)
        return body.decode()

    def test_default_and_anonymous(self):
        for path in (BOARD, LEDGER, SHIPMENT, INVOICE):
            self.assertEqual(self.a.send(path)[0], 302)
        self.a.login()
        self.assertIn(".board", self.page("/static/css/applications.css"))
        with patch.object(persona, "BUSINESS", None):
            self.assertEqual(self.a.send("/static/css/applications.css")[0], 404)
            self.assertNotIn(BOARD, self.page("/admin/"))
            for path in (BOARD, LEDGER, SHIPMENT, INVOICE):
                self.assertEqual(self.a.send(path)[0], 404)
            self.assertEqual(
                self.a.send(
                    SHIPMENT, dict(event="dispatch", csrf=self.a.csrf, revision=0)
                )[0],
                403,
            )

    def test_all_industries_and_linked_records(self):
        for industry in business.INDUSTRIES:
            with self.subTest(industry=industry), patch.object(
                persona,
                "BUSINESS",
                business.generate(
                    dict(
                        industry=industry,
                        size="small",
                        complexity="standard",
                        seed="b" * 16,
                    )
                ),
            ) as definition:
                model = content.model_for(self.cfg)
                self.cfg["store"] = Store(self.root, definition.scope, model)
                client = test_accounts.Browser(self.cfg, server.Sessions(900, 40))
                with patch.dict(server._ATTEMPTS, clear=True):
                    client.login()

                def get(path):
                    return self.page(path, client)

                home = get("/admin/")
                for link in (BOARD, LEDGER):
                    self.assertIn(link, home)
                order = json.loads(get("/api/v1/orders/ORD-000001"))
                customer = model.get("customers", order["customer_id"])
                operations = get(ORDER)
                self.assertIn(SHIPMENT, operations)
                self.assertIn(INVOICE, operations)
                self.assertIn(SHIPMENT, get(BOARD))
                self.assertIn(INVOICE, get(LEDGER))
                for path, other in ((SHIPMENT, INVOICE), (INVOICE, SHIPMENT)):
                    page = get(path)
                    for value in (
                        definition.company,
                        order["goods"],
                        customer["name"],
                        ORDER,
                        other,
                    ):
                        self.assertIn(value, page)
                    self.assertEqual(page, get(path))
                invoice = get(INVOICE)
                self.assertIn("PAY-000001", invoice)
                self.assertIn("Settled", invoice)
                self.assertIn(f"USD {order['amount_cents']/100:,.2f}", invoice)
                self.assertNotIn("<form", invoice)

    def test_later_details_return_to_their_own_page(self):
        self.a.login()
        for path, key in ((BOARD, "SHP-000013"), (LEDGER, "INV-000013")):
            self.assertEqual(self.page(path).count("href='?page=2'"), 2)
            detail = self.page(path + key)
            self.assertIn(f"href='{path}?page=2'", detail)
            self.assertIn("aria-current='location'", detail)

    def test_paging_and_noncanonical_paths(self):
        self.a.login()
        for path, prefix in ((BOARD, "SHP"), (LEDGER, "INV")):
            self.assertIn("?page=2", self.page(path))
            last = self.page(path + "?page=6")
            self.assertIn("?page=5", last)
            self.assertNotIn("?page=7", last)
            self.assertIn(prefix + "-000072", last)
            self.assertNotIn(prefix + "-000001", last)
            for tail in (
                "?page=7",
                "?page=0",
                "?page=2&page=3",
                "?page=&page=2",
                "?page=",
                "?page=wrong",
                "?page=" + "1" * 5000,
                "ORD-000001",
                "extra/" + prefix + "-000001",
                prefix + "-000073",
                prefix + "-1",
                "<script>",
            ):
                self.assertEqual(self.a.send(path + tail)[0], 404, tail[:24])

    def test_blank_and_duplicate_fields_never_commit(self):
        self.a.login()
        form = dict(event="cancel", revision=0, csrf=self.a.csrf)
        for field in ("event", "extra", "revision", "csrf"):
            with self.subTest(field=field):
                fields = [*form.items(), (field, "")]
                self.assertEqual(self.a.send(SHIPMENT, fields)[0], 400)
                self.assertEqual(self.cfg["store"].view(1)["revision"], 0)

    def test_cancellation_requires_a_distinct_control(self):
        self.a.login()
        page = self.page(SHIPMENT)
        self.assertIn("<summary>Cancel shipment</summary>", page)
        self.assertIn("Confirm cancellation", page)
        status, _ = self.a.send(
            SHIPMENT, dict(event="cancel", revision=0, csrf=self.a.csrf)
        )
        self.assertEqual(status, 302)
        for path in (SHIPMENT, BOARD, INVOICE):
            self.assertIn("Cancelled", self.page(path))
        self.assertNotIn("<form", self.page(SHIPMENT))
        self.assertIn("Settled", self.page(INVOICE))

    def test_dispatch_changes_reach_billing_and_operations(self):
        self.a.login()
        self.b.login()
        self.assertIn(f"action='{SHIPMENT}'", self.page(SHIPMENT))
        self.assertNotIn("<form", self.page(SHIPMENT, self.b))
        form = dict(event="dispatch", revision=0)
        self.assertEqual(self.a.send(SHIPMENT, form)[0], 403)
        self.assertEqual(self.b.send(SHIPMENT, dict(form, csrf=self.b.csrf))[0], 403)
        form["csrf"] = self.a.csrf
        for path in (
            BOARD + "preferences",
            BOARD + "extra/SHP-000001",
            BOARD + "INV-000001",
            BOARD + "SHP-999999",
            INVOICE,
        ):
            self.assertIn(self.a.send(path, form)[0], (403, 404))
        self.assertEqual(self.cfg["store"].view(1)["revision"], 0)
        self.assertEqual(self.a.send(SHIPMENT, form)[0], 302)
        status, body = self.a.send(SHIPMENT, form)
        self.assertEqual(status, 409)
        self.assertIn(b"Reload shipment", body)
        self.assertIn(SHIPMENT.encode(), body)
        self.assertIn("In transit", self.page(INVOICE, self.b))
        self.assertIn("in_transit", self.page(ORDER))
        self.assertIn("in_transit", self.page("/api/v1/shipments/SHP-000001"))
        self.restart()
        self.a.login()
        self.assertIn("In transit", self.page(SHIPMENT))
        self.assertEqual(
            self.a.send(
                "/admin/shipments/SHP-000001",
                dict(event="deliver", revision=1, csrf=self.a.csrf),
            )[0],
            302,
        )
        for path in (INVOICE, SHIPMENT):
            self.assertIn("Delivered", self.page(path))
        self.assertNotIn("<form", self.page(SHIPMENT))
        self.assertIn("Settled", self.page(INVOICE))
        self.assertEqual(len(self.cfg["store"].view(1)["history"]), 2)
