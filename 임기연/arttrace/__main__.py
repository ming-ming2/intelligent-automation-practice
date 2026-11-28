"""Run the local ARTTRACE console or ingest a Getty CSV."""

import argparse
from pathlib import Path

import uvicorn

from .app import create_app
from .ledger import ingest
from .planner import configured_planner


def main():
    parser = argparse.ArgumentParser(prog="arttrace")
    parser.add_argument("--data-dir", type=Path, default=Path(".arttrace"))
    commands = parser.add_subparsers(dest="command", required=True)
    load_csv = commands.add_parser("ingest")
    load_csv.add_argument("csv", type=Path)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    active = args.data_dir / "active-snapshot.txt"
    if args.command == "ingest":
        identifier = ingest(args.csv, args.data_dir / "snapshots")
        active.write_text(identifier, encoding="utf-8")
        print(identifier)
    else:
        if not active.is_file():
            parser.error("Run the ingest command with the Knoedler CSV first.")
        uvicorn.run(
            create_app(args.data_dir, active.read_text(encoding="utf-8").strip(), configured_planner()),
            host="127.0.0.1", port=args.port,
        )


if __name__ == "__main__":
    main()
