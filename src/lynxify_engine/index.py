"""Index a limited folder. Synchronization never starts a Navidrome scan."""

import argparse
import fcntl
import getpass
import json
import sys
import time
from contextlib import closing
from pathlib import Path

from .catalog import connect, summary
from .library import poll
from .navidrome import Client, sync


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["once", "watch", "status"])
    p.add_argument("--folder", required=True, help="Relative subfolder below /music")
    p.add_argument("--model", default="discogs-effnet-bs64-1:segments-v1")
    p.add_argument(
        "--navidrome", metavar="USER", help="Prompt for a Navidrome account password"
    )
    p.add_argument("--accept-removals", action="store_true")
    args = p.parse_args()
    folder = Path(args.folder)
    if folder.is_absolute() or ".." in folder.parts or not folder.parts:
        p.error("Choose a specific library subfolder")
    if args.accept_removals and args.command != "once":
        p.error("Explicit removals require once")
    root = Path("/music") / folder
    if root.resolve() != root:
        p.error("Symlinked folders are unsupported")
    client = None
    if args.navidrome:
        if not sys.stdin.isatty():
            p.error("Live matching requires an interactive terminal")
        client = Client(
            "http://navidrome:4533",
            args.navidrome,
            getpass.getpass("Navidrome password: "),
        )
    data = Path("/data") / folder
    data.mkdir(parents=True, exist_ok=True)
    with (
        (data / "index.lock").open("a") as lock,
        closing(connect(data / "catalog.db")) as db,
    ):
        if args.command == "status":
            print(json.dumps(summary(db)))
            return
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            try:
                poll(db, root, args.model, allow_removal=args.accept_removals)
                if args.command == "once":
                    time.sleep(10)
                    poll(db, root, args.model, allow_removal=args.accept_removals)
                if client:
                    sync(db, client, folder.as_posix())
                print(json.dumps(summary(db)), flush=True)
            except OSError as exc:
                if args.command == "once":
                    raise
                print(f"Index deferred: {exc}", flush=True)
            if args.command == "once":
                break
            time.sleep(5)


if __name__ == "__main__":
    main()
