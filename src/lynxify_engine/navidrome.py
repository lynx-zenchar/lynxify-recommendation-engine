"""Read-only, account-specific song ID mapping via Subsonic search3."""

import hashlib
import http.client
import json
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit


class Denied(Exception):
    """Navidrome rejected the current identity."""


class Client:
    def __init__(self, url, user, password):
        parsed = urlsplit(url)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http"
            and parsed.hostname in ("navidrome", "127.0.0.1", "localhost")
        ):
            raise ValueError("Use HTTPS or the local Navidrome service")
        if (
            not user
            or not password
            or not parsed.hostname
            or parsed.username
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Invalid Navidrome configuration")
        self.account = json.dumps([url, user])
        self.parsed = parsed
        self.user = user
        self.salt = secrets.token_hex(16)
        self.token = hashlib.md5(
            (password + self.salt).encode(), usedforsecurity=False
        ).hexdigest()

    def request(self, endpoint, **params):
        data = urlencode(
            {
                "u": self.user,
                "t": self.token,
                "s": self.salt,
                "c": "lynxify",
                "v": "1.16.1",
                "f": "json",
                **params,
            }
        )
        cls = (
            http.client.HTTPSConnection
            if self.parsed.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = cls(self.parsed.hostname, self.parsed.port, timeout=8)
        try:
            conn.request(
                "POST",
                self.parsed.path.rstrip("/") + f"/rest/{endpoint}.view",
                data,
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            response = conn.getresponse()
            if response.status in (401, 403):
                raise Denied
            if response.status != 200:
                raise OSError("Navidrome unavailable")
            result = json.loads(response.read(4 * 1024 * 1024))["subsonic-response"]
            if result["status"] != "ok":
                if result.get("error", {}).get("code") in (40, 41, 50):
                    raise Denied
                raise OSError("Navidrome rejected request")
            return result
        except (
            http.client.HTTPException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            raise OSError("Invalid Navidrome response") from exc
        finally:
            conn.close()

    def verify(self):
        user = self.request("getUser", username=self.user).get("user")
        if (
            not isinstance(user, dict)
            or user.get("username") != self.user
            or user.get("streamRole") is not True
        ):
            raise Denied

    def search(self, title, offset=0, count=100):
        result = self.request(
            "search3",
            query=title,
            songCount=count,
            songOffset=offset,
            artistCount=0,
            albumCount=0,
        )
        group = result.get("searchResult3") or {}
        if not isinstance(group, dict):
            raise OSError("Invalid search results")
        songs = group.get("song") or []
        if not isinstance(songs, list) or any(not isinstance(s, dict) for s in songs):
            raise OSError("Invalid songs")
        return songs

    def songs(self):
        # Request a fresh, permission-scoped catalog for each operation.
        seen = set()
        for page in range(100):
            songs = self.search("", page * 250, 250)
            for song in songs:
                key = song.get("id")
                if not isinstance(key, str) or not key or key in seen:
                    raise OSError("Inconsistent Navidrome listing")
                seen.add(key)
                if playable(song):
                    yield song
            if len(songs) < 250:
                return
        raise OSError("Catalog pagination limit exceeded")


def playable(song):
    return (
        bool(song.get("id"))
        and not song.get("isDir")
        and not song.get("isVideo")
        and not song.get("isMissing")
        and song.get("isAvailable", True) is True
        and song.get("type", "music") == "music"
    )


def matches(row, song, prefix):
    """Use a unique metadata tuple for Navidrome's virtual paths."""
    if not playable(song):
        return False
    wanted = "/".join(filter(None, [prefix.strip("/"), row["path"]]))
    if song.get("path") in (wanted, "/music/" + wanted):
        return True
    if not all(row[k] and row[k] == song.get(k) for k in ("title", "artist", "album")):
        return False
    try:
        return (
            int(row["signature"].split(":")[2]) == int(song["size"])
            and Path(row["path"]).suffix.lower() == "." + song["suffix"].lower()
            and abs(float(song["duration"]) - row["duration"]) <= 1
        )
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return False


def sync(db, client, prefix="", now=None):
    now = time.time() if now is None else now
    account = client.account
    with db:
        db.execute(
            """INSERT OR IGNORE INTO mappings(path,account)
                    SELECT path,? FROM tracks WHERE state='ready'""",
            (account,),
        )
    rows = db.execute(
        """SELECT m.path,t.title,m.attempts,t.signature,t.artist,t.album,r.duration FROM mappings m JOIN tracks t USING(path) JOIN recordings r USING(digest)
        WHERE m.account=? AND m.due<=? AND t.state='ready' ORDER BY m.due,m.path LIMIT 100""",
        (account, now),
    ).fetchall()
    for row in rows:
        path, title, attempts, sig = row[:4]
        try:
            songs = client.search(title)
            ids = {s["id"] for s in songs if matches(row, s, prefix)}
        except (
            Denied,
            OSError,
            http.client.HTTPException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            raise OSError("Navidrome unavailable or invalid response") from exc
        match = next(iter(ids)) if len(ids) == 1 else None
        delay = 3600 if match else min(3600, 30 * 2 ** min(attempts, 7))
        with db:
            db.execute(
                """UPDATE mappings SET song_id=?,attempts=?,due=?,error=?
                WHERE path=? AND account=? AND EXISTS (SELECT 1 FROM tracks WHERE path=? AND signature=? AND state='ready')""",
                (
                    match,
                    0 if match else attempts + 1,
                    now + delay,
                    None if match else "missing or ambiguous",
                    path,
                    account,
                    path,
                    sig,
                ),
            )
