"""Long-running adaptive scheduler. Only the coordinator writes to SQLite."""

import os
import subprocess
import time
from concurrent.futures import (
    FIRST_COMPLETED,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    wait,
)
from concurrent.futures.process import BrokenProcessPool
from contextlib import closing
from pathlib import Path

import mutagen

from .adaptive import initialize
from .catalog import claim, connect, finish, recover
from .control import blocked, event, pulse, settings, setup
from .features import VERSION, extract, refresh_tags, save
from .governor import Governor, budget
from .library import identity, poll, signature
from .metrics import snapshot
from .pipeline import inspect_file, store_file


def capacity(m, config, maximum, loaded, swap):
    if blocked(config) or m["available"] < config["reserve"]:
        return 0
    # Estimate capacity including memory already held by the current models.
    extra = int((m["available"] - config["reserve"]) / 0.85)
    memory_cap = min(6, loaded + extra)
    if m["memory"] > 5.5 * 2**30 and loaded:
        memory_cap = min(memory_cap, max(1, loaded - 1))
    return min(maximum, memory_cap, budget(m, swap))


def analyze(path, sig, length):
    if path.resolve() != path or signature(path) != sig:
        raise ValueError("Reindex changed file")
    result = extract(path, length)
    if signature(path) != sig:
        raise ValueError("Changed during inference")
    return result


def complete(db, job, future):
    try:
        save(db, job, future.result())
    except (
        ValueError,
        OSError,
        subprocess.SubprocessError,
        RuntimeError,
        TypeError,
        OverflowError,
    ) as exc:
        try:
            finish(db, job["lease"], str(exc)[:300])
        except ValueError:
            pass  # A recovered lease already belongs to someone else.
        with db:
            event(db, "Worker", "Analysis failed for " + Path(job["path"]).name)
        return False
    with db:
        event(db, "Worker", "Analyzed " + Path(job["path"]).name)
    return True


def schedule(db, root, full):
    setup(db)
    with db:
        event(db, "Worker", "Analysis worker connected")
        db.execute(
            "UPDATE pipeline SET requested=max(requested,scanning), scanning=0,active=0,rate=0"
        )
    previous = snapshot()
    governor = None
    pool = None
    workers = threads = completed = 0
    start = None
    jobs = {}
    indexing = None
    scan = None
    cooldown = 0
    io = ThreadPoolExecutor(max_workers=1)
    source = db.execute("SELECT identity FROM source").fetchone()[0]
    try:
        while True:
            now = time.time()
            config = settings(db)
            state = dict(db.execute("SELECT * FROM pipeline").fetchone())
            m = snapshot()
            swap = (m["swap_pages"] - previous["swap_pages"]) / max(
                0.1, m["time"] - previous["time"]
            )
            previous = m
            try:
                mounted = identity(root) == source and root.resolve() == root
            except OSError:
                mounted = False
            for f in list(jobs):
                if f.done():
                    completed += int(complete(db, jobs.pop(f), f))
                    if isinstance(f.exception(), BrokenProcessPool):
                        cooldown = now + 60
            if indexing and indexing[0].done():
                f, name, sig = indexing
                store_file(db, name, sig, f)
                try:
                    refresh_tags(db, root, name)
                except (OSError, ValueError, mutagen.MutagenError):
                    with db:
                        event(db, "Indexer", "Unable to refresh tags for " + name)
                indexing = None
            if scan and scan.done():
                try:
                    scan.result()
                    issue = ""
                except OSError as exc:
                    issue = str(exc)[:300]
                with db:
                    db.execute(
                        "UPDATE pipeline SET scanning=0,last_scan=?,problem=?",
                        (now, issue),
                    )
                    event(db, "Indexer", issue or "Music folder checked")
                scan = None
                state = dict(db.execute("SELECT * FROM pipeline").fetchone())
            target = capacity(m, config, state["processes"], workers, swap)
            if governor is None:
                governor = Governor(target)
            allowed = governor.update(target, time.monotonic())
            # A deliberate pause is independent of the pressure recovery timer.
            if blocked(config):
                governor = None
            if not mounted or now < cooldown:
                allowed = 0
            desired_threads = (
                min(config["threads"], budget(m, swap)) if allowed == 1 else 1
            )
            resize = workers != allowed or threads != desired_threads
            with db:
                recover(db, now)
            due = db.execute(
                """SELECT 1 FROM jobs JOIN tracks USING(digest)
              WHERE status='pending' AND state='ready' AND model=? AND due<=? LIMIT 1""",
                (VERSION, now),
            ).fetchone()
            if full and allowed and not scan and not indexing:
                if state["requested"] or (
                    state["watch"] and now - state["last_scan"] >= 120
                ):
                    with db:
                        db.execute(
                            "UPDATE pipeline SET scanning=1,requested=0,problem=''"
                        )
                    scan = io.submit(
                        discover,
                        Path(db.execute("PRAGMA database_list").fetchone()[2]),
                        root,
                    )
                else:
                    candidate = db.execute(
                        """SELECT path,signature FROM tracks WHERE
                       (state='settling' AND observed<=?) OR (state='invalid' AND retry_at<=? AND (retry_at=0 OR ?))
                       ORDER BY observed,path LIMIT 1""",
                        (now - 10, now, state["watch"]),
                    ).fetchone()
                    if candidate:
                        name, sig = candidate
                        indexing = (io.submit(inspect_file, root, name, sig), name, sig)
            if (
                not jobs
                and pool
                and (resize or (not due and not indexing and not scan))
            ):
                pool.shutdown()
                pool = None
                workers = threads = 0
            if due and allowed and not (pool and resize):
                if not pool:
                    workers, threads = allowed, desired_threads
                    pool = ProcessPoolExecutor(
                        max_workers=workers,
                        initializer=initialize,
                        initargs=(threads,),
                        max_tasks_per_child=10000,
                    )
                if start is None:
                    start = now
                for _ in range(workers - len(jobs)):
                    job = claim(db, VERSION)
                    if not job:
                        break
                    try:
                        future = pool.submit(
                            analyze,
                            root / job["path"],
                            job["signature"],
                            job["duration"],
                        )
                    except BrokenProcessPool as exc:
                        finish(db, job["lease"], str(exc))
                        cooldown = now + 60
                        break
                    jobs[future] = job
            if not allowed or (not due and not jobs and not scan and not indexing):
                start = None
                completed = 0
            status = (
                "mount unavailable"
                if not mounted
                else "draining"
                if jobs and not allowed
                else "paused"
                if blocked(config)
                else "analyzing"
                if jobs
                else "scanning"
                if scan
                else "indexing"
                if indexing
                else "deferred"
                if (due or state["requested"]) and not allowed
                else "idle"
            )
            rate = 3600 * completed / max(1, now - start) if start and completed else 0
            with db:
                db.execute("UPDATE pipeline SET active=?,rate=?", (len(jobs), rate))
            pulse(db, status, m["memory"])
            pending = list(jobs)
            if indexing:
                pending.append(indexing[0])
            if scan:
                pending.append(scan)
            if pending:
                wait(pending, timeout=2, return_when=FIRST_COMPLETED)
            else:
                time.sleep(3)
    finally:
        io.shutdown()
        if pool:
            pool.shutdown()


def discover(database, root):
    with closing(connect(database)) as db:
        poll(db, root, VERSION, discover_only=True)
        with db:
            db.execute(
                "UPDATE tracks SET retry_at=0 WHERE state='invalid' AND retry_at<=?",
                (time.time(),),
            )


def serve():
    scope = Path(os.environ.get("MUSIC_FOLDER", "ABBA"))
    if not scope.parts or scope.is_absolute() or ".." in scope.parts:
        raise SystemExit("Invalid library scope")
    full = scope == Path("_library")
    root = Path("/music") if full else Path("/music") / scope
    path = Path("/data") / scope / "catalog.db"
    if not path.is_file():
        raise SystemExit("Initialize the catalog before starting the worker")
    with closing(connect(path)) as db:
        schedule(db, root, full)
