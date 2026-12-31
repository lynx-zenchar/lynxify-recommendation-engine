"""Loopback pilot API. Single-process, short-lived bearer sessions."""

import asyncio
import hashlib
import os
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .access import eligible, reader
from .catalog import summary
from .control import admin_db, settings
from .dashboard import register
from .features import VERSION
from .navidrome import Client, Denied
from .personalization import Batch, preferences, record
from .ranking import rank


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)


class History(BaseModel):
    model_config = ConfigDict(extra="forbid")
    personalized: bool = Field(default=True, strict=True)
    history: list[str] = Field(min_length=1, max_length=50)


def key(token):
    return hashlib.sha256(token.encode()).digest()


class Sessions:
    def __init__(self, clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.attempts = deque()
        self.active = {}

    def throttle(self):
        with self.lock:
            now = self.clock()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 15:
                raise HTTPException(429, "Login temporarily limited")
            self.attempts.append(now)

    async def reap(self):
        while True:
            await asyncio.sleep(30)
            with self.lock:
                now = self.clock()
                self.active = {k: v for k, v in self.active.items() if v[1] > now}

    def issue(self, client):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = self.clock()
            self.active = {k: v for k, v in self.active.items() if v[1] > now}
            if len(self.active) >= 128:
                raise HTTPException(503, "Session capacity reached")
            self.active[key(token)] = (client, now + 1800)
        return token

    def revoke(self, token):
        with self.lock:
            self.active.pop(key(token), None)

    def get(self, token):
        with self.lock:
            item = self.active.get(key(token))
            if item and item[1] > self.clock():
                return item[0]
            self.active.pop(key(token), None)
        raise HTTPException(401, "Sign in required")


bearer = HTTPBearer(auto_error=False)


def create_app(
    database=Path("/catalog/catalog.db"),
    folder=None,
    url=None,
    admins=None,
    clock=time.monotonic,
):
    sessions = Sessions(clock)

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(sessions.reap())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            sessions.active.clear()

    app = FastAPI(
        lifespan=lifespan,
        title="Lynxify Engine",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=4096, compresslevel=3)
    base = "/api/v1"
    folder = folder or os.getenv("MUSIC_FOLDER", "ABBA")
    url = url or os.getenv("NAVIDROME_URL", "http://navidrome:4533")
    if admins is None:
        admins = {
            n.strip() for n in os.getenv("ENGINE_ADMINS", "").split(",") if n.strip()
        }

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method == "POST" and request.url.path != base + "/auth/logout":
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or len(size) > 6 or int(size) > 16384:
                return JSONResponse(
                    {"detail": "Small JSON body required"}, status_code=413
                )
            if (
                request.headers.get("content-type", "").split(";")[0].strip()
                != "application/json"
            ):
                return JSONResponse({"detail": "JSON required"}, status_code=415)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        # Only the bundled layout worker needs WebAssembly for HDBSCAN.
        if request.url.path.startswith(
            "/assets/map.worker-"
        ) and request.url.path.endswith(".js"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'"
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid input"}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def unavailable(request, exc):
        return JSONResponse(
            {"detail": "Catalog or Navidrome unavailable"}, status_code=503
        )

    @app.exception_handler(Denied)
    async def denied(request, exc):
        return JSONResponse({"detail": "Authentication failed"}, status_code=401)

    def token(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if not auth:
            raise HTTPException(401, "Sign in required")
        return auth.credentials

    def current(value=Depends(token)):
        client = sessions.get(value)
        try:
            client.verify()
        except Denied:
            sessions.revoke(value)
            raise
        return client

    def admin(client=Depends(current)):
        if client.user not in admins:
            raise HTTPException(403, "Engine administrator required")
        return client

    def library(client=Depends(current)):
        return eligible(database, folder, client.songs())

    @app.get(base + "/health")
    def health():
        with reader(database) as db:
            db.execute("SELECT 1 FROM features LIMIT 1")
        return {"status": "ok"}

    @app.post(base + "/auth/login")
    def login(data: Credentials):
        sessions.throttle()
        password = data.password.get_secret_value()
        if not data.username.strip() or not password:
            raise Denied
        client = Client(url, data.username, password)
        client.verify()
        return {
            "access_token": sessions.issue(client),
            "token_type": "bearer",
            "expires_in": 1800,
        }

    @app.post(base + "/auth/logout", status_code=204)
    def logout(value=Depends(token)):
        sessions.revoke(value)

    @app.get(base + "/auth/me")
    def me(client=Depends(current)):
        return {"username": client.user, "admin": client.user in admins}

    @app.get(base + "/admin/status")
    def status(client=Depends(admin)):
        with reader(database) as db:
            return {"model": VERSION, **summary(db)}

    @app.get(base + "/library")
    def catalog(tracks=Depends(library)):
        return [
            {
                "id": key,
                "title": song.get("title"),
                "artist": song.get("artist"),
                "album": song.get("album"),
            }
            for key, (_, song) in tracks.items()
        ]

    @app.post(base + "/feedback")
    def feedback(data: Batch, client=Depends(current)):
        visible = {song["id"] for song in client.songs()}
        with admin_db(database) as db:
            return record(db, client.user, data.events, visible)

    @app.post(base + "/feedback/reset")
    def reset_feedback(client=Depends(current)):
        with admin_db(database) as db:
            db.execute("DELETE FROM listening WHERE user=?", (client.user,))
        return {"reset": True}

    @app.post(base + "/recommendations")
    def recommendations(
        data: History, tracks=Depends(library), client=Depends(current)
    ):
        if any(k not in tracks for k in data.history):
            raise HTTPException(404, "History track unavailable")
        history = [tracks[k][0] for k in data.history]
        ids = {track.id: k for k, (track, _) in tracks.items()}
        with admin_db(database) as db:
            weights = settings(db)["weights"]
            profile = preferences(db, client.user, tracks, data.personalized)
        picks = rank(
            [t for t, _ in tracks.values()], history, profile, base_weights=weights
        )
        for pick in picks:
            public_id = ids[pick["id"]]
            song = tracks[public_id][1]
            pick.update(
                id=public_id,
                title=song.get("title"),
                artist=song.get("artist"),
                album=song.get("album"),
            )
        return {"recommendations": picks}

    register(app, database, folder, admin, library, sessions, admins)
    return app


app = create_app()
