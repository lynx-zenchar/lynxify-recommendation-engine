"""Account-scoped evidence. Current listening context stays in the rank request."""

import math
import time
from collections import defaultdict
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EVIDENCE = {"skip": -2, "complete": 1, "replay": 2, "select": 0.5}
HALF_LIFE = 90 * 86400
LIMIT = 5000


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    song_id: str = Field(min_length=1, max_length=128)
    kind: Literal["skip", "complete", "replay", "select"]


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[Feedback] = Field(min_length=1, max_length=25)


def record(db, user, events, visible):
    now = time.time()
    accepted = [e for e in events if e.song_id in visible]
    db.executemany(
        """INSERT INTO listening(user,event_id,song,kind,received) VALUES(?,?,?,?,?)
        ON CONFLICT(user,event_id) DO NOTHING""",
        [(user, str(e.event_id), e.song_id, e.kind, now) for e in accepted],
    )
    db.execute(
        """DELETE FROM listening WHERE user=? AND seq <= (
           SELECT seq FROM listening WHERE user=? ORDER BY seq DESC LIMIT 1 OFFSET ?)""",
        (user, user, LIMIT),
    )
    return {"accepted": len(accepted), "unavailable": len(events) - len(accepted)}


def preferences(db, user, tracks, personalized=True):
    evidence = defaultdict(float)
    artists = defaultdict(float)
    if personalized:
        now = time.time()
        for song, kind, received in db.execute(
            "SELECT song,kind,received FROM listening WHERE user=?", (user,)
        ):
            if song in tracks:
                track = tracks[song][0]
                value = EVIDENCE[kind] * 2 ** (-max(0, now - received) / HALF_LIFE)
                evidence[track.digest] += value
                if track.artist_key:
                    artists[track.artist_key] += value

    favorites = {}
    for track, song in tracks.values():
        rating = song.get("userRating")
        if song.get("starred"):
            favorites[track.digest] = 1.0
        elif isinstance(rating, (int, float)) and 1 <= rating <= 5:
            favorites.setdefault(track.digest, (rating - 1) / 4)

    # Give unseen candidates the same denominator as heard ones. Shrink sparse
    # evidence toward neutral, with weaker transfer across an artist's catalog.
    result = {}
    for track, _ in tracks.values():
        signals = {}
        if favorites:
            signals["favorite"] = favorites.get(track.digest, 0.5)
        if evidence:
            signals["behavior"] = 0.5 + 0.5 * math.tanh(
                evidence.get(track.digest, 0) / 3
            )
        if artists:
            signals["artist_relationship"] = 0.5 + 0.5 * math.tanh(
                artists.get(track.artist_key, 0) / 8
            )
        if signals:
            result[track.digest] = signals
    return result
