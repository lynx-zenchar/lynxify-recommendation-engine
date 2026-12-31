import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import numpy as np

from lynxify_engine.control import admin_db
from lynxify_engine.personalization import HALF_LIFE, Feedback, preferences, record
from lynxify_engine.ranking import Track, rank


class Learning(unittest.TestCase):
    def test_reopen_decay_visibility_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            sqlite3.connect(path).close()
            tracks = {
                str(i): (
                    Track(i, str(i), str(i), np.eye(1, 1280, dtype="f")[0], artist=a),
                    {},
                )
                for i, a in enumerate(["seed", "same", "same", "other"])
            }
            events = [
                Feedback(event_id=UUID(int=i), song_id="1", kind="replay")
                for i in range(3)
            ]
            with patch("lynxify_engine.personalization.LIMIT", 2), admin_db(path) as db:
                record(db, "alice", events, tracks)
                self.assertEqual(
                    db.execute("SELECT count(*) FROM listening").fetchone()[0], 2
                )
                before = preferences(db, "alice", tracks)
            with self.assertRaises(RuntimeError), admin_db(path) as db:
                db.execute("DELETE FROM listening")
                raise RuntimeError("interrupted write")
            with admin_db(path) as db:
                self.assertEqual(preferences(db, "bob", tracks), {})
                self.assertEqual(preferences(db, "alice", {"2": tracks["2"]}), {})
                profile = preferences(db, "alice", tracks)
                self.assertAlmostEqual(
                    before["1"]["behavior"], profile["1"]["behavior"], places=6
                )
                self.assertGreater(
                    profile["2"]["artist_relationship"],
                    profile["3"]["artist_relationship"],
                )
                db.execute("UPDATE listening SET received=received-?", (HALF_LIFE,))
                self.assertLess(
                    preferences(db, "alice", tracks)["1"]["behavior"],
                    profile["1"]["behavior"],
                )
                tracks["3"][1]["starred"] = True
                tracks["2"][1]["userRating"] = 1
                favorites = preferences(db, "bob", tracks)
                self.assertEqual(favorites["2"]["favorite"], 0)
                self.assertEqual(
                    rank([t for t, _ in tracks.values()], [tracks["0"][0]], favorites)[
                        0
                    ]["id"],
                    3,
                )
