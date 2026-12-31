import json
import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from mutagen.id3 import TIT2
from mutagen.wave import WAVE

from lynxify_engine.catalog import claim, connect, finish, summary
from lynxify_engine.library import poll
from lynxify_engine.navidrome import Client, sync


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "library"
        self.root.mkdir()
        self.database = Path(self.tmp.name) / "test.db"
        self.open()
        self.write("a.wav", 1)
        self.write("b.wav", 2)

    def open(self):
        self.db = connect(self.database)
        self.addCleanup(self.db.close)

    def write(self, name, value):
        with wave.open(str(self.root / name), "wb") as out:
            out.setparams((1, 2, 8000, 0, "NONE", ""))
            out.writeframes(bytes([value, 0]) * 8000)

    def poll(self, t, model="m"):
        poll(self.db, self.root, model, settle=5, now=t)

    def ready(self):
        self.poll(0)
        self.poll(5)
        self.assertEqual(summary(self.db)["tracks"], {"ready": 2})

    def test_copy_and_invalid(self):
        self.poll(0)
        self.write("a.wav", 3)
        self.poll(4)
        self.poll(5)
        self.assertEqual(summary(self.db)["tracks"], {"settling": 1, "ready": 1})
        (self.root / "bad.mp3").write_bytes(b"broken")
        self.poll(9)
        self.poll(15)
        self.assertEqual(summary(self.db)["tracks"], {"invalid": 1, "ready": 2})
        self.write("c.wav", 3)
        self.poll(16)
        self.poll(21)
        self.assertEqual(summary(self.db)["jobs"], {"pending": 2})

    def test_rename_retag_edit_delete(self):
        self.ready()
        for _ in range(2):
            finish(self.db, claim(self.db, "m", now=5)["lease"], now=6)
        moved = self.root / "moved.wav"
        (self.root / "a.wav").rename(moved)
        self.poll(7)
        self.poll(12)
        self.assertEqual(summary(self.db)["tracks"], {"ready": 2, "missing": 1})
        audio = WAVE(moved)
        audio.add_tags()
        audio.tags.add(TIT2(encoding=3, text=["Updated"]))
        audio.save()
        self.poll(15)
        self.poll(20)
        self.assertEqual(
            self.db.execute(
                "SELECT title FROM tracks WHERE path='moved.wav'"
            ).fetchone()[0],
            "Updated",
        )
        self.assertEqual(summary(self.db)["jobs"], {"done": 2})
        self.write("moved.wav", 4)
        self.poll(21)
        self.poll(26)
        self.assertEqual(summary(self.db)["jobs"], {"done": 2, "pending": 1})
        moved.unlink()
        self.poll(27)
        self.assertIsNone(claim(self.db, "m", now=28))
        self.poll(29, "new-model")
        self.assertIsNotNone(claim(self.db, "new-model", now=30))

    def test_mount(self):
        for i in range(5):
            self.write(f"c{i}.wav", 10 + i)
        self.poll(0)
        self.poll(6)
        for p in self.root.glob("c*.wav"):
            p.unlink()
        with self.assertRaisesRegex(OSError, "Bulk"):
            self.poll(12)
        self.root.rename(self.root.with_name("detached"))
        with self.assertRaises(OSError):
            self.poll(13)
        self.root.mkdir()
        with self.assertRaisesRegex(OSError, "identity"):
            self.poll(14)
        self.assertEqual(summary(self.db)["tracks"], {"ready": 7})
        self.assertEqual(summary(self.db)["jobs"], {"pending": 7})

    def test_recovery(self):
        self.ready()
        old = claim(self.db, "m", now=10, ttl=10)
        finish(self.db, claim(self.db, "m", now=11)["lease"], now=12)
        self.db.close()
        self.open()
        self.assertIsNone(claim(self.db, "m", now=19))
        new = claim(self.db, "m", now=20)
        self.assertEqual(old["digest"], new["digest"])
        with self.assertRaises(ValueError):
            finish(self.db, old["lease"], now=21)
        finish(self.db, new["lease"], "retry", now=21)
        self.assertIsNone(claim(self.db, "m", now=22))
        last = claim(self.db, "m", now=82)
        finish(self.db, last["lease"], "failed", now=83)
        self.assertEqual(summary(self.db)["jobs"], {"failed": 1, "done": 1})

    def test_mapping(self):
        self.ready()
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                params = parse_qs(
                    self.rfile.read(int(self.headers["Content-Length"])).decode()
                )
                calls.append((self.path, params))
                matches = [{"id": "wrong", "path": "other/a.wav"}]
                if len(calls) > 2 and params["u"] == ["one"]:
                    matches.append({"id": "correct", "path": "/music/folder/a.wav"})
                data = {
                    "subsonic-response": {
                        "status": "ok",
                        "searchResult3": {"song": matches},
                    }
                }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

        with (
            HTTPServer(("127.0.0.1", 0), Handler) as server,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            task = pool.submit(server.serve_forever, 0.02)
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                client = Client(url, "one", "fixture-secret")
                sync(self.db, client, "folder", now=0)
                sync(self.db, client, "folder", now=29)
                self.assertEqual(len(calls), 2)
                sync(self.db, client, "folder", now=30)
                sync(self.db, Client(url, "two", "fixture-secret"), "folder", now=30)
                self.assertEqual(
                    summary(self.db)["mappings"], {"waiting": 3, "matched": 1}
                )
                self.assertEqual(
                    self.db.execute(
                        "SELECT song_id FROM mappings WHERE song_id IS NOT NULL"
                    ).fetchone()[0],
                    "correct",
                )
                self.assertTrue(
                    all(p == "/rest/search3.view" and "t" in q for p, q in calls)
                )
                self.assertNotIn("fixture-secret", str(calls))
            finally:
                server.shutdown()
                task.result()
