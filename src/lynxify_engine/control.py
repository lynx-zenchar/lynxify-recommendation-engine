"""Shared SQLite controls for the dashboard and the scoped analysis worker."""

import json
import sqlite3
import time
from contextlib import contextmanager

from .features import VERSION
from .ranking import WEIGHTS


def setup(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS controls(
            id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER DEFAULT 0,
            until REAL DEFAULT 0,threads INTEGER DEFAULT 2,reserve REAL DEFAULT 2.5,
            weights TEXT NOT NULL,heartbeat REAL DEFAULT 0,worker TEXT DEFAULT 'offline',
            memory INTEGER DEFAULT 0)""")
        db.execute(
            "INSERT OR IGNORE INTO controls(id,weights) VALUES(1,?)",
            (json.dumps(WEIGHTS),),
        )
        db.execute("""CREATE TABLE IF NOT EXISTS pipeline(
          id INTEGER PRIMARY KEY CHECK(id=1),requested INTEGER DEFAULT 0,watch INTEGER DEFAULT 0,
          last_scan REAL DEFAULT 0,processes INTEGER DEFAULT 4,active INTEGER DEFAULT 0,
          rate REAL DEFAULT 0,problem TEXT DEFAULT '',scanning INTEGER DEFAULT 0)""")
        db.execute("INSERT OR IGNORE INTO pipeline(id) VALUES(1)")
        db.execute("""CREATE TABLE IF NOT EXISTS listening(
            seq INTEGER PRIMARY KEY,user TEXT NOT NULL,event_id TEXT NOT NULL,
            song TEXT NOT NULL,kind TEXT NOT NULL,received REAL NOT NULL,
            UNIQUE(user,event_id))""")
        db.execute("CREATE INDEX IF NOT EXISTS listening_by_user ON listening(user,seq)")
        db.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, created REAL, actor TEXT, message TEXT)""")


@contextmanager
def admin_db(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        setup(db)
        with db:
            yield db
    finally:
        db.close()


def event(db, actor, message):
    db.execute(
        "INSERT INTO events(created,actor,message) VALUES(?,?,?)",
        (time.time(), actor, message),
    )
    db.execute("DELETE FROM events WHERE id<=(SELECT max(id)-500 FROM events)")


def settings(db, now=None):
    now = time.time() if now is None else now
    state = dict(db.execute("SELECT * FROM controls WHERE id=1").fetchone())
    state["weights"] = json.loads(state["weights"])
    state["remaining"] = max(0, int(state["until"] - now + 0.999))
    state["paused"] = bool(state["paused"])
    if now - state["heartbeat"] > 20:
        state["worker"] = "offline"
    return state


def blocked(state):
    return state["paused"] or state["remaining"] > 0


def pulse(db, status, memory):
    with db:
        db.execute(
            "UPDATE controls SET heartbeat=?,worker=?,memory=? WHERE id=1",
            (time.time(), status, memory),
        )


def action(db, actor, operation, minutes=0):
    if operation == "retry":
        n = db.execute(
            """UPDATE jobs SET status='pending',due=0,attempts=0,error=NULL
           WHERE status='failed' AND model=? AND EXISTS
           (SELECT 1 FROM tracks WHERE tracks.digest=jobs.digest AND state='ready')""",
            (VERSION,),
        ).rowcount
        message = f"{n} failed jobs requeued"
    elif operation == "check":
        ok = (
            db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            and not db.execute("PRAGMA foreign_key_check").fetchone()
        )
        message = "Catalog checks passed" if ok else "Catalog integrity check failed"
    elif operation == "development":
        db.execute(
            "UPDATE controls SET until=?",
            (time.time() + minutes * 60 if minutes else 0,),
        )
        message = (
            f"Development mode set for {minutes} min"
            if minutes
            else "Development mode ended"
        )
    elif operation in ("pause", "resume"):
        db.execute("UPDATE controls SET paused=?", (operation == "pause",))
        message = (
            "Analysis paused after current track"
            if operation == "pause"
            else "Manual pause cleared"
        )
    else:
        raise ValueError(operation)
    event(db, actor, message)
    return message
