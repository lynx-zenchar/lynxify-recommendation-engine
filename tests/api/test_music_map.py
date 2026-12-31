import unittest

import numpy as np

from lynxify_engine.music_map import nearest


class AudioGraph(unittest.TestCase):
    def test_block_boundaries_and_duplicates(self):
        vectors = np.random.default_rng(123).normal(size=(145, 1280)).astype("f")
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        vectors[144] = vectors[0]
        neighbors, distances = nearest(vectors)
        for i in (0, 127, 128, 144):
            self.assertEqual(neighbors[i][0], i)
            self.assertEqual(len(set(neighbors[i])), 16)
            expected = 1 - vectors @ vectors[i]
            np.testing.assert_allclose(distances[i], np.sort(expected)[:16], atol=1e-6)
            np.testing.assert_allclose(distances[i], expected[neighbors[i]], atol=1e-6)
