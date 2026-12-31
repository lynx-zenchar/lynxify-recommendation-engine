"""Local, scoped worker and recommendation inspector."""

import argparse
import json
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, wait
from contextlib import closing
from pathlib import Path

from .adaptive import initialize
from .catalog import claim, connect, finish, summary
from .control import blocked, event, pulse, settings, setup
from .features import VERSION, extract, refresh_tags, save
from .governor import Governor, budget
from .library import identity, signature
from .metrics import snapshot


def process(db, root, limit, managed=False):
    setup(db)
    previous = snapshot()
    governor = Governor(min(settings(db)["threads"], budget(previous, loaded=False)))
    pool = None
    threads = 0
    try:
        for _ in range(limit):
            current = snapshot()
            rate = (current["swap_pages"] - previous["swap_pages"]) / max(
                1, current["time"] - previous["time"]
            )
            previous = current
            config = settings(db)
            if blocked(config):
                return
            target = min(
                config["threads"], budget(current, rate, loaded=pool is not None)
            )
            if current["available"] < config["reserve"] + (0 if pool else 0.8):
                target = 0
            allowed = governor.update(target, time.monotonic())
            if not allowed:
                print("Deferred under load. Remaining jobs are pending.", flush=True)
                return
            if allowed != threads:
                if pool:
                    pool.shutdown()
                threads = allowed
                pool = ProcessPoolExecutor(
                    max_workers=1,
                    initializer=initialize,
                    initargs=(threads,),
                    max_tasks_per_child=1000,
                )
            job = claim(db, VERSION)
            if not job:
                return
            path = root / job["path"]
            try:
                if path.resolve() != path or signature(path) != job["signature"]:
                    raise ValueError("Reindex changed file")
                future = pool.submit(extract, path, job["duration"])
                while not future.done():
                    if managed:
                        pulse(db, "analyzing", snapshot()["memory"])

                    wait([future], timeout=4)
                result = future.result()
                if signature(path) != job["signature"]:
                    raise ValueError("Changed during analysis")
                save(db, job, result)
                with db:
                    event(db, "Worker", "Analyzed " + path.name)
                print(json.dumps(summary(db)), flush=True)
            except (
                ValueError,
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as exc:
                finish(db, job["lease"], str(exc)[:500])
                with db:
                    event(db, "Worker", "Analysis failed for " + path.name)
                print(f"Deferred {job['path']}: {exc}", flush=True)
    finally:
        if pool:
            pool.shutdown()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["analyze", "list", "recommend"])
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--history", nargs="+", type=int)
    parser.add_argument(
        "--preferences",
        type=json.loads,
        default={},
        help="JSON object of local track IDs and 0..1 signals",
    )
    args = parser.parse_args()
    folder = args.folder
    if (
        not folder.parts
        or folder.is_absolute()
        or ".." in folder.parts
        or not 1 <= args.limit <= 100
    ):
        parser.error("Select a library subfolder and a limit from 1 to 100")
    root = Path("/music") / folder
    database = Path("/data") / folder / "catalog.db"
    if not database.is_file() or root.resolve() != root:
        parser.error("Index this folder first")
    with closing(connect(database)) as db:
        source = db.execute("SELECT identity FROM source").fetchone()
        if not source or source[0] != identity(root):
            parser.error("Check music mount and catalog identity")
        refresh_tags(db, root)
        if args.action == "analyze":
            process(db, root, args.limit)
            print(json.dumps(summary(db)))
        else:
            from .ranking import inspect_catalog

            print(
                json.dumps(
                    inspect_catalog(
                        db, root, args.action, args.history, args.preferences
                    ),
                    indent=2,
                    ensure_ascii=False,
                )
            )


if __name__ == "__main__":
    main()
