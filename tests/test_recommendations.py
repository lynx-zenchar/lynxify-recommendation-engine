import unittest
from dataclasses import replace

import numpy as np

from lynxify_engine.catalog import claim, connect, enqueue
from lynxify_engine.features import VERSION, save, tempo
from lynxify_engine.ranking import Track, pair_signals, rank


def unit(index):
    v = np.zeros(1280, dtype="f")
    v[index] = 1
    return v


def track(i, similarity=1, **kwargs):
    v = similarity * unit(0) + (1 - similarity**2) ** 0.5 * unit(1)
    return Track(i, str(i), str(i), v, **kwargs)


class Ranking(unittest.TestCase):
    def test_context_weights(self):
        seeds = [replace(track(i), vector=unit(i)) for i in range(3)]
        pool = [track(10)]
        for n, expected in [(1, 1), (2, 0.5 / np.sqrt(0.34)), (3, 0.5 / np.sqrt(0.38))]:
            result = rank(pool, seeds[:n])[0]
            self.assertAlmostEqual(result["cosine"], expected, places=4)
            self.assertEqual(set(result["points"]), {"audio"})
        self.assertEqual(rank(pool, []), [])

    def test_sparse_pool_and_duplicates(self):
        history = [track(1)]
        similar = track(2, 0.9)
        pool = [
            *history,
            replace(history[0], id=3),
            similar,
            replace(similar, id=4),
            track(5, 0.61),
        ]
        self.assertEqual([r["id"] for r in rank(pool, history)], [2])
        self.assertEqual(rank([track(10, 0.2)], history), [])

    def test_cooldowns(self):
        history = [track(i, artist=f"a{i}", album="b") for i in range(50)]
        pool = [
            track(51, 0.89, artist="A1", album="b"),
            track(52, 0.8, artist="c"),
            history[47],
        ]
        rows = rank(pool, history)
        self.assertEqual([r["id"] for r in rows], [52, 51, 47])
        self.assertEqual(rows[1]["relaxed"], ["artist", "album"])
        self.assertIn("recording", rows[2]["relaxed"])
        aged = rank([pool[1], history[49]], history)
        self.assertEqual(aged[1]["relaxed"], [])
        self.assertEqual(len(rank([track(i) for i in range(100, 108)], history)), 5)

    def test_missing_signals_and_taste(self):
        a, b = track(2, 0.9), track(3, 0.88)
        history = [track(1)]
        self.assertEqual(rank([b, a], history)[0]["id"], 2)
        picks = rank(
            [a, b], history, {"2": {"behavior": 0}, "3": {"behavior": 1, "favorite": 1}}
        )
        self.assertEqual(picks[0]["id"], 3)
        self.assertAlmostEqual(
            sum(picks[0]["points"].values()), picks[0]["score"], places=2
        )
        with self.assertRaises(ValueError):
            rank([a], history, {"2": {"behavior": -1}})

    def test_metadata(self):
        a = track(1, genre="Metal | Rock", year=1999, energy=-8, bpm=70)
        b = track(2, genre="metal", year=1999, energy=-8, bpm=140)
        self.assertEqual(
            pair_signals(a, b), {"genre": 1, "era": 1, "energy": 1, "tempo": 0.8}
        )

    def test_pulse(self):
        samples = np.zeros(160000, dtype="f")
        self.assertIsNone(tempo([samples]))
        samples[::8000] = 1
        self.assertAlmostEqual(tempo([samples]), 120, delta=3)

    def test_atomic_save_and_versions(self):
        db = connect(":memory:")
        self.addCleanup(db.close)
        db.execute("INSERT INTO recordings VALUES('d',100)")
        db.execute(
            "INSERT INTO tracks(path,signature,observed,digest,state) VALUES('p','s',0,'d','ready')"
        )
        enqueue(db, VERSION)
        job = claim(db, VERSION, now=0, ttl=10)
        with self.assertRaises(ValueError):
            save(db, job, (unit(0), -12, 120), now=11)
        self.assertEqual(db.execute("SELECT count(*) FROM features").fetchone()[0], 0)
        job = claim(db, VERSION, now=12)
        save(db, job, (unit(0), -12, 120), now=13)
        self.assertIsNone(claim(db, VERSION, now=14))
        enqueue(db, "v2")
        second = claim(db, "v2", now=14)
        save(db, second, (unit(1), -10, None), now=15)
        self.assertEqual(db.execute("SELECT count(*) FROM features").fetchone()[0], 2)
