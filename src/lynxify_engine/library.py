"""Poll a scoped music directory. Never write to the music mount."""

import json
import os
import stat
import subprocess
import time
from pathlib import Path

import imageio_ffmpeg
import mutagen
from mutagen.id3 import ID3

from .catalog import enqueue, recover

EXTENSIONS = {
    ".mp3",
    ".flac",
    ".wav",
    ".m4a",
    ".ogg",
    ".opus",
    ".aac",
    ".aiff",
    ".alac",
    ".wma",
    ".ape",
}


def fingerprint(path):
    info = mutagen.File(path, easy=True)
    if info is None or getattr(info.info, "length", 0) <= 0:
        raise ValueError("Missing audio duration")
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-protocol_whitelist",
        "file",
        "-threads",
        "1",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-c:a",
        "pcm_s32le",
        "-f",
        "hash",
        "-hash",
        "sha256",
        "-",
    ]
    result = subprocess.run(
        cmd, capture_output=True, check=True, timeout=180, text=True
    )
    digest = result.stdout.strip().removeprefix("SHA256=")
    if len(digest) != 64:
        raise ValueError("Invalid PCM hash")

    def tag(key, default=""):
        if isinstance(info.tags, ID3):
            frame = {"title": "TIT2", "artist": "TPE1", "album": "TALB"}[key]
            return str(info.tags.get(frame, default))
        value = info.get(key, [default])
        return str(value[0]) if value else default

    return (
        f"{info.info.sample_rate}:{info.info.channels}:{digest}",
        info.info.length,
        tag("title", path.stem),
        tag("artist"),
        tag("album"),
    )


def signature(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode):
        raise OSError("Not a regular file")
    return f"{s.st_dev}:{s.st_ino}:{s.st_size}:{s.st_mtime_ns}:{s.st_ctime_ns}"


def inventory(root):
    def fail(error):
        raise error

    files = {}
    for base, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d != "__MACOSX"
            and not (Path(base) / d).is_symlink()
        ]
        for name in names:
            p = Path(base) / name
            if (
                not name.startswith(".")
                and p.suffix.lower() in EXTENSIONS
                and not p.is_symlink()
            ):
                files[p.relative_to(root).as_posix()] = signature(p)
    return files


def identity(root):
    s = root.stat()
    if not stat.S_ISDIR(s.st_mode):
        raise OSError("Library unavailable")
    return json.dumps([str(root), s.st_dev, s.st_ino])


def poll(
    db, root, model, settle=10, now=None, allow_removal=False, discover_only=False
):
    now = time.time() if now is None else now
    source = identity(root)
    stored = db.execute("SELECT identity FROM source").fetchone()
    if stored and stored[0] != source:
        raise OSError("Library identity changed. Check mount and scope.")
    files = inventory(root)
    if identity(root) != source:
        raise OSError("Mount changed during enumeration")
    if not files and not allow_removal:
        raise OSError("Empty library. Removal blocked.")
    with db:
        db.execute("INSERT OR IGNORE INTO source VALUES(1,?)", (source,))
        recover(db, now)
        for path, sig in files.items():
            changed = db.execute(
                """INSERT INTO tracks(path,signature,observed,state) VALUES(?,?,?,'settling')
             ON CONFLICT(path) DO UPDATE SET signature=excluded.signature, observed=excluded.observed,
             state='settling',error=NULL,retry_at=0 WHERE signature!=excluded.signature OR state='missing'""",
                (path, sig, now),
            )
            if changed.rowcount:
                db.execute("DELETE FROM mappings WHERE path=?", (path,))
    if not discover_only:
        pending = db.execute(
            """SELECT path,signature FROM tracks WHERE state IN ('settling','invalid')
            AND observed<=? AND retry_at<=?""",
            (now - settle, now),
        ).fetchall()
        for path, sig in pending:
            if files.get(path) != sig:
                continue
            p = root / path
            if p.resolve() != p or signature(p) != sig:
                continue
            try:
                digest, length, title, artist, album = fingerprint(p)
            except (
                ValueError,
                mutagen.MutagenError,
                subprocess.SubprocessError,
            ) as exc:
                with db:
                    db.execute(
                        "UPDATE tracks SET state='invalid',error=?,retry_at=? WHERE path=? AND signature=?",
                        (str(exc)[:500], now + 300, path, sig),
                    )
                continue
            if signature(p) != sig:
                continue
            with db:
                db.execute(
                    "INSERT OR IGNORE INTO recordings VALUES(?,?)", (digest, length)
                )
                db.execute(
                    """UPDATE tracks SET digest=?,title=?,artist=?,album=?,state='ready',error=NULL
                              WHERE path=? AND signature=?""",
                    (digest, title, artist, album, path, sig),
                )
    if identity(root) != source:
        raise OSError("Mount changed during reconciliation")
    if not discover_only:
        with db:
            enqueue(db, model)
    existing = {
        r[0] for r in db.execute("SELECT path FROM tracks WHERE state!='missing'")
    }
    lost = existing - files.keys()
    # A synchronous poll waits for replacements. The background scanner
    # keeps all recording history, even when the new copy is still settling.
    if not lost or (
        not discover_only
        and db.execute(
            "SELECT 1 FROM tracks WHERE state='settling' AND observed>?",
            (now - settle,),
        ).fetchone()
    ):
        return
    if not allow_removal and len(lost) >= 3 and len(lost) * 3 >= len(existing):
        ready = {
            p: d
            for p, d in db.execute("SELECT path,digest FROM tracks WHERE state='ready'")
        }
        retained = {digest for path, digest in ready.items() if path in files}
        if any(ready.get(path) not in retained for path in lost):
            raise OSError(
                "Bulk removal blocked. Inspect mount before accepting removals."
            )
    with db:
        db.executemany(
            "UPDATE tracks SET state='missing' WHERE path=?", [(p,) for p in lost]
        )
        db.executemany("DELETE FROM mappings WHERE path=?", [(p,) for p in lost])
