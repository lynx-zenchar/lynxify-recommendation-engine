import unittest

import numpy as np

from lynxify_engine.audio import load, normalize, windows
from lynxify_engine.governor import Governor, budget


class Sampling(unittest.TestCase):
    def test_examples(self):
        self.assertEqual(windows(240), [(43, 10), (115, 10), (187, 10)])
        self.assertEqual(windows(23), [(0, 23)])
        self.assertEqual(windows(30), [(0, 30)])

    def test_boundaries(self):
        for d in (0, -1, np.inf, np.nan):
            with self.assertRaises(ValueError):
                windows(d)
        for d in np.arange(0.1, 500, 0.1):
            end = total = 0
            for pos, length in windows(d):
                self.assertGreaterEqual(pos + 1e-8, end)
                end = pos + length
                total += length
            self.assertLessEqual(end, d + 1e-8)
            self.assertAlmostEqual(total, min(d, 30))

    def test_vectors(self):
        self.assertAlmostEqual(np.linalg.norm(normalize([np.ones(1280)])), 1)
        for v in (np.zeros(1280), np.ones(1279), np.full(1280, np.nan)):
            with self.assertRaises(ValueError):
                normalize([v])

    def test_model(self):
        x = np.random.default_rng(42).normal(0, 0.01, 160000).astype("f")
        v = load()(x)
        self.assertEqual(v.shape[1], 1280)
        self.assertTrue(np.isfinite(v).all())
        self.assertGreater(len(v), 0)


class Resources(unittest.TestCase):
    def test_tiers(self):
        m = {"cpu": 0, "io": 0, "mem_psi": 0, "available": 8}
        for free, expected in [(2, 0), (2.5, 1), (4, 2), (6, 2), (7, 4), (9, 8)]:
            self.assertEqual(budget(dict(m, available=free)), expected)
        for k in ("cpu", "io", "mem_psi"):
            self.assertEqual(budget(dict(m, **{k: 40})), 0)
        self.assertEqual(budget(m, 2048), 0)

    def test_cold_model_headroom(self):
        m = {"cpu": 0, "io": 0, "mem_psi": 0, "available": 2.63}
        self.assertEqual(budget(m, loaded=True), 1)
        self.assertEqual(budget(m, loaded=False), 0)
        self.assertEqual(budget(dict(m, available=3.5), loaded=False), 1)

    def test_resume(self):
        g = Governor(4)
        for t, target, expected in [
            (0, 0, 0),
            (5, 4, 0),
            (50, 0, 0),
            (55, 4, 0),
            (114, 4, 0),
            (115, 4, 1),
            (175, 4, 2),
            (235, 4, 4),
            (240, 1, 1),
        ]:
            self.assertEqual(g.update(target, t), expected)
