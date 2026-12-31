"""Persistent library inventory and model-versioned work queue."""

import secrets
import sqlite3
import time

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS source (
 id INTEGER PRIMARY KEY CHECK(id=1), identity TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recordings (
 digest TEXT PRIMARY KEY, duration REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tracks (
 path TEXT PRIMARY KEY, signature TEXT NOT NULL, observed REAL NOT NULL,
 digest TEXT REFERENCES recordings, title TEXT, artist TEXT, album TEXT,
 state TEXT NOT NULL CHECK(state IN ('settling','ready','invalid','missing')),
 error TEXT, retry_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS audio_tracks ON tracks(digest,state);
CREATE TABLE IF NOT EXISTS jobs (
 digest TEXT REFERENCES recordings, model TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','running','done','failed')),
 attempts INTEGER DEFAULT 0, due REAL DEFAULT 0, lease TEXT, expires REAL, error TEXT,
 PRIMARY KEY(digest,model)
);
CREATE TABLE IF NOT EXISTS mappings (
 path TEXT REFERENCES tracks ON DELETE CASCADE, account TEXT, song_id TEXT,
 attempts INTEGER DEFAULT 0, due REAL DEFAULT 0, error TEXT,
 PRIMARY KEY(path,account)
);
CREATE TABLE IF NOT EXISTS features (
 digest TEXT NOT NULL, model TEXT NOT NULL, embedding BLOB NOT NULL CHECK(length(embedding)=5120),
 energy_db REAL NOT NULL, bpm REAL, created REAL NOT NULL,
 PRIMARY KEY(digest,model), FOREIGN KEY(digest,model) REFERENCES jobs(digest,model)
);
CREATE TABLE IF NOT EXISTS tags (
 path TEXT PRIMARY KEY REFERENCES tracks(path), signature TEXT NOT NULL, genre TEXT, year INTEGER
);
PRAGMA user_version=2;
"""


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    if db.execute("PRAGMA user_version").fetchone()[0] > 2:
        raise RuntimeError("Unsupported newer database version")
    db.executescript(SCHEMA)
    return db


def enqueue(db, model):
    db.execute(
        """INSERT OR IGNORE INTO jobs(digest,model)
                  SELECT DISTINCT digest,? FROM tracks WHERE state='ready'""",
        (model,),
    )


def recover(db, now):
    db.execute(
        """UPDATE jobs SET status='pending',lease=NULL,expires=NULL,
                  error='lease expired' WHERE status='running' AND expires<=?""",
        (now,),
    )


def claim(db, model, now=None, ttl=300):
    now = time.time() if now is None else now
    token = secrets.token_hex(16)
    with db:
        recover(db, now)
        row = db.execute(
            """SELECT j.digest,t.path,t.signature,r.duration FROM jobs j JOIN tracks t USING(digest) JOIN recordings r USING(digest)
          WHERE j.status='pending' AND j.due<=? AND j.model=? AND t.state='ready'
          ORDER BY j.due,j.rowid,t.path LIMIT 1""",
            (now, model),
        ).fetchone()
        if row is None:
            return None
        db.execute(
            """UPDATE jobs SET status='running', attempts=attempts+1,
                   lease=?,expires=? WHERE digest=? AND model=?""",
            (token, now + ttl, row["digest"], model),
        )
        return dict(row, lease=token, model=model)


def finish(db, lease, error=None, now=None):
    now = time.time() if now is None else now
    with db:
        result = db.execute(
            """UPDATE jobs SET lease=NULL,expires=NULL,error=?,
           status=CASE WHEN ? IS NULL THEN 'done' WHEN attempts>=3 THEN 'failed' ELSE 'pending' END,
           due=?+min(3600,30*attempts)
           WHERE status='running' AND lease=? AND expires>?""",
            (error, error, now, lease, now),
        )
        if not result.rowcount:
            raise ValueError("Lost or expired job lease")


def summary(db):
    return {
        table: dict(
            db.execute(f"SELECT {field},count(*) FROM {table} GROUP BY {field}")
        )
        for table, field in [
            ("tracks", "state"),
            ("jobs", "status"),
            ("mappings", "CASE WHEN song_id IS NULL THEN 'waiting' ELSE 'matched' END"),
        ]
    }
