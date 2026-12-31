import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lynxify_engine.catalog import claim, connect
from lynxify_engine.control import setup
from lynxify_engine.features import VERSION
from lynxify_engine.library import poll
from lynxify_engine.migrate import migrate
from lynxify_engine.pipeline import inspect_file, request, store_file
from lynxify_engine.service import capacity


class Pipeline(unittest.TestCase):
    def test_process_budget(self):
        config = {"paused": False, "remaining": 0, "reserve": 2.5}
        m = {"available": 9, "memory": 0, "cpu": 0, "io": 0, "mem_psi": 0}
        self.assertEqual(capacity(m, config, 4, 0, 0), 4)
        self.assertEqual(capacity(m, config, 6, 0, 0), 6)
        self.assertEqual(capacity(dict(m, available=3), config, 4, 0, 0), 0)
        self.assertEqual(capacity(dict(m, available=3), config, 4, 1, 0), 1)
        self.assertEqual(capacity(dict(m, mem_psi=2), config, 6, 4, 0), 0)
        self.assertEqual(capacity(m, config, 6, 4, 2048), 0)
        self.assertEqual(capacity(m, dict(config, remaining=12), 6, 4, 0), 0)
        self.assertEqual(capacity(m, dict(config, paused=True), 6, 4, 0), 0)

    def test_migrate_and_discover(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            music = Path(tmp) / "music"
            for folder in (data, music):
                (folder / "ABBA").mkdir(parents=True)
            with wave.open(str(music / "ABBA" / "song.wav"), "wb") as f:
                f.setparams((1, 2, 8000, 0, "NONE", ""))
                f.writeframes(bytes([0, 1]) * 8000)
            old = connect(data / "ABBA" / "catalog.db")
            poll(old, music / "ABBA", VERSION, settle=0)
            with old:
                old.execute(
                    "INSERT INTO tags SELECT path,signature,'Pop',1992 FROM tracks"
                )
                old.execute(
                    "INSERT INTO mappings(path,account) VALUES('song.wav','pilot')"
                )
                old.execute("UPDATE jobs SET status='done'")
                old.execute(
                    "INSERT INTO features SELECT digest,model,zeroblob(5120),-10,120,1 FROM jobs"
                )
            migrate(data, music)
            self.assertEqual(
                old.execute("SELECT path FROM tracks").fetchone()[0], "song.wav"
            )
            old.close()
            with self.assertRaises(FileExistsError):
                migrate(data, music)
            db = connect(data / "_library" / "catalog.db")
            self.addCleanup(db.close)
            self.assertEqual(
                db.execute("SELECT requested,watch FROM pipeline").fetchone()[:], (0, 0)
            )
            for table in ("tracks", "tags", "mappings"):
                self.assertEqual(
                    db.execute(f"SELECT path FROM {table}").fetchone()[0],
                    "ABBA/song.wav",
                )
            (music / "other.wav").write_bytes(
                (music / "ABBA" / "song.wav").read_bytes()
            )
            poll(db, music, VERSION, discover_only=True)
            name, sig = db.execute(
                "SELECT path,signature FROM tracks WHERE state='settling'"
            ).fetchone()
            with ThreadPoolExecutor(1) as pool:
                store_file(db, name, sig, pool.submit(inspect_file, music, name, sig))
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)
            self.assertIsNone(claim(db, VERSION))
            request(db, "owner", "start", [])
            self.assertIsNone(claim(db, VERSION))
            self.assertEqual(
                db.execute("SELECT requested,watch FROM pipeline").fetchone()[:], (1, 0)
            )
            request(db, "owner", "selected", [1])
            job = claim(db, VERSION)
            self.assertIsNotNone(job)
            request(db, "owner", "all", [])
            self.assertIsNone(claim(db, VERSION))
            self.assertEqual(
                db.execute("SELECT count(*) FROM features").fetchone()[0], 1
            )

    def test_auto(self):
        db = connect(":memory:")
        self.addCleanup(db.close)
        setup(db)
        request(db, "owner", "watch", [])
        self.assertEqual(
            db.execute("SELECT watch,requested FROM pipeline").fetchone()[:], (1, 1)
        )
        request(db, "owner", "unwatch", [])
        self.assertEqual(db.execute("SELECT watch FROM pipeline").fetchone()[0], 0)
