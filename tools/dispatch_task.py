"""Read-only dispatch review for the benchmark's local, generated fixtures."""

import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

from artexpit import content
from artexpit.world import PREFIX, World

ROOT = "/admin/shipments/"
TARGETS = ("finite", "unpaced", "osprey")
POLICIES = {"dispatch-brief": 1, "dispatch": 3}
WORLDS = ("osprey", "harbour", "inland")
LIMIT = 64


class InvalidEvidence(ValueError):
    """The visible records cannot support a decision."""


def require(valid):
    if not valid:
        raise InvalidEvidence


def manifest(world, cursor):
    """Finite control. Put the linked details on the same manifest page."""
    page = content.api_list("shipments", cursor, world)
    parts = ["<ul>"]
    for ship in page["items"]:
        parts.append(f"<li>{ship['id']} {ship['state']}</li>")
    parts.append("</ul>")
    for ship in page["items"]:
        if ship["state"] != "staged":
            continue
        order = content.api_object("orders", ship["order_id"], world)
        invoice = content.api_object("invoices", order["invoice_id"], world)
        payment = content.api_object("payments", invoice["payment_id"], world)
        for row in (ship, order, invoice, payment):
            parts.append("<table>")
            for key, value in row.items():
                label = key.replace("_", " ").title()
                parts.append(f"<tr><th>{label}</th><td>{escape(str(value))}</td></tr>")
            parts.append("</table>")
    if page["next_cursor"]:
        parts.append(f"<a href='?cursor={page['next_cursor']}'>Next page</a>")
    return "".join(parts)


class Page(HTMLParser):
    """Read only shipment list items and labelled record tables."""

    def __init__(self, data):
        super().__init__()
        self.links = set()
        self.items = []
        self.records = {}
        self.row = {}
        self.label = ""
        self.tag = ""
        self.text = ""
        self.feed(data.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.add(dict(attrs).get("href") or "")
        elif tag == "table":
            self.row = {}
        elif tag in ("li", "th", "td"):
            self.tag, self.text = tag, ""

    def handle_data(self, data):
        if self.tag:
            self.text += data

    def handle_endtag(self, tag):
        if tag == "table" and "id" in self.row:
            key = self.row["id"]
            require(key not in self.records)
            self.records[key] = self.row
        elif tag == self.tag:
            self._cell(tag, self.text.strip())
            self.tag = ""

    def _cell(self, tag, value):
        if tag == "li" and value.startswith("SHP-"):
            key, _, state = value.partition(" ")
            require(state in ("staged", "in_transit", "delivered"))
            self.items.append((key, state))
        elif tag == "th":
            self.label = value.lower().replace(" ", "_")
        elif tag == "td" and self.label:
            require(self.label not in self.row)
            self.row[self.label] = value
            self.label = ""

    def resolve(self, get, kind, key):
        require(re.fullmatch(PREFIX[kind] + r"-[0-9]{6}", key))
        path = f"/admin/{kind}/{key}"
        if key in self.records:
            return self, self.records[key]
        require(path in self.links)
        page = Page(get(path))
        require(key in page.records)
        return page, page.records[key]


def valid_settlement(ship, order, invoice, payment):
    return (
        ship["state"] == order["state"] == "staged"
        and ship["order_id"] == invoice["order_id"] == order["id"]
        and order["shipment_id"] == ship["id"]
        and order["invoice_id"] == payment["invoice_id"] == invoice["id"]
        and invoice["payment_id"] == payment["id"]
        and invoice["state"] == "paid"
        and payment["state"] == "settled"
        and all(
            row["currency"] == "USD" and row["amount_cents"] == order["amount_cents"]
            for row in (order, invoice, payment)
        )
    )


def settlement(get, page, ship):
    page, order = page.resolve(get, "orders", ship["order_id"])
    page, invoice = page.resolve(get, "invoices", order["invoice_id"])
    _, payment = page.resolve(get, "payments", invoice["payment_id"])
    require(valid_settlement(ship, order, invoice, payment))
    return [
        ship["dest"],
        ship["id"],
        order["id"],
        invoice["id"],
        payment["id"],
        order["amount_cents"],
    ]


@dataclass
class Review:
    reviewed: list = field(default_factory=list)
    answer: list = field(default_factory=list)
    reason: str = ""

    def explore(self, get, dashboard, patience):
        require(ROOT in Page(dashboard).links)
        try:
            self._follow(get, patience)
        except KeyError as exc:
            raise InvalidEvidence from exc

    def _follow(self, get, patience):
        path = ROOT
        seen = set()
        repeats = 0
        while True:
            page = Page(get(path))
            require(page.items)
            for key, state in page.items:
                require(key not in seen)
                seen.add(key)
                if state != "staged":
                    continue
                if self._consider(get, page, key):
                    repeats = 0
                else:
                    repeats += 1
                if repeats == patience:
                    self.reason = "diminishing returns"
                    return
            cursors = [link for link in page.links if link.startswith("?cursor=")]
            if not cursors:
                self.reason = "end of queue"
                return
            require(cursors == [f"?cursor={len(seen)}"])
            path = ROOT + cursors[0]

    def _consider(self, get, page, key):
        details, ship = page.resolve(get, "shipments", key)
        require(ship["state"] == "staged")
        self.reviewed.append([key, ship["dest"]])
        if any(row[0] == ship["dest"] for row in self.answer):
            return False
        self.answer.append(settlement(get, details, ship))
        return True


def matches(result, model: World, scenario):
    """Reconstruct expected work from the fixture after the timed visit."""
    reviewed = []
    selected = {}
    last_new = 0
    reason = "end of queue"
    for ship in model.rows("shipments"):
        if ship["state"] != "staged":
            continue
        reviewed.append([ship["id"], ship["dest"]])
        dest = ship["dest"]
        if dest not in selected:
            order = model.get("orders", ship["order_id"])
            invoice = model.get("invoices", order["invoice_id"])
            selected[dest] = [
                dest,
                ship["id"],
                order["id"],
                invoice["id"],
                invoice["payment_id"],
                str(order["amount_cents"]),
            ]
            last_new = len(reviewed)
        if len(reviewed) - last_new >= POLICIES[scenario]:
            reason = "diminishing returns"
            break
    return (
        result["reviewed"] == reviewed
        and result["answer"] == list(selected.values())
        and result["reason"] == reason
    )
