# Milestone 4 — Local authenticated API

The API is a separate FastAPI service. The dashboard and API share port 8765 on three host addresses.

[LAN](http://192.168.1.217:8765/) · [Tailscale](http://100.93.6.100:8765/) · [Localhost](http://127.0.0.1:8765/)

The service joins the trusted navidrome_default Docker network. Other containers on that network can reach the container port. The service does not mount music or models. Recommendation vectors are read using SQLite mode=ro and query_only. Since [Milestone 5](DASHBOARD.md), the API also opens a writable connection for controls, settings, event logging and retry operations. The catalog directory allows SQLite to manage WAL sidecars. The API does not run analysis, change Navidrome, or require a running worker.

## Deployment

From the project root, after the [pilot catalog](CATALOG.md) and [audio analysis](RECOMMENDATIONS.md) exist, use the following commands.

```sh
docker compose up -d --build --no-deps --wait api
curl -fsS http://127.0.0.1:8765/api/v1/health
docker compose ps
docker compose stop api
```

The final command stops only the API. The project retains its existing Compose name. The app uses one Uvicorn process, one CPU and a 512 MiB limit. The worker retains its separate 8 CPU and 6 GiB limits. The API dependency group is locked separately from TensorFlow. Regenerate its hashed export after changing dependencies with `uv export --only-group api --no-emit-project -o requirements-api.txt`.

The host catalog is /srv/services/lynxify-engine/data/ABBA/catalog.db by default. This installation selects MUSIC_FOLDER=_library for the shared catalog, as described in [the full-library guide](FULL_LIBRARY.md). ENGINE_ADMINS is a comma-separated allowlist of exact verified Navidrome usernames. It is empty by default. To grant access deliberately, set it in the local ignored .env file and recreate the API. A Navidrome administrator does not automatically become an engine administrator. Never put passwords in .env for this API.

## HTTP contract

All routes use /api/v1. Send POST data as application/json with a content length up to 16 KiB. For protected requests use the Authorization header with Bearer followed by the engine access token. No cookies or browser cross-origin access are enabled.

| Method and route | Access | Result |
|---|---|---|
| GET /health | Public | SQLite feature table is readable. Does not test upstream credentials. |
| POST /auth/login | Public | Accepts username and password. Returns access_token, token_type and expires_in. |
| GET /auth/me | Signed in | Verified username and engine admin flag |
| POST /auth/logout | Bearer token | Revokes that session locally and returns 204, including during upstream outages |
| GET /library | Signed in | Analyzed songs matched to this user's visible Navidrome IDs |
| POST /feedback | Signed in | [Submit up to 25 listening events](PERSONALIZATION.md) |
| POST /feedback/reset | Signed in | Clear this user’s engine feedback with an empty JSON object |
| POST /recommendations | Signed in | Accepts history, an array of 1–50 Navidrome song ID strings, newest first. Set personalized to false to ignore stored listening events. Returns up to five ranked suggestions with score contributions. |
| GET /admin/music-map | Engine administrator | [Authorized track metadata and cosine neighbor graph](MUSIC_MAP.md) |
| GET /admin/status | Engine administrator | Model version and aggregate catalog, queue and index mapping counts |

The admin counts are from the index database. The live API computes its own account-specific matches each request and does not persist them. Empty mapping counts can coexist with a nonempty API library. The CLI catalog row numbers from Milestone 3 are not valid playback identifiers.

A local example using Python's standard library follows. The prompt hides the password and the script does not print the bearer token. Replace the first three library entries with a real listening history when integrating a client.

```python
from getpass import getpass
import json
from urllib.request import Request, urlopen

base = "http://127.0.0.1:8765/api/v1"
def call(route, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    payload = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(base + route, payload, headers), timeout=30) as reply:
        return json.load(reply) if reply.status != 204 else None

token = call("/auth/login", {"username": input("User "), "password": getpass()})["access_token"]
try:
    songs = call("/library", token=token)
    history = [song["id"] for song in songs[:3]]
    if history:
        print(call("/recommendations", {"history": history}, token))
finally:
    call("/auth/logout", {}, token)
```

Invalid credentials or expired sessions return 401. Missing engine permissions return 403. An unavailable or unknown history ID returns the same 404. Invalid bodies return 422 without echoing credentials. The pilot allows 15 login attempts per minute globally and up to 128 sessions. Upstream or catalog failures return 503. There is no fallback to another account.

## Identity and song matching

The API uses username/password login only. It derives a salted Subsonic credential for the session, verifies [getUser](https://opensubsonic.github.io/docs/endpoints/getuser/) and requires an exact username and streaming permission. It never persists the password. The derived credential is reusable and must be protected like a password. It remains in process memory along with a hash of the random bearer token. Sessions expire after 30 minutes without renewal, are revoked on logout or rejected identity, and disappear on API restart.

Each library or recommendation request retrieves the verified account's own paginated [search3](https://opensubsonic.github.io/docs/endpoints/search3/) listing. It filters directories, missing entries, video and unavailable songs before scoring. It accepts exact paths or matches Navidrome virtual paths by title, album, artist, file size, suffix and duration within one second. Ambiguous IDs are excluded. Starred songs supply the positive favorite signal. Eligibility comes from Navidrome's account, streaming role and current catalog. The engine does not open a stream to test each file. The Android client must still handle a song becoming unavailable.

This freshness-first implementation reads up to 100 pages of 250 songs, and rejects an incomplete listing at the cap. Measure latency on a larger library before remote rollout. The pilot does not support API-key-only login, multiple Uvicorn workers, or shared session storage.

## Remote access plan

1. Keep the explicit localhost, LAN and Tailscale bindings. Use a host reverse proxy on HTTPS 443 with a dedicated engine hostname. For LAN and VPN, resolve it to the corresponding private address with a certificate trusted by the clients.
2. Forward only /api/v1/ to the loopback upstream. Preserve authorization, remove untrusted forwarding headers, disable request body and token logging, enforce body limits and add per-client login throttling. Keep the admin route restricted to LAN or VPN, with engine authorization still required.
3. Before public DNS or forwarding, validate TLS renewal, firewall rules, revocation and user isolation. Publish only the required user endpoints through the proxy. Keep Navidrome's internal connection on the trusted Docker network. Use verified HTTPS for any cross-host upstream.
4. The dashboard uses the same origin. A future Android integration should use HTTPS, store tokens in protected local storage and fall back to local recommendations on timeout. No proxy, firewall, DNS or Android changes were made in this milestone.

## Verification

```sh
docker compose run --rm --entrypoint python api -m unittest discover -s tests/api -v
docker compose run --rm --entrypoint python -e TF_NUM_INTRAOP_THREADS=1 worker -m unittest discover -s tests
```

The HTTP tests use an isolated two-user server and temporary SQLite catalog. They cover separate privileges, other users' history IDs, permission changes, ambiguous matches, failed authentication, expiry, logout, throttling and upstream outage. A separate end-to-end smoke test used the installed Navidrome image with a disposable database and read-only ABBA folder on an isolated network. With the worker stopped, all 19 songs matched and the three-song query returned five Navidrome IDs. The deployed API passed health, unauthenticated access and Navidrome connectivity checks. No existing user's credentials were used.
