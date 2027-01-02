"""Create a reusable business definition or preview its baseline offline."""

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from . import business
from .world import World


def labels():
    return {
        "industry": {key: value.company for key, value in business.INDUSTRIES.items()},
        "size": {
            key: f"{key.title()} · {count} employees"
            for key, count in business.SIZES.items()
        },
        "complexity": {
            key: f"{key.title()} · {count} {'order' if count == 1 else 'orders'} per employee"
            for key, count in business.VOLUME.items()
        },
    }


def preview(definition: business.Definition):
    model = World.from_definition(definition)
    order = model.rows("orders", limit=1)[0]
    return dict(
        definition=asdict(definition),
        identity=model.identity,
        company=definition.company,
        application=definition.application,
        domain=definition.domain,
        colour=definition.colour,
        navigation=definition.sector.navigation,
        counts={kind: model.count(kind) for kind in model.resources},
        employees=model.rows("users", limit=3),
        order=order,
        customer=model.get("customers", order["customer_id"]),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser(
        "create",
        help="write a new file, randomising omitted choices",
        argument_default=argparse.SUPPRESS,
    )
    create.add_argument("path", type=Path)
    for field, allowed in business.choices().items():
        create.add_argument("--" + field, choices=allowed)
    create.add_argument("--seed", help="16 lower-case hexadecimal digits")
    commands.add_parser("preview", help="print a bounded JSON preview").add_argument(
        "path", type=Path
    )
    args = vars(parser.parse_args(argv))
    path = args.pop("path")
    try:
        if args.pop("command") == "preview":
            print(json.dumps(preview(business.load(path)), indent=2, sort_keys=True))
            return
        definition = business.generate(args)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.write(
                json.dumps(asdict(definition), indent=2, sort_keys=True) + "\n"
            )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
