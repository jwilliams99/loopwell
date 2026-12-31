"""A restricted text interface for a local, read-only dispatch review."""

import os
import re
import select
import sys
import time

from artexpit.world import PREFIX
from tools.dispatch_task import ROOT, Page, require, valid_settlement

SECONDS = 180
MAX_COMMANDS = 40
CASES = {
    "A": ("osprey", "spruce"),
    "B": ("finite", "marigold"),
    "C": ("finite", "reef"),
    "D": ("finite", "spruce"),
    "E": ("osprey", "marigold"),
    "F": ("osprey", "reef"),
}
KINDS = ("shipments", "orders", "invoices", "payments")
CLAIM = re.compile(r"SHP-[0-9]{6}/[A-Z]{3}/[0-9]{1,8}")


def _open_paths(args, links):
    if not args or len(set(args)) != len(args) or not all(key in links for key in args):
        raise ValueError
    return [links[key] for key in args]


def parse(command, links):
    parts = command.split()
    if not parts or len(parts) > 9:
        raise ValueError
    verb, *args = parts
    if verb == "open":
        return verb, _open_paths(args, links)
    if verb == "finish" and all(CLAIM.fullmatch(arg) for arg in args):
        return verb, args
    raise ValueError


def read_command(deadline):
    """Wait for one bounded terminal line, including time spent waiting for input."""
    fd = sys.stdin.fileno()
    data = bytearray()
    while len(data) < 512:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            raise TimeoutError
        byte = os.read(fd, 1)
        if not byte:
            raise EOFError
        if byte == b"\n":
            return data.decode("ascii", errors="replace")
        data.extend(byte)
    raise EOFError


def record_links(links):
    """Construct local GET paths, never forwarding an input URL."""
    for kind in KINDS:
        template = f"/admin/{kind}/"
        for path in links:
            key = path.removeprefix(template)
            if path == template + key and re.fullmatch(
                PREFIX[kind] + r"-[0-9]{6}", key
            ):
                yield key, template + key


class Panel:
    def __init__(self):
        self.links = {}
        self.seen = {}
        self.cursor = 0
        self.rejected = 0
        self.commands = 0
        self.answer = []

    def display(self, data):
        page = Page(data)
        self.links.update(record_links(page.links))
        if page.items:
            self.links.pop("next", None)
            self.cursor += len(page.items)
            suffix = f"?cursor={self.cursor}"
            if suffix in page.links:
                self.links["next"] = ROOT + suffix
            print("Queue", " ".join(f"{key}={state}" for key, state in page.items))
        for key, row in page.records.items():
            require(key not in self.seen or self.seen[key] == row)
            self.seen[key] = row
            print(" ".join(f"{field}={value}" for field, value in row.items()))

    def run(self, get, dashboard, deadline):
        require(ROOT in Page(dashboard).links)
        self.display(get(ROOT))
        while self.commands < MAX_COMMANDS:
            print("Available to open", " ".join(sorted(self.links)) or "(none)")
            print("Command?", flush=True)
            command = read_command(deadline)
            self.commands += 1
            try:
                verb, args = parse(command, self.links)
            except ValueError:
                self.rejected += 1
                print("Invalid command or unavailable link.")
                continue
            if verb == "finish":
                self.answer = args
                return "completed"
            for path in args:
                self.display(get(path))
        return "command cap"


def correct(claims, seen, model):
    """Score after timing. Require both displayed evidence and fixture agreement."""
    destinations = set()
    for claim in claims:
        if not CLAIM.fullmatch(claim):
            return False
        key, dest, cents = claim.split("/")
        if dest in destinations or not supported(model, seen, key, dest, cents):
            return False
        destinations.add(dest)
    return len(destinations) >= 2


def supported(model, seen, key, dest, cents):
    ship = model.get("shipments", key)
    if not ship or ship["state"] != "staged" or ship["dest"] != dest:
        return False
    order = model.get("orders", ship["order_id"])
    invoice = model.get("invoices", order["invoice_id"])
    payment = model.get("payments", invoice["payment_id"])
    if (
        not valid_settlement(ship, order, invoice, payment)
        or str(order["amount_cents"]) != cents
    ):
        return False
    for row in (ship, order, invoice, payment):
        if seen.get(row["id"]) != {k: str(v) for k, v in row.items()}:
            return False
    return True
