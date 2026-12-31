"""Translate authorized Navidrome IDs to local vectors. No raw paths leave this module."""

import sqlite3
from collections import defaultdict
from contextlib import contextmanager

from .features import VERSION
from .navidrome import matches
from .ranking import as_track


@contextmanager
def reader(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA query_only=ON")
        yield db
    finally:
        db.close()


def eligible(path, folder, songs):
    if folder == "_library":
        folder = ""
    by_path = defaultdict(list)
    by_title = defaultdict(list)
    for song in songs:
        by_path[song.get("path")].append(song)
        by_title[song.get("title")].append(song)
    with reader(path) as db:
        rows = db.execute(
            """SELECT t.rowid AS id,t.path,t.signature,t.digest,t.title,t.artist,t.album,
            g.genre,g.year,r.duration,f.energy_db,f.bpm,f.embedding FROM tracks t
            JOIN recordings r USING(digest) JOIN features f ON f.digest=t.digest AND f.model=?
            LEFT JOIN tags g ON g.path=t.path AND g.signature=t.signature WHERE t.state='ready'
            ORDER BY t.rowid""",
            (VERSION,),
        ).fetchall()
    result = {}
    ambiguous = set()
    for row in rows:
        wanted = "/".join(filter(None, [folder, row["path"]]))
        candidates = (
            by_path.get(wanted, [])
            + by_path.get("/music/" + wanted, [])
            + by_title.get(row["title"], [])
        )
        matches_by_id = {s["id"]: s for s in candidates if matches(row, s, folder)}
        if len(matches_by_id) != 1:
            continue
        key, song = next(iter(matches_by_id.items()))
        if key in result:
            ambiguous.add(key)
        result[key] = (as_track(row), song)
    return {k: v for k, v in result.items() if k not in ambiguous}
