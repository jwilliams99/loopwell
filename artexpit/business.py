"""Versioned, data-only configuration for one fictional operations business."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

from .inputs import read_file, unique_fields


class Sector(NamedTuple):
    company: str
    application: str
    navigation: str
    job: str
    goods: tuple[str, ...]


INDUSTRIES = {
    "freight": Sector(
        "Freight",
        "Dispatch",
        "Freight bookings",
        "manifest-verify",
        ("Pallet freight", "Crated equipment", "Parcel consignment"),
    ),
    "wholesale": Sector(
        "Wholesale",
        "Trade Desk",
        "Trade orders",
        "stock-allocation",
        ("Packaging rolls", "Display cartons", "Warehouse labels"),
    ),
    "manufacturing": Sector(
        "Manufacturing",
        "Plant Operations",
        "Production orders",
        "batch-inspection",
        ("Bearing housings", "Drive shafts", "Mounting brackets"),
    ),
}
SIZES = {"small": 12, "medium": 60, "large": 240}
VOLUME = {"quiet": 1, "standard": 3, "busy": 6}


def choices():
    return {
        "industry": list(INDUSTRIES),
        "size": list(SIZES),
        "complexity": list(VOLUME),
    }


def _seed(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{16}", value):
        raise ValueError("expected 16 lower-case hexadecimal seed digits")
    return value


@dataclass(frozen=True)
class Definition:
    version: int
    industry: str
    size: str
    complexity: str
    seed: str

    def __post_init__(self):
        if type(self.version) is not int or self.version != 1:
            raise ValueError("expected business version 1")
        _seed(self.seed)
        for field, allowed in choices().items():
            if getattr(self, field) not in allowed:
                raise ValueError(f"invalid business {field}")

    @property
    def identity(self):
        encoded = json.dumps(
            asdict(self), sort_keys=True, separators=(",", ":")
        ).encode()
        return hashlib.sha256(b"loopwell-business:" + encoded).hexdigest()

    @property
    def scope(self):
        return "business-" + self.identity[:32]

    @property
    def sector(self):
        return INDUSTRIES[self.industry]

    @property
    def employees(self):
        return SIZES[self.size]

    @property
    def orders(self):
        return self.employees * VOLUME[self.complexity]

    @property
    def name(self):
        prefixes = (
            "Alder",
            "Birch",
            "Cedar",
            "Dun",
            "Ever",
            "Fern",
            "Glen",
            "Hart",
            "Iron",
            "Kestrel",
            "Larch",
            "Mere",
            "Nor",
            "Oak",
            "Pine",
            "West",
        )
        endings = (
            "bank",
            "bridge",
            "brook",
            "crest",
            "den",
            "field",
            "ford",
            "gate",
            "haven",
            "hill",
            "hurst",
            "mere",
            "port",
            "ridge",
            "stone",
            "vale",
        )
        return prefixes[int(self.seed[0], 16)] + endings[int(self.seed[1], 16)]

    @property
    def domain(self):
        return self.name.lower() + ".internal"

    @property
    def company(self):
        return f"{self.name} {self.sector.company}"

    @property
    def application(self):
        return f"{self.name} {self.sector.application}"

    @property
    def colour(self):
        return ("#155865", "#703950", "#384e87", "#315b36")[int(self.seed[2], 16) % 4]


def validate(data):
    if not isinstance(data, dict) or data.keys() != {"version", "seed", *choices()}:
        raise ValueError("invalid business definition fields")
    return Definition(**data)


def generate(options):
    catalog = choices()
    if not isinstance(options, dict) or options.keys() - {"seed", *catalog}:
        raise ValueError("unexpected generation options")
    values = dict(options)
    if "seed" not in values:
        values["seed"] = secrets.token_hex(8)
    seed = _seed(values["seed"])
    for field, allowed in catalog.items():
        if field not in values:
            digest = hashlib.sha256(f"{field}:{seed}".encode()).digest()
            values[field] = allowed[int.from_bytes(digest[:4], "big") % len(allowed)]
    return validate({"version": 1, **values})


def load(path: Path):
    try:
        return validate(
            json.loads(read_file(path).decode(), object_pairs_hook=unique_fields)
        )
    except (ValueError, OSError, RecursionError):
        raise ValueError("cannot read business definition") from None
