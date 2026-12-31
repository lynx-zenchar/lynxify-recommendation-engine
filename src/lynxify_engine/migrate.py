"""Seed the root catalog from the scoped pilot without walking the library."""

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .control import setup
from .library import identity, signature


def migrate(data, music, folder="ABBA"):
    target = data / "_library"
    target.mkdir(exist_ok=True)
    dest = target / "catalog.db"
    if dest.exists():
        raise FileExistsError(dest)
    source = data / folder / "catalog.db"
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        stage = Path(tmp) / "catalog.db"
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
            closing(sqlite3.connect(stage)) as db,
        ):
            src.backup(db)
            if db.execute("SELECT identity FROM source").fetchone()[0] != identity(
                music / folder
            ):
                raise OSError("Pilot identity mismatch")
            db.execute("PRAGMA foreign_keys=ON")
            setup(db)
            with db:
                db.execute("PRAGMA defer_foreign_keys=ON")
                for table in ("tracks", "tags", "mappings"):
                    db.execute(f"UPDATE {table} SET path=?||path", (folder + "/",))
                db.execute("UPDATE source SET identity=?", (identity(music),))
                db.execute("UPDATE controls SET worker='offline',heartbeat=0,memory=0")
                for name, sig in db.execute(
                    "SELECT path,signature FROM tracks WHERE state='ready'"
                ):
                    if signature(music / name) != sig:
                        raise OSError(f"Pilot changed: {name}")
            if (
                db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise RuntimeError("Invalid catalog copy")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            print(
                "Preserved",
                db.execute("SELECT count(*) FROM features").fetchone()[0],
                "feature rows",
            )
        os.link(stage, dest)


if __name__ == "__main__":
    migrate(Path("/data"), Path("/music"))
