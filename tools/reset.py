"""Clear one stopped simulation's fictional state. Preserve all keys and logs."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artexpit import content, server, storage  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm", required=True, help="Exact configured simulation ID"
    )
    args = parser.parse_args()
    cfg = server._config()
    if args.confirm != cfg["simulation"]:
        parser.error("confirmation does not match SIMULATION_ID")
    if not (cfg["state"] / f"world-{args.confirm}.sqlite3").is_file():
        parser.error("simulation does not exist")
    store = storage.Store(
        cfg["state"], args.confirm, content.model_for(cfg), cfg["db_pages"]
    )
    store.reset()
    print(f"Cleared simulation {store.scope}")


if __name__ == "__main__":
    main()
