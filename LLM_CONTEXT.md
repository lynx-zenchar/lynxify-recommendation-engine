# Lynxify Recommendation Engine — session handoff

## Start here

Milestone 1 was authorized and implemented. See [the benchmark report](benchmarks/results/REPORT.md), [reproduction steps](README.md) and [roadmap](MILESTONES.md). Milestone 2 is implemented and tested on a limited folder. See [catalog operations](CATALOG.md). Milestone 3 is implemented. The ABBA pilot has 19 completed feature rows and no pending jobs. See [ranking, local CLI and sample review](RECOMMENDATIONS.md). Milestone 5.5 is deployed with [adaptive parallel analysis](FULL_LIBRARY.md). The user explicitly wants to start the full scan personally from the dashboard. Do not start it or enable monitoring on their behalf without further instructions. Milestone 4 is implemented. Milestone 5 is implemented. The [dashboard](DASHBOARD.md) and [API](API.md) are running on port 8765. Preserve the user-selected lynxblue bindings across deployments: LAN 192.168.1.217 (wlo1), Tailscale 100.93.6.100 (tailscale0), and localhost 127.0.0.1. The user selected lynx_zenchar as the sole engine administrator in local .env. The worker uses MUSIC_FOLDER=_library with 19 migrated pilot recordings. The user started full analysis from the dashboard. Default parallel limit is four processes. The first full scan recorded 5,817 completed analysis jobs and one silent sample failure. Monitoring was on at the last check. Preserve user dashboard settings. Authenticated end-to-end testing used a disposable instance of the installed Navidrome image, not a real user account. Milestone 6 was authorized and implemented in Kotlin/dev2. See the Android README for opt-in setup. Milestone 7 was authorized and implemented in both projects. The API is deployed. See [personalization](PERSONALIZATION.md) for opt-in settings, tests and limitations. Device testing and listening evaluation are pending. No public internet exposure was authorized. Do not change Navidrome. No Git repository has been initialized.

Use concurrent.futures for Python concurrency. The user allows up to eight logical CPUs. The Docker ceiling is eight CPU equivalents and 6 GiB with no container swap. The model is pinned by SHA-256 in the setup script and checked again at load. A cold worker deducts 0.8 GiB of estimated model headroom before applying the memory tiers. The existing lynxify-android container failed to boot, so the development comparison used a disposable emulator.

## Confirmed requirements

- **Lynxify Recommendation Engine** lives in `/home/zencharus/documents/programming/Python/dev1`. Plan a separate Python project deployed locally through Docker Compose.
- The existing Kotlin Android client is in `/home/zencharus/documents/programming/Kotlin/dev2`. Keep development and playback usable during analysis.
- Approximately 6,056 tracks. Analyze **30 seconds total per song**. See decision 3C for sampling.
- The user prefers aggressive resource allocation and selected automatic deferral under heavy load. Discuss the limits and Gradle integration before implementing.
- Provide a full web administration dashboard, including analysis progress, resource controls, library inspection, a similarity explorer, a three-song recommendation tester, statistics, model versions, settings, logs, retries and maintenance.
- Personalize independently for each Navidrome user. Support access across LAN, VPN and public domain. Exact routes, reverse proxy and authentication design remain to be established.
- After obtaining pretrained models, keep analysis, inference, preferences and storage local. No external enrichment or cloud inference. Keep music read-only.

## Confirmed design decisions

- **1C** Adaptive aggressive plus a timed dashboard development mode and optional Gradle integration. Start with monitoring and add the build hook only if justified.
- **2B** Separate API and analysis containers in one Compose project. The worker can unload while recommendations stay online.
- **3C** Three 10-second segments around 20%, 50% and 80%, combining the embeddings. Handle short tracks without overlapping or inventing audio.
- **4B** Modern dark UI matching Lynxify's Spotify-inspired design.
- **5A** React, TypeScript, Tailwind CSS and shadcn/ui.
- **6B** Verify existing Navidrome credentials with separate engine administrator permissions. Design secure sessions and avoid retaining raw passwords.
- **Milestone 8** The [music map](MUSIC_MAP.md) is implemented and deployed in the web dashboard. The browser projects the account-scoped cosine graph. No Android changes.

## Resource discussion

Gradle development can continue. Eight CPU equivalents and 6 GiB are worker ceilings, not reservations or guaranteed safe settings. Pause analysis first when the machine gets busy. Keep the API and existing recommendations available.

Observed on lynxblue during planning, subject to change:

- Intel Core 3 100U, 6 cores, 8 logical CPUs, integrated Intel graphics. Start with CPU inference.
- 14 GiB usable RAM, about 4.6 GiB available, 3.4 of 4 GiB swap occupied. No active memory pressure in a brief sample. Recheck before benchmarking. Occupied swap alone does not imply current thrashing.
- Lynxify Gradle heap cap 2,400 MB, max 3 workers. Kotlin compiler, IDE and emulator use additional memory. Emulator allocation 2 GiB.
- Proposed starting policy checks host memory, CPU load, Linux pressure and swap activity every 5 seconds. Above 8 GiB available with low contention, allow up to 8 threads. Above 6 GiB otherwise, try 4 threads. At 4–6 GiB try 2, at 2.5–4 GiB try 1. Below 2.5 GiB or under sustained memory pressure, suspend and unload the model. Resume gradually after 60 stable seconds. Measure worker memory and account for its own usage to avoid oscillation. Verify host versus container metrics.
- If a Gradle hook is selected, builds must still work when the engine is unreachable. Use expiring pause requests to recover after interrupted builds.

## Proposed technical design

- Navidrome remains responsible for streaming and its catalog. Use its API for synchronization and access checks. Never modify its database. A shared audio index must respect each user's library permissions when returning tracks.
- FastAPI, SQLite, NumPy, FFmpeg, polling-based filesystem reconciliation, and a pretrained music embedding model. Evaluate Essentia Discogs-EffNet for CPU compatibility, licensing and quality before selecting it. No training from scratch or dedicated vector database expected. A 6,056 × 1,280 float32 matrix is about 30 MiB. This excludes model and runtime memory.
- Suggested persistent data root is `/srv/services/lynxify-engine/` for database, models, cache, backups and logs. Keep the three explicit port 8765 bindings listed above. Plan TLS before any public access.
- The Android client already has metadata autoplay. Inspect `Recommendations.kt` and `Autoplay.kt` under `app/src/main/java/music/grove/` plus `FEATURES.md` in dev2. Preserve local metadata fallback when the engine is unavailable, downloaded tracks offline, manual queue priority and repeat/shuffle behavior. Plan asynchronous fetching and timeouts around the existing provider.
- Compare normalized embeddings using cosine similarity. Weight current, previous and third-most-recent songs 50/30/20, renormalizing shorter histories. Starting hybrid weights are 40% embeddings, 15% genre, 10% energy/mood, 10% rhythm/tempo, 10% behavior, 5% artist relationships, 5% favorites/ratings and 5% era. Redistribute missing signals. Tune after listening tests.
- Separate session context from long-term taste. Learn from early skips, completion, replay, manual selections and favorites. Preserve five suggestions ahead and cooldowns of 50 recordings, 3 artists and 5 albums, relaxing for small pools. Future modes could include discovery, deep cuts, unheard tracks and artist/song/mood radio.

## New music and recovery

Navidrome was observed mounting `/mnt/hdd1/media/music` at `/music` read-only, with data under `/srv/services/navidrome/data` and `ND_SCANSCHEDULE=1h`. Recheck before deployment. Mount the same music path read-only in the engine.

Watch for creates, edits, moves and deletions. Wait for copies to stabilize, validate files, deduplicate jobs and persist progress. Reconcile periodically and after restart. Reuse analysis for unchanged audio after renames or tag changes. Reanalyze changed audio or new model versions. Verify mount health before processing deletions and guard against mass removal when the HDD is unavailable.

Match analyzed files to Navidrome track IDs through the API. Only recommend tracks visible and playable for that user. A new file can finish analysis before Navidrome indexes it. Retry matching later. Do not trigger server scans without agreeing on that behavior.

## Milestone 1 scope

The benchmark uses 100 tracks from 79 top-level folders. Measure decoding, inference, peak memory, throughput and impact on Gradle builds with and without the emulator. Compare worker settings, check pause/resume and estimate the full run from measured results. The 30-second budget totals 50.47 hours of source audio, not elapsed processing time. Previous dev2 synthetic metadata ranking timings do not measure ML performance.

Then phase in persistent indexing and synchronization, audio feature extraction, hybrid ranking, authenticated API, dashboard, Android integration, per-user feedback and recovery tests. Keep the full library scan resumable.
