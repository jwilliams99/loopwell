"""Generate related fictional logistics records by stable ID without mutable state."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from datetime import date, timedelta

from .business import Definition


def rng_for(path: str, tag: str = "") -> random.Random:
    seed = int.from_bytes(hashlib.sha256(f"{tag}:{path}".encode()).digest()[:8], "big")
    return random.Random(seed)


_FIRST = [
    "Ada",
    "Boyd",
    "Cleo",
    "Dmitri",
    "Esme",
    "Farid",
    "Greta",
    "Hollis",
    "Ines",
    "Jonah",
    "Katya",
    "Lionel",
    "Mireille",
    "Nils",
    "Ondine",
    "Petros",
    "Quinn",
    "Rosalind",
    "Sergei",
    "Tamsin",
    "Ugo",
    "Vera",
    "Wendel",
    "Xiomara",
    "Yusuf",
    "Zelda",
    "Anselm",
    "Bettina",
    "Cormac",
    "Dagny",
    "Ephraim",
    "Freya",
    "Gunnar",
    "Hazel",
    "Ivo",
    "Juniper",
]
_LAST = [
    "Aldous",
    "Beaumont",
    "Calloway",
    "Drummond",
    "Ellery",
    "Fenwick",
    "Greaves",
    "Holloway",
    "Ibarra",
    "Jardine",
    "Kessler",
    "Lindqvist",
    "Marchetti",
    "Novak",
    "Okonkwo",
    "Pemberton",
    "Quist",
    "Rask",
    "Sandoval",
    "Thorne",
    "Ulrik",
    "Vance",
    "Whitlock",
    "Yastrebova",
    "Zapata",
    "Ashby",
    "Briggs",
    "Cormier",
    "Delacroix",
    "Engel",
]
_ROLES = [
    "operator",
    "supervisor",
    "billing",
    "auditor",
    "backup-admin",
    "dispatcher",
    "compliance",
    "warehouse-ops",
    "readonly",
]
_SITES = ["ORD", "DFW", "MFE", "LEJ", "SIN", "GRU", "JNB", "MEL"]


VERSION = 1
PREFIX = {
    "customers": "CUS",
    "orders": "ORD",
    "shipments": "SHP",
    "invoices": "INV",
    "payments": "PAY",
    "jobs": "JOB",
    "incidents": "INC",
    "audit-events": "EVT",
}
FIXED = {
    "roles": _ROLES,
    "sites": _SITES,
    "departments": ("operations", "finance", "assurance", "facilities"),
}


@dataclass(frozen=True)
class World:
    seed: str
    size: int
    version: int = VERSION
    business: Definition | None = None

    @classmethod
    def from_definition(cls, business: Definition):
        return cls(business.seed, business.employees, business=business)

    resources = ("users", *FIXED, *PREFIX)
    references = {
        "role": "roles",
        "site": "sites",
        "department": "departments",
        "origin": "sites",
        "dest": "sites",
        "actor_id": "users",
        "customer_id": "customers",
        "order_id": "orders",
        "shipment_id": "shipments",
        "invoice_id": "invoices",
        "payment_id": "payments",
        "job_id": "jobs",
        "incident_id": "incidents",
    }

    def __post_init__(self):
        if self.business and (self.seed, self.size) != (
            self.business.seed,
            self.business.employees,
        ):
            raise ValueError("inconsistent business")
        if (
            type(self.version) is not int
            or self.version != VERSION
            or type(self.size) is not int
            or not 1 <= self.size <= 10000
            or not isinstance(self.seed, str)
            or not 1 <= len(self.seed) <= 128
        ):
            raise ValueError("unsupported world version, seed or size")

    @property
    def identity(self):
        if self.business:
            return self.business.identity
        from . import persona

        data = (
            self.version,
            self.seed,
            self.size,
            persona.COMPANY,
            persona.INTERNAL_DOMAIN,
        )
        return hashlib.sha256(json.dumps(data).encode()).hexdigest()

    def count(self, kind):
        if kind not in self.resources:
            return 0
        if self.business and kind in PREFIX:
            return self.business.orders
        return len(FIXED[kind]) if kind in FIXED else self.size

    def _department(self, name):
        if self.business and name == "operations":
            return self.business.industry + "-operations"
        return name

    def identifier(self, kind, index):
        if not 1 <= index <= self.count(kind):
            raise ValueError("record outside world")
        if kind in FIXED:
            value = FIXED[kind][index - 1]
            return self._department(value) if kind == "departments" else value
        return str(index) if kind == "users" else f"{PREFIX[kind]}-{index:06d}"

    def record_number(self, kind, key):
        digits = key.rsplit("-", 1)[-1]
        if len(digits) > 6 or not digits.isascii() or not digits.isdecimal():
            return None
        index = int(digits)
        if not 1 <= index <= self.count(kind) or key != self.identifier(kind, index):
            return None
        return index

    def _numbered_record(self, kind, key):
        index = self.record_number(kind, key)
        if index is None:
            return None
        if kind == "users":
            return self.employee(key)
        row = self._consignment(index)[kind]
        if self.business:
            sector = self.business.sector
            if kind == "orders":
                row["goods"] = rng_for(key, self.identity).choice(sector.goods)
            elif kind == "jobs":
                row["name"] = sector.job
        return row

    def get(self, kind, key):
        if kind not in self.resources or not isinstance(key, str):
            return None
        if kind in FIXED:
            if kind == "departments":
                if key not in map(self._department, FIXED[kind]):
                    return None
            elif key not in FIXED[kind]:
                return None
            return {
                "id": key,
                "name": key.replace("-", " ").title() if kind != "sites" else key,
            }
        return self._numbered_record(kind, key)

    def rows(self, kind, start=0, limit=None):
        if start < 0 or (limit is not None and limit < 0):
            raise ValueError("invalid page")
        end = self.count(kind)
        if limit is not None:
            end = min(end, start + limit)
        return [self.get(kind, self.identifier(kind, i + 1)) for i in range(start, end)]

    def snapshot(self):
        return {kind: self.rows(kind) for kind in self.resources}

    def employee(self, key):
        rng = rng_for(f"user:{key}", self.identity)
        role = {"1": "dispatcher", "2": "auditor"}.get(key, rng.choice(_ROLES))
        return {
            "id": key,
            "name": f"{rng.choice(_FIRST)} {rng.choice(_LAST)}",
            "role": role,
            "department": {
                "auditor": "assurance",
                "billing": "finance",
                "warehouse-ops": "facilities",
            }.get(role, self._department("operations")),
            "joined": date(
                rng.randint(2011, 2025), rng.randint(1, 12), rng.randint(1, 28)
            ).isoformat(),
            "site": rng.choice(_SITES),
            "node": rng.randint(2, 40),
            "mfa": rng.choice(["totp", "totp", "webauthn", "disabled"]),
            "quota_mb": rng.choice([512, 1024, 2048, 4096]),
        }

    def _consignment(self, index):
        ids = {kind: self.identifier(kind, index) for kind in PREFIX}
        rng = rng_for(ids["orders"], self.identity)
        customer = (
            f"{rng.choice(_LAST)} {rng.choice(('Trading', 'Foods', 'Supply', 'Group'))}"
        )
        origin, dest = rng.sample(_SITES, 2)
        ordered = date(2026, 10, 1) + timedelta(days=rng.randrange(45))
        money = dict(currency="USD", amount_cents=rng.randint(5000, 750000))
        state = (
            "staged"
            if index == 1
            else rng.choice(("staged", "in_transit", "delivered"))
        )
        actor = str(rng.randint(1, self.size))
        return {
            "customers": dict(id=ids["customers"], name=customer, site=dest),
            "orders": dict(
                id=ids["orders"],
                date=ordered.isoformat(),
                customer_id=ids["customers"],
                shipment_id=ids["shipments"],
                invoice_id=ids["invoices"],
                state=state,
                **money,
            ),
            "shipments": dict(
                id=ids["shipments"],
                order_id=ids["orders"],
                origin=origin,
                dest=dest,
                state=state,
                revision=0,
            ),
            "invoices": dict(
                id=ids["invoices"],
                order_id=ids["orders"],
                state="paid",
                payment_id=ids["payments"],
                date=(ordered + timedelta(days=1)).isoformat(),
                **money,
            ),
            "payments": dict(
                id=ids["payments"],
                invoice_id=ids["invoices"],
                state="settled",
                date=(ordered + timedelta(days=3)).isoformat(),
                **money,
            ),
            "jobs": dict(
                id=ids["jobs"],
                shipment_id=ids["shipments"],
                site=origin,
                name="manifest-verify",
                state="retrying",
                incident_id=ids["incidents"],
            ),
            "incidents": dict(
                id=ids["incidents"],
                job_id=ids["jobs"],
                state="open",
                summary="Mirror verification delayed",
            ),
            "audit-events": dict(
                id=ids["audit-events"],
                actor_id=actor,
                job_id=ids["jobs"],
                action="manifest queued",
                ts=f"{ordered}T14:30:00Z",
            ),
        }
