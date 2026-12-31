"""Administrative HTTP routes. All require a verified engine administrator."""

from pathlib import Path
from typing import Literal

from fastapi import Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .catalog import summary
from .control import action, admin_db, event, settings
from .features import VERSION
from .metrics import snapshot
from .music_map import MusicGraph
from .pipeline import request
from .ranking import WEIGHTS


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["pause", "resume", "development", "retry", "check"]
    minutes: int = Field(default=0, ge=0, le=240)


class LibraryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[
        "start", "scan", "missing", "selected", "all", "watch", "unwatch"
    ]
    selection: list[int] = Field(default_factory=list, max_length=100)
    confirm: bool = False


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")
    processes: int | None = Field(default=None, ge=1, le=6)
    threads: Literal[1, 2, 4, 8]
    reserve: float = Field(ge=2.5, le=10)
    weights: dict[str, int]


class Revoke(BaseModel):
    username: str


def register(app, database, folder, admin, library, sessions, admins):
    import json

    prefix = "/api/v1/admin"
    guard = Depends(admin)
    tracks_dep = Depends(library)

    @app.get(prefix + "/overview")
    def overview(client=guard):
        with admin_db(database) as db:
            state = settings(db)
            counts = summary(db)
            pipeline = dict(db.execute("SELECT * FROM pipeline").fetchone())
            pipeline["full"] = folder == "_library"
            pipeline["invalid"] = [
                dict(r)
                for r in db.execute(
                    "SELECT path,error FROM tracks WHERE state='invalid' ORDER BY path LIMIT 20"
                )
            ]

            logs = [
                dict(r)
                for r in db.execute(
                    "SELECT created,actor,message FROM events ORDER BY id DESC LIMIT 80"
                )
            ]
            versions = [
                dict(r)
                for r in db.execute(
                    "SELECT model,count(*) AS count,max(created) AS latest,sum(length(embedding)) AS bytes FROM features GROUP BY model"
                )
            ]
            jobs = [
                dict(r)
                for r in db.execute(
                    """SELECT j.rowid AS id,min(t.artist) AS artist,min(t.title) AS title,j.status,j.attempts,j.error,j.due
                FROM jobs j JOIN tracks t USING(digest) WHERE j.model=? AND t.state='ready' GROUP BY j.digest
                ORDER BY CASE j.status WHEN 'running' THEN 0 WHEN 'failed' THEN 1 WHEN 'pending' THEN 2 ELSE 3 END,title""",
                    (VERSION,),
                )
            ]
        metrics = snapshot()
        metrics["total"] = int(Path("/proc/meminfo").read_text().split()[1]) / 1048576
        metrics["load"] = float(Path("/proc/loadavg").read_text().split()[0])
        with sessions.lock:
            users = dict.fromkeys(admins, 0)
            for user, expiry in sessions.active.values():
                if expiry > sessions.clock():
                    users[user.user] = users.get(user.user, 0) + 1
        return {
            "folder": "Music library" if folder == "_library" else folder,
            "pipeline": pipeline,
            "version": VERSION,
            "versions": versions,
            "users": [
                {"username": u, "admin": u in admins, "sessions": n}
                for u, n in users.items()
            ],
            "state": state,
            "counts": counts,
            "logs": logs,
            "jobs": jobs,
            "metrics": metrics,
            "defaults": WEIGHTS,
        }

    @app.post(prefix + "/analysis")
    def library_action(cmd: LibraryCommand, client=guard):
        if folder != "_library":
            raise HTTPException(409, "Migrate to the shared catalog first")
        if cmd.operation in ("all", "start", "watch") and not cmd.confirm:
            raise HTTPException(409, "Confirmation required")
        if cmd.operation == "selected" and not cmd.selection:
            raise HTTPException(422, "Select at least one recording")
        with admin_db(database) as db:
            return {"message": request(db, client.user, cmd.operation, cmd.selection)}

    @app.post(prefix + "/control")
    def control(cmd: Command, client=guard):
        with admin_db(database) as db:
            return {"message": action(db, client.user, cmd.operation, cmd.minutes)}

    @app.post(prefix + "/settings")
    def update(config: Config, client=guard):
        if (
            set(config.weights) != set(WEIGHTS)
            or config.weights["audio"] < 1
            or any(not 0 <= v <= 100 for v in config.weights.values())
        ):
            raise HTTPException(
                422, "Use weights from 0 to 100 with at least 1 for audio"
            )
        with admin_db(database) as db:
            db.execute(
                "UPDATE controls SET threads=?,reserve=?,weights=?",
                (config.threads, config.reserve, json.dumps(config.weights)),
            )
            if config.processes is not None:
                db.execute("UPDATE pipeline SET processes=?", (config.processes,))
            event(db, client.user, "Updated resource limits and ranking weights")
        return {"message": "Settings saved"}

    @app.post(prefix + "/revoke")
    def revoke(cmd: Revoke, client=guard):
        if cmd.username == client.user:
            raise HTTPException(400, "Use sign out for your own session")
        with sessions.lock:
            sessions.active = {
                k: v for k, v in sessions.active.items() if v[0].user != cmd.username
            }
        with admin_db(database) as db:
            event(db, client.user, "Revoked sessions for " + cmd.username)
        return {"message": "Sessions revoked"}

    @app.get(prefix + "/tracks")
    def tracks_list(client=guard, tracks=tracks_dep):
        return [{**t.describe(), "id": k} for k, (t, _) in tracks.items()]

    graph = MusicGraph()

    @app.get(prefix + "/music-map")
    def music_map(client=guard, tracks=tracks_dep):
        return graph.build(tracks)

    @app.get(prefix + "/similarity")
    def similar(song: str, client=guard, tracks=tracks_dep):
        if song not in tracks:
            raise HTTPException(404, "Track unavailable")
        seed = tracks[song][0]
        result = [
            {**t.describe(), "id": k, "cosine": round(float(t.vector @ seed.vector), 5)}
            for k, (t, _) in tracks.items()
            if t.digest != seed.digest
        ]
        return sorted(result, key=lambda r: -r["cosine"])[:20]

    static = Path("/engine/dashboard")
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="dashboard")
