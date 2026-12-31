"""Pure ranking over a caller-supplied set of eligible recordings."""

import math
import re
from dataclasses import dataclass

import numpy as np

from .audio import normalize
from .features import VERSION
from .library import signature

WEIGHTS = {
    "audio": 40,
    "genre": 15,
    "energy": 10,
    "tempo": 10,
    "behavior": 10,
    "artist_relationship": 5,
    "favorite": 5,
    "era": 5,
}
RECENCY = (0.5, 0.3, 0.2)


@dataclass(frozen=True, eq=False)
class Track:
    id: int
    digest: str
    title: str
    vector: np.ndarray
    artist: str = ""
    album: str = ""
    genre: str = ""
    year: int | None = None
    energy: float | None = None
    bpm: float | None = None

    @property
    def artist_key(self):
        return self.artist.strip().casefold()

    @property
    def album_key(self):
        return (
            (self.artist_key, self.album.strip().casefold())
            if self.album.strip()
            else None
        )

    def describe(self):
        return {
            "id": self.id,
            "title": self.title,
            "artist": self.artist,
            "album": self.album,
            "genre": self.genre,
            "year": self.year,
            "bpm": self.bpm,
            "energy_db": self.energy,
        }


def genres(text):
    return {s.strip().casefold() for s in re.split("[;,/|]", text) if s.strip()}


def pair_signals(a, b):
    values = {}
    if a.genre and b.genre:
        x, y = genres(a.genre), genres(b.genre)
        if x and y:
            values["genre"] = len(x & y) / min(len(x), len(y))
    if a.energy is not None and b.energy is not None:
        values["energy"] = math.exp(-abs(a.energy - b.energy) / 6)
    if a.bpm and b.bpm:
        distance = abs(math.log2(a.bpm / b.bpm))
        # Beat trackers can lock on to half or double the pulse.
        values["tempo"] = max(
            math.exp(-distance / 0.25), 0.8 * math.exp(-abs(distance - 1) / 0.25)
        )
    if a.year and b.year:
        values["era"] = math.exp(-abs(a.year - b.year) / 15)
    return values


def score(track, context, centroid, preferences, base_weights=None):
    signals = {"audio": max(0.0, min(1.0, float(track.vector @ centroid)))}
    sums = {}
    totals = {}
    for seed, w in zip(context, RECENCY, strict=False):
        for key, value in pair_signals(track, seed).items():
            sums[key] = sums.get(key, 0) + w * value
            totals[key] = totals.get(key, 0) + w
    signals.update({k: v / totals[k] for k, v in sums.items()})
    for key in ("favorite", "behavior", "artist_relationship"):
        value = preferences.get(track.digest, {}).get(key)
        if value is not None:
            if not 0 <= value <= 1:
                raise ValueError("Preference values must be between zero and one")
            signals[key] = float(value)
    weights = (base_weights or WEIGHTS).copy()
    broad = {"rock", "pop", "other", "unknown", "misc", "alternative", "music"}
    if "genre" in signals and (
        genres(track.genre) <= broad or all(genres(t.genre) <= broad for t in context)
    ):
        weights["genre"] *= 0.2
    total = sum(weights[k] for k in signals)
    points = {k: 100 * v * weights[k] / total for k, v in signals.items()}
    return sum(points.values()), points


def rank(eligible, history, preferences=None, count=5, base_weights=None):
    """Newest first. The three seed recordings are always excluded."""
    context = history[:3]
    if not context or count <= 0:
        return []
    weights = RECENCY[: len(context)]
    center = np.average([t.vector for t in context], axis=0, weights=weights)
    centroid = (
        normalize([center]) if np.linalg.norm(center) > 1e-8 else context[0].vector
    )
    blocked = {t.digest for t in context}
    candidates = []
    for t in sorted(eligible, key=lambda track: track.id):
        if t.digest in blocked:
            continue
        blocked.add(t.digest)
        candidates.append((float(t.vector @ centroid), t))
    # Apply the existing audio floor before expensive metadata scoring. Feedback
    # cannot promote a distant recording past this gate.
    floor = max(0.45, 0.80 * max((v for v, _ in candidates), default=0))
    pool = []
    for similarity, t in candidates:
        if similarity >= floor:
            value, points = score(t, context, centroid, preferences or {}, base_weights)
            pool.append((value, t, points))
    pool.sort(key=lambda item: (-item[0], item[1].id))
    recent = list(history[:50])
    output = []
    while pool and len(output) < count:
        recordings = {t.digest for t in recent[:50]}
        artists = {t.artist_key for t in recent[:3] if t.artist_key}
        albums = {t.album_key for t in recent[:5] if t.album_key}

        def constraints(item, recordings=recordings, artists=artists, albums=albums):
            t = item[1]
            return (
                t.digest in recordings,
                t.artist_key in artists,
                t.album_key in albums,
            )

        chosen = min(pool, key=constraints)
        pool.remove(chosen)
        value, t, points = chosen
        relaxed = [
            key
            for key, hit in zip(
                ("recording", "artist", "album"), constraints(chosen), strict=True
            )
            if hit
        ]
        output.append(
            {
                **t.describe(),
                "score": round(value, 3),
                "cosine": round(float(t.vector @ centroid), 4),
                "points": {k: round(v, 3) for k, v in points.items()},
                "relaxed": relaxed,
            }
        )
        recent.insert(0, t)
    return output


def catalog_tracks(db, root):
    rows = db.execute(
        """SELECT t.rowid AS id,t.path,t.signature,t.digest,t.title,t.artist,t.album,
        g.genre,g.year,f.energy_db,f.bpm,f.embedding FROM tracks t
        JOIN features f ON f.digest=t.digest AND f.model=?
        LEFT JOIN tags g ON g.path=t.path AND g.signature=t.signature
        WHERE t.state='ready' ORDER BY t.rowid""",
        (VERSION,),
    )
    for r in rows:
        path = root / r["path"]
        try:
            if path.resolve() != path or signature(path) != r["signature"]:
                continue
        except OSError:
            continue
        yield as_track(r)


def as_track(r):
    return Track(
        r["id"],
        r["digest"],
        r["title"],
        np.frombuffer(r["embedding"], dtype="<f4"),
        r["artist"] or "",
        r["album"] or "",
        r["genre"] or "",
        r["year"],
        r["energy_db"],
        r["bpm"],
    )


def inspect_catalog(db, root, action, ids, preferences=None):
    tracks = {t.id: t for t in catalog_tracks(db, root)}
    if action == "list":
        return [t.describe() for t in tracks.values()]
    if not ids or any(i not in tracks for i in ids):
        raise SystemExit(
            "Supply analyzed track IDs with --history, newest first. Use list to see IDs."
        )
    history = [tracks[i] for i in ids]
    signals = {}
    if preferences is not None:
        if not isinstance(preferences, dict):
            raise SystemExit("Preferences must be a JSON object")
        for key, values in preferences.items():
            if (
                not key.isdecimal()
                or int(key) not in tracks
                or not isinstance(values, dict)
            ):
                raise SystemExit("Invalid preference ID or object")
            if set(values) - {"favorite", "behavior", "artist_relationship"} or any(
                not isinstance(v, (float, int)) or not 0 <= v <= 1
                for v in values.values()
            ):
                raise SystemExit("Invalid preference type or range")
            signals[tracks[int(key)].digest] = values
    return {
        "model": VERSION,
        "context": [t.title for t in history[:3]],
        "recommendations": rank(tracks.values(), history, signals),
    }
