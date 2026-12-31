# Milestone 5 — Lynxify engine console

[Full-library controls and first-run guide](FULL_LIBRARY.md)

[LAN](http://192.168.1.217:8765/) · [Tailscale](http://100.93.6.100:8765/) · [Localhost](http://127.0.0.1:8765/)

Open the dashboard on lynxblue or from a connected device. Sign in with the exact Navidrome username allowed by ENGINE_ADMINS and its existing password. The dashboard uses the API's 30-minute bearer session, held in tab memory. Refreshing the page requires another sign-in. Use Sign out to revoke the current session immediately.

The local .env allowlist contains lynx_zenchar. The server denies administrative requests from all other accounts, including Navidrome administrators. The shared catalog is initialized from the ABBA pilot. The dashboard uses HTTP. Prefer Tailscale for remote sign-in. Direct LAN traffic has no TLS. No public route is configured.

## Using the console

Open **Discovery → [Music map](MUSIC_MAP.md)** to explore visible tracks by audio similarity, genre or artist.

| View | Function |
|---|---|
| Overview | Current model progress, queue counts, tempo distribution, resource readings and activity |
| Analysis | Inspect attempts and failures, pause or resume processing, retry failed work or start a development timer |
| Library | Search the signed-in account's matched, analyzed tracks and inspect tempo, energy, genre and year |
| Similarity | Compare up to 20 other recordings by audio cosine alone |
| Song tester | Select up to three seeds newest first, generate recommendations and expand each result to inspect points and relaxed cooldowns |
| Statistics | Inspect tempo, energy and genre distributions for visible tracks |
| Resources | Inspect host pressure, memory and load, set inference thread and free-memory limits, manage timed pauses |
| Users | Inspect configured administrators and active engine sessions, revoke another user's sessions |
| Models | Inspect stored model versions, vector storage and latest analysis times |
| Logs | Inspect the last 80 recorded control and worker events. The catalog keeps 500 events. |
| Maintenance | Run SQLite quick and foreign-key checks or requeue failed work for the active model |
| Settings | Edit relative recommendation weights. Restore defaults loads a draft. Save changes applies it to API requests. |

The overview refreshes every five seconds while the tab is visible. The refresh button reloads visible library matches. Counts for analysis and maintenance describe the entire scoped catalog, while library inspection and recommendations use the signed-in user's current Navidrome visibility. User management covers engine sessions and does not change Navidrome accounts.

## Worker behavior

The worker checks the selected catalog for pending jobs every five seconds. It only scans when requested or when automatic monitoring is enabled. Manual pauses survive restarts until cleared. Timed development mode uses an independent expiration timestamp. Clearing one pause leaves the other in force. Work in flight finishes before the model is released. Neither pause affects API recommendations from saved vectors.

The initial configuration allows four processes, a two-thread limit for single-process inference and a 2.5 GiB free-memory threshold. Loading a cold model also requires 0.8 GiB of headroom. The resource governor can reduce the selected thread count. Docker still limits the worker to eight CPU equivalents and 6 GiB. The standalone fixed benchmark commands are independent of dashboard controls.

## Operations

The React and TypeScript app uses Tailwind CSS, a local shadcn/ui button component, Lucide icons and bundled fonts. A Node build stage compiles the app into the API image. No Node service runs in production.

```sh
docker compose up -d --build --wait api worker
docker compose ps
docker compose logs --tail 50 api worker
```

For frontend development, run npm ci and npm run dev in dashboard/. Vite proxies /api to the loopback service. Run npm run build to type-check and compile. The API's deployment and security details are in [API.md](API.md).

The additional endpoints below use the /api/v1/admin prefix and require administrator authorization.

| Route | Purpose |
|---|---|
| GET /overview | Worker heartbeat, active queue, resource snapshot, sessions, model versions, settings and recent events |
| GET /tracks | Matched audio features |
| GET /similarity?song=ID | Nearest eligible recordings |
| POST /control | Operation pause, resume, development, retry or check. Development accepts minutes from 0 to 240, with zero ending the timer. |
| POST /settings | Persist threads, reserve and a complete weights dictionary. Audio must have a positive weight. |
| POST /revoke | Revoke another username's engine sessions |

## Verification

All 19 worker and catalog tests and five API tests passed. A Chromium run exercised all 12 views with a disposable Navidrome account and a separate copy of the ABBA catalog. A failed job was requeued under a manual pause. After clearing the manual pause, development mode held the job until the one-minute timer expired. The worker then completed it. The run also exercised settings, the tester, the similarity explorer, mobile navigation at 390 pixels and integrity checks. Live deployment checks covered the sign-in page, allowlist, unauthenticated denial, health, idle worker and unchanged 19 completed jobs. No personal account password was used for testing.
