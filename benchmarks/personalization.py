"""Read-only ranking smoke test. No network, catalog changes or playback."""

import sqlite3
import statistics
import sys
import time
from pathlib import Path

from lynxify_engine.features import VERSION
from lynxify_engine.ranking import as_track, rank


def main(path):
    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """SELECT t.rowid AS id,t.digest,t.title,t.artist,t.album,
            g.genre,g.year,f.energy_db,f.bpm,f.embedding FROM tracks t
            JOIN features f ON f.digest=t.digest AND f.model=?
            LEFT JOIN tags g ON g.path=t.path AND g.signature=t.signature
            WHERE t.state='ready' ORDER BY t.rowid""",
            (VERSION,),
        )
        tracks = [as_track(row) for row in rows]
    print("recordings", len(tracks))
    seeds = [
        next((t for t in tracks if name in t.artist_key), None)
        for name in ("mozart", "lamb of god", "pantera")
    ]
    seeds = [s for s in seeds if s] or tracks[:3]
    times = []
    for seed in seeds:
        for _ in range(3):
            start = time.perf_counter()
            picks = rank(tracks, [seed])
            times.append(time.perf_counter() - start)
        print(seed.artist, [p["artist"] for p in picks])
    if times:
        print("median ms", round(statistics.median(times) * 1000, 1))


if __name__ == "__main__":
    main(sys.argv[1])
