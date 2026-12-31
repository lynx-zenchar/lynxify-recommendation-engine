import hashlib
import http.client
import json
import socket
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import numpy as np
import uvicorn

from lynxify_engine.api import create_app
from lynxify_engine.catalog import connect
from lynxify_engine.features import VERSION


class Access(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "catalog.db"
        self.path = path
        db = connect(path)
        for i in ("a", "b", "c"):
            db.execute("INSERT INTO recordings VALUES(?,60)", (i,))
            db.execute(
                "INSERT INTO tracks(path,signature,observed,digest,title,album,artist,state) VALUES(?, '1:2:100:4:5',0,?,?,'X','Y','ready')",
                (i + ".mp3", i, i),
            )
            db.execute(
                "INSERT INTO jobs(digest,model,status) VALUES(?,?,'done')", (i, VERSION)
            )
            v = np.zeros(1280, dtype="<f4")
            v[0] = 1
            db.execute(
                "INSERT INTO features VALUES(?,?,?,-10,120,1)",
                (i, VERSION, v.tobytes()),
            )
        db.commit()
        db.close()
        self.visible = {"alice": ["a", "b"], "bob": ["a", "c"]}
        self.blocked = set()
        self.offline = False
        self.now = 0
        state = self

        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                q = {
                    k: v[0]
                    for k, v in parse_qs(
                        self.rfile.read(int(self.headers["Content-Length"])).decode()
                    ).items()
                }
                user = q["u"]
                digest = hashlib.md5(
                    ("pass" + q["s"]).encode(), usedforsecurity=False
                ).hexdigest()
                body = {"status": "ok"}
                if state.offline:
                    self.send_error(503)
                    return
                if user not in state.visible or q["t"] != digest:
                    body = {"status": "failed", "error": {"code": 40}}
                elif self.path == "/rest/getUser.view":
                    body["user"] = {
                        "username": user,
                        "streamRole": user not in state.blocked,
                        "adminRole": user == "bob",
                    }
                elif self.path == "/rest/search3.view":
                    songs = [
                        {
                            "id": "nd-" + i,
                            "title": i,
                            "artist": "Y",
                            "album": "X",
                            "path": "virtual/" + i,
                            "suffix": "mp3",
                            "duration": 60,
                            "size": 100,
                        }
                        for i in state.visible[user]
                    ]
                    songs.append(
                        {"id": "unavailable", "path": "ABBA/c.mp3", "isMissing": True}
                    )
                    body["searchResult3"] = {"song": songs}
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"subsonic-response": body}).encode())

        pool = ThreadPoolExecutor(max_workers=2)
        self.addCleanup(pool.shutdown)
        nav = HTTPServer(("127.0.0.1", 0), Stub)
        self.addCleanup(nav.server_close)
        pool.submit(nav.serve_forever, 0.02)
        self.addCleanup(nav.shutdown)
        app = create_app(
            database=path,
            folder="ABBA",
            url=f"http://127.0.0.1:{nav.server_port}",
            admins={"alice"},
            clock=lambda: self.now,
        )
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        job = pool.submit(server.run, sockets=[sock])
        self.addCleanup(setattr, server, "should_exit", True)
        for _ in range(200):
            if server.started:
                return
            if job.done():
                job.result()
            time.sleep(0.01)
        self.fail("API startup timed out")

    def call(self, path, token=None, body=None, status=200):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Content-Type": "application/json"}
        if token:
            h["Authorization"] = "Bearer " + token
        c.request(
            "GET" if body is None else "POST",
            "/api/v1/" + path,
            json.dumps(body) if body is not None else None,
            h,
        )
        r = c.getresponse()
        data = r.read()
        c.close()
        self.assertEqual(r.status, status, data)
        self.assertNotIn(b'"pass"', data)
        return json.loads(data) if data else None

    def login(self, name):
        return self.call("auth/login", body={"username": name, "password": "pass"})[
            "access_token"
        ]

    def test_personalized_ranking(self):
        a, b = self.login("alice"), self.login("bob")
        self.visible["alice"] = self.visible["bob"] = ["a", "b", "c"]

        def picks(token, **options):
            return self.call(
                "recommendations", token, {"history": ["nd-a"], **options}
            )["recommendations"]

        def event(i, song, kind):
            return {
                "event_id": f"00000000-0000-4000-8000-{i:012d}", "song_id": song, "kind": kind
            }

        cold = picks(a)
        self.assertEqual(cold, picks(b))
        batch = {
            "events": [
                event(1, "nd-b", "skip"),
                event(2, "nd-c", "replay"),
                event(3, "hidden", "complete"),
            ]
        }
        self.call("feedback", body=batch, status=401)
        self.call("feedback", a, dict(batch, user="bob"), 422)
        self.call("feedback", a, {"events": [event(1, "nd-b", "invalid")]}, 422)
        self.assertEqual(
            self.call("feedback", a, batch), {"accepted": 2, "unavailable": 1}
        )
        learned = picks(a)
        self.assertEqual(learned[0]["id"], "nd-c")
        self.assertEqual(cold, picks(b))
        self.assertEqual(cold, picks(a, personalized=False))
        self.call("feedback", a, batch)
        self.assertEqual(learned, picks(a))
        self.call(
            "feedback",
            b,
            {"events": [event(1, "nd-b", "complete"), event(2, "nd-b", "select")]},
        )
        self.assertEqual(picks(b)[0]["id"], "nd-b")
        self.visible["alice"] = ["a", "b"]
        self.assertEqual([p["id"] for p in picks(a)], ["nd-b"])
        self.visible["alice"] = ["a", "b", "c"]
        self.call("feedback/reset", a, {})
        self.assertEqual(cold, picks(a))
        self.assertIn("behavior", picks(b)[0]["points"])

    def test_music_map_access(self):
        a, b = self.login("alice"), self.login("bob")
        path = "admin/music-map"
        self.call(path, status=401)
        self.call(path, b, status=403)
        graph = self.call(path, a)
        self.assertEqual([s["id"] for s in graph["songs"]], ["nd-a", "nd-b"])
        self.assertEqual(graph["neighbors"], [[0, 1], [1, 0]])
        self.assertNotIn("digest", graph["songs"][0])
        self.visible["alice"] = ["c"]
        self.assertEqual(self.call(path, a)["neighbors"], [[0]])
        self.visible["alice"] = []
        self.assertEqual(self.call(path, a)["songs"], [])

    def test_access(self):
        self.call("health")
        self.call("library", status=401)
        self.call(
            "auth/login", body={"username": "alice", "password": "bad"}, status=401
        )
        self.call("auth/login", body={"password": "pass"}, status=422)
        a, b = self.login("alice"), self.login("bob")
        self.assertTrue(self.call("auth/me", a)["admin"])
        self.assertFalse(self.call("auth/me", b)["admin"])
        self.call("admin/status", b, status=403)
        self.assertEqual(self.call("admin/status", a)["jobs"], {"done": 3})
        for session, visible, other in [(a, "nd-b", "nd-c"), (b, "nd-c", "nd-b")]:
            self.assertEqual(
                {r["id"] for r in self.call("library", session)}, {"nd-a", visible}
            )
            self.call("recommendations", session, {"history": [other]}, 404)
            results = self.call("recommendations", session, {"history": ["nd-a"]})[
                "recommendations"
            ]
            self.assertEqual([r["id"] for r in results], [visible])
        self.visible["bob"] = ["a"]
        self.assertEqual(
            self.call("recommendations", b, {"history": ["nd-a"]})["recommendations"],
            [],
        )
        self.blocked.add("bob")
        self.call("library", b, status=401)
        self.blocked.clear()
        self.call("library", b, status=401)
        self.offline = True
        self.call("library", a, status=503)

    def test_ambiguous_and_missing(self):
        from lynxify_engine.access import eligible

        songs = [
            {
                "id": i,
                "title": "a",
                "album": "X",
                "artist": "Y",
                "size": 100,
                "suffix": "mp3",
                "duration": 60,
            }
            for i in ["one", "two"]
        ]
        self.assertEqual(eligible(self.path, "ABBA", songs), {})
        songs[1]["size"] = 101
        self.assertEqual(list(eligible(self.path, "ABBA", songs)), ["one"])
        songs[0]["isMissing"] = True
        self.assertEqual(eligible(self.path, "ABBA", songs), {})

    def test_dashboard(self):
        a, b = self.login("alice"), self.login("bob")
        config = {
            "threads": 1,
            "reserve": 3.5,
            "weights": self.call("admin/overview", a)["defaults"],
        }
        for route, body in [
            ("overview", None),
            ("tracks", None),
            ("similarity?song=nd-a", None),
            ("control", {"operation": "pause"}),
            ("settings", config),
            ("revoke", {"username": "alice"}),
        ]:
            self.call("admin/" + route, b, body, 403)
        self.call("admin/control", a, {"operation": "pause"})
        self.call("admin/control", a, {"operation": "development", "minutes": 1})
        self.call("admin/settings", a, config)
        state = self.call("admin/overview", a)["state"]
        self.assertEqual(state["threads"], 1)
        self.assertTrue(state["paused"])
        self.assertGreater(state["remaining"], 0)
        self.call("admin/control", a, {"operation": "resume"})
        state = self.call("admin/overview", a)["state"]
        self.assertFalse(state["paused"])
        self.assertGreater(state["remaining"], 0)
        self.call("admin/settings", a, dict(config, threads=16), 422)
        self.call("admin/similarity?song=nd-c", a, status=404)
        self.assertEqual(self.call("admin/similarity?song=nd-a", a)[0]["id"], "nd-b")
        self.call("admin/revoke", a, {"username": "bob"})
        self.call("auth/me", b, status=401)

    def test_retry_and_expiry(self):
        from lynxify_engine.control import admin_db, blocked, settings

        a = self.login("alice")
        with admin_db(self.path) as db:
            db.execute("UPDATE jobs SET status='failed',attempts=3 WHERE digest='a'")
        self.call("admin/control", a, {"operation": "retry"})
        self.assertEqual(
            self.call("admin/status", a)["jobs"], {"pending": 1, "done": 2}
        )
        self.call("admin/control", a, {"operation": "development", "minutes": 15})
        with admin_db(self.path) as db:
            until = settings(db)["until"]
            self.assertTrue(blocked(settings(db, until - 1)))
            self.assertFalse(blocked(settings(db, until)))

    def test_scan_permissions(self):
        a, b = self.login("alice"), self.login("bob")
        self.call("admin/analysis", b, {"operation": "start", "confirm": True}, 403)
        self.call("admin/analysis", a, {"operation": "start", "confirm": True}, 409)
        self.call(
            "admin/settings",
            a,
            {"processes": 7, "threads": 1, "reserve": 3, "weights": {}},
            422,
        )
        self.assertEqual(self.call("admin/overview", a)["pipeline"]["requested"], 0)

    def test_lifecycle(self):
        token = self.login("alice")
        self.call("auth/logout", token, {}, 204)
        self.call("auth/me", token, status=401)
        token = self.login("alice")
        self.now += 1801
        self.call("auth/me", token, status=401)
        for _ in range(15):
            self.call(
                "auth/login", body={"username": "alice", "password": "bad"}, status=401
            )
        self.call(
            "auth/login", body={"username": "alice", "password": "bad"}, status=429
        )
