"""Audio measurements for the versioned catalog worker."""

import time

import mutagen
import numpy as np
from mutagen.id3 import ID3

from .audio import decode, normalize, windows
from .library import signature

VERSION = "discogs-effnet-bs64-1:segments-v1"


def tempo(segments):
    """Estimate pulse using onset autocorrelation at a 100 Hz frame rate."""
    scores = []
    lags = np.arange(30, 101)
    for x in segments:
        if len(x) < 48000:
            continue
        frames = np.lib.stride_tricks.sliding_window_view(x, 512)[::160]
        spectrum = np.abs(np.fft.rfft(frames * np.hanning(512)))
        onset = np.maximum(np.diff(np.log1p(spectrum), axis=0), 0).sum(axis=1)
        onset -= onset.mean()
        ac = np.correlate(onset, onset, "full")[len(onset) - 1 :]
        if ac[0] > 1e-7:
            scores.append(ac[lags] / ac[0])
    if not scores:
        return None
    mean = np.mean(scores, axis=0)
    index = int(np.argmax(mean))
    return float(6000 / lags[index]) if mean[index] >= 0.12 else None


def extract(path, duration):
    from . import adaptive

    segments = [decode(path, start, length) for start, length in windows(duration)]
    power = np.mean(np.square(np.concatenate(segments), dtype=np.float64))
    if power <= 1e-12:
        raise ValueError("Silent sample")
    vectors = [adaptive._model(x).mean(axis=0) for x in segments]
    return normalize(vectors), float(10 * np.log10(power)), tempo(segments)


def refresh_tags(db, root, only=None):
    rows = db.execute(
        """SELECT t.path,t.signature FROM tracks t LEFT JOIN tags g ON t.path=g.path
      WHERE t.state='ready' AND (? IS NULL OR t.path=?) AND (g.signature IS NULL OR g.signature!=t.signature)""",
        (only, only),
    ).fetchall()
    for name, sig in rows:
        path = root / name
        if path.resolve() != path or signature(path) != sig:
            continue
        info = mutagen.File(path, easy=True)
        if info is None:
            continue
        if isinstance(info.tags, ID3):
            genre = str(info.tags.get("TCON", ""))
            date = str(info.tags.get("TDRC", ""))
        else:
            genre = str((info.get("genre") or [""])[0])
            date = str((info.get("date") or [""])[0])
        year = int(date[:4]) if len(date) >= 4 and date[:4].isdigit() else None
        with db:
            db.execute(
                "INSERT OR REPLACE INTO tags VALUES(?,?,?,?)", (name, sig, genre, year)
            )


def save(db, job, result, now=None):
    """Commit the feature row and completion together under the current lease."""
    now = time.time() if now is None else now
    vector, energy, bpm = result
    vector = normalize([vector]).astype("<f4")
    if not np.isfinite(energy) or (bpm is not None and not 60 <= bpm <= 200):
        raise ValueError("Invalid audio measurements")
    with db:
        updated = db.execute(
            """UPDATE jobs SET status='done',lease=NULL,expires=NULL,error=NULL
          WHERE digest=? AND model=? AND lease=? AND status='running' AND expires>?
          AND EXISTS(SELECT 1 FROM tracks WHERE path=? AND signature=? AND digest=? AND state='ready')""",
            (
                job["digest"],
                job["model"],
                job["lease"],
                now,
                job["path"],
                job["signature"],
                job["digest"],
            ),
        )
        if updated.rowcount != 1:
            raise ValueError("Track or lease changed during analysis")
        db.execute(
            "INSERT OR REPLACE INTO features VALUES(?,?,?,?,?,?)",
            (job["digest"], job["model"], vector.tobytes(), energy, bpm, now),
        )
