"""Bounded cosine graph over the caller's authorized tracks."""

import hashlib
import threading

import numpy as np


class MusicGraph:
    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self._edges = None

    def build(self, tracks):
        rows = sorted(tracks.items())
        if not rows:
            return {"songs": [], "neighbors": [], "distances": []}
        songs = [{**t.describe(), "id": k} for k, (t, _) in rows]
        # Only cache numeric edges. Rebuild metadata and check access on every call.
        fingerprint = hashlib.sha256()
        for _, (t, _) in rows:
            fingerprint.update(t.vector)
        key = fingerprint.digest()
        with self._lock:
            if key != self._key:
                vectors = np.stack([t.vector for _, (t, _) in rows])
                self._edges = nearest(vectors)
                self._key = key
            indices, distances = self._edges
        return {"songs": songs, "neighbors": indices, "distances": distances}


def nearest(vectors):
    """UMAP expects self in column zero, even for duplicate recordings."""
    n = len(vectors)
    k = min(16, n)
    neighbors, distances = [], []
    for start in range(0, n, 128):
        block = vectors[start : start + 128]
        scores = block @ vectors.T
        row = np.arange(len(block))[:, None]
        scores[row, start + row] = 2
        top = np.argpartition(scores, n - k, axis=1)[:, -k:]
        order = np.argsort(-scores[row, top], axis=1)
        top = top[row, order]
        neighbors.extend(top.tolist())
        distances.extend(
            np.round(1 - np.clip(scores[row, top], -1, 1).astype(float), 6).tolist()
        )
    return neighbors, distances
