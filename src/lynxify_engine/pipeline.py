"""Durable requests and bounded root-library discovery."""

import subprocess
import time
from pathlib import Path

import mutagen

from .control import event
from .features import VERSION
from .library import fingerprint, signature


def request(db, actor, operation, selection):
    if operation in ("start", "scan", "watch", "unwatch"):
        if operation in ("watch", "unwatch"):
            db.execute(
                "UPDATE pipeline SET watch=?,requested=CASE WHEN ? THEN 1 ELSE requested END",
                (operation == "watch", operation == "watch"),
            )
            message = (
                "Automatic discovery enabled"
                if operation == "watch"
                else "Automatic discovery disabled"
            )
        else:
            db.execute('UPDATE pipeline SET requested=1,problem=""')
            message = "Library scan queued"
        if operation != "start":
            event(db, actor, message)
            return message
    db.execute(
        """INSERT OR IGNORE INTO jobs(digest,model)
        SELECT DISTINCT digest,? FROM tracks WHERE state='ready'""",
        (VERSION,),
    )
    sql = """UPDATE jobs SET status='pending',attempts=0,error=NULL,due=0,lease=NULL,expires=NULL
           WHERE model=? AND status!='running' AND EXISTS
           (SELECT 1 FROM tracks WHERE tracks.digest=jobs.digest AND state='ready')"""
    args = [VERSION]
    if operation in ("missing", "start"):
        sql += " AND NOT EXISTS(SELECT 1 FROM features f WHERE f.digest=jobs.digest AND f.model=jobs.model)"
    elif operation == "selected":
        sql += " AND rowid IN (" + ",".join("?" for _ in selection) + ")"
        args.extend(selection)
    elif operation != "all":
        raise ValueError(operation)
    n = db.execute(sql, args).rowcount
    message = (
        "Full scan and missing analysis queued"
        if operation == "start"
        else f"Queued {n} recordings"
    )
    event(db, actor, message)
    return message


def inspect_file(root, name, sig):
    path = root / name
    if path.resolve() != path or signature(path) != sig:
        raise OSError("File changed before fingerprinting")
    result = fingerprint(path)
    if signature(path) != sig:
        raise OSError("File changed during fingerprinting")
    return result


def store_file(db, name, sig, future):
    try:
        digest, length, title, artist, album = future.result()
    except (
        OSError,
        ValueError,
        AttributeError,
        mutagen.MutagenError,
        subprocess.SubprocessError,
    ) as exc:
        with db:
            db.execute(
                """UPDATE tracks SET state='invalid',error=?,retry_at=? WHERE path=? AND signature=?""",
                (str(exc)[:300], time.time() + 300, name, sig),
            )
            event(db, "Indexer", "Cannot index " + Path(name).name)
        return
    with db:
        db.execute("INSERT OR IGNORE INTO recordings VALUES(?,?)", (digest, length))
        changed = db.execute(
            """UPDATE tracks SET digest=?,title=?,artist=?,album=?,state='ready',error=NULL
            WHERE path=? AND signature=? AND state IN ('settling','invalid')""",
            (digest, title, artist, album, name, sig),
        )
        if changed.rowcount:
            db.execute(
                "INSERT OR IGNORE INTO jobs(digest,model) VALUES(?,?)",
                (digest, VERSION),
            )
